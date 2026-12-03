"""同步数据：SGWCMAID 二维码同步到水鱼/落雪查分器。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..clients.qr_sync import extract_sgid, is_valid_sgid
from ..core.event import plain_result
from ..core.logging import get_logger
from ..core.pending import PendingManager

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent
    from ..core.context import PluginRuntime

logger = get_logger(__name__)


class SyncService:
    """同步服务：封装「同步数据」命令与 SGID 等待状态。"""

    def __init__(self, runtime: PluginRuntime) -> None:
        self.rt = runtime
        self._pending_sync: PendingManager[str] = PendingManager()

    @property
    def qr_sync(self):
        return self.rt.qr_sync

    @staticmethod
    def _message(event: AstrMessageEvent, text: str):
        return plain_result(event, text)

    def has_pending(self, user_key: str) -> bool:
        return self._pending_sync.has(user_key)

    def cancel_all(self) -> None:
        self._pending_sync.cancel_all()

    async def start(self, event: AstrMessageEvent):
        """同步街机数据到查分器。用法：同步数据 水鱼/落雪"""
        args = event.get_message_str().strip().split(maxsplit=1)
        target = args[1].strip().lower() if len(args) > 1 else ""

        ukey = self.rt.user_key(event)
        lxns_token = await self.rt.get_lxns_token(event)
        df_token = self.rt.user_store.get_divingfish_token(ukey)

        if target in ("水鱼", "divingfish", "df"):
            if not df_token:
                yield self._message(event, "⚠️ 未绑定水鱼查分器，请先发送「绑定水鱼 <Token>」。")
                return
            prober = "divingfish"
            label = "水鱼"
        elif target in ("落雪", "lxns"):
            if not lxns_token:
                yield self._message(event, "⚠️ 未绑定落雪查分器，请先发送「绑定落雪」。")
                return
            prober = "lxns"
            label = "落雪"
        else:
            yield self._message(event, "用法：同步数据 水鱼/落雪")
            return

        async def _on_timeout() -> None:
            try:
                await event.send(self._message(event, "⏰ 同步超时，请重新发送「同步数据 水鱼/落雪」。"))
            except Exception:
                pass

        self._pending_sync.start(ukey, prober, ttl_seconds=3 * 60, on_timeout=_on_timeout)
        yield self._message(
            event,
            f"🔗 请在 **3 分钟内** 发送街机二维码（SGWCMAID...），将同步到{label}查分器。",
        )

    async def try_pending(self, event: AstrMessageEvent):
        """若用户处于同步等待中且消息含 SGWCMAID，则执行同步。"""
        if not self.qr_sync:
            return
        ukey = self.rt.user_key(event)
        if not self.has_pending(ukey):
            return
        text = event.get_message_str().strip()
        if "SGWCMAID" not in text.upper():
            return
        sgid = extract_sgid(text)
        if not sgid:
            return
        async for r in self.try_sync_sgid(event, sgid):
            yield r

    async def try_sync_sgid(self, event: AstrMessageEvent, sgid: str = ""):
        """等待中的同步：收到 SGID 后执行同步。"""
        if not sgid:
            sgid = extract_sgid(event.get_message_str()) or ""
        if not sgid:
            return

        ukey = self.rt.user_key(event)
        prober = self._pending_sync.peek(ukey)
        if not prober:
            return

        if not is_valid_sgid(sgid):
            logger.warning(f"[sync] SGID 格式无效: {sgid[:20]}...")
            return

        self._pending_sync.pop(ukey)

        lxns_token = await self.rt.get_lxns_token(event)
        df_token = self.rt.user_store.get_divingfish_token(ukey)
        label = "水鱼" if prober == "divingfish" else "落雪"
        logger.info(f"[sync] 开始同步: prober={prober}, user={ukey}")

        yield self._message(event, f"🎮 正在同步成绩到{label}，请稍候...")

        qr = self.qr_sync
        if qr is None:
            yield self._message(event, "❌ QR 同步服务未初始化（缺少 maimai-py）。")
            return

        try:
            if prober == "lxns":
                result = await qr.sync_to_lxns(sgid, lxns_token)
            else:
                result = await qr.sync_to_divingfish(sgid, df_token)

            lines = [
                "✅ 同步成功！",
                f"  玩家: {result.player_name}" if result.player_name else None,
                f"  Rating: {result.rating}",
                f"  同步曲数: {result.score_count}",
                f"  ⚠️ {result.warning}" if result.warning else None,
            ]
            yield self._message(event, "\n".join(line for line in lines if line))

        except Exception as e:
            err_msg = qr.describe_error(e)
            logger.exception("同步数据失败")
            yield self._message(event, f"❌ {err_msg}")
