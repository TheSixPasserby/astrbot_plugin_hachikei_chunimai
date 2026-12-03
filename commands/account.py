"""账号绑定：绑定/解绑 QQ、落雪 OAuth、水鱼 Import-Token，账号状态。

使用 PendingManager 管理等待会话，消除裸 task 泄漏与 _pending_df_message 共享竞态。
"""

from __future__ import annotations

import re
import time
from typing import TYPE_CHECKING

from ..core.event import group_id as _group_id, plain_result, user_key as _user_key
from ..core.logging import get_logger
from ..core.pending import PendingManager

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent
    from ..clients.lxns import LxnsAPI
    from ..core.storage import GroupConfigStore, UserStore

logger = get_logger(__name__)

_OAUTH_REDIRECT = "urn:ietf:wg:oauth:2.0:oob"
_OAUTH_SCOPE = "read_user_profile+read_player+write_player"
_MENTION_PREFIX_RE = re.compile(r"@\S+\s*")


class AccountService:
    """账号绑定服务：封装 OAuth / 水鱼 Token 的等待状态与业务逻辑。"""

    def __init__(
        self,
        user_store: UserStore,
        group_store: GroupConfigStore,
        config: dict,
        lxns: LxnsAPI,
    ) -> None:
        self.user_store = user_store
        self.group_store = group_store
        self.config = config
        self.lxns = lxns

        self._pending_oauth: PendingManager[bool] = PendingManager()
        self._pending_df: PendingManager[bool] = PendingManager()
        self._expired_tokens: set[str] = set()

    @staticmethod
    def _message(event: AstrMessageEvent, text: str):
        return plain_result(event, text)

    def mark_expired_tokens(self, expired: set[str]) -> None:
        self._expired_tokens = set(expired)

    def has_pending_oauth(self, ukey: str) -> bool:
        return self._pending_oauth.has(ukey)

    def has_pending_df(self, ukey: str) -> bool:
        return self._pending_df.has(ukey)

    def cancel_all(self) -> None:
        self._pending_oauth.cancel_all()
        self._pending_df.cancel_all()

    async def bind_qq(self, event: AstrMessageEvent):
        args = event.get_message_str().strip().split()
        if len(args) < 2 or not args[1].isdigit():
            yield self._message(event, "用法：绑定QQ <QQ号>\n绑定后查分命令将使用该 QQ 号查询。")
            return
        qq = args[1].strip()
        ukey = _user_key(event)
        await self.user_store.set_qq(ukey, qq)
        yield self._message(event, f"✅ 已绑定 QQ: {qq}")

    async def unbind_qq(self, event: AstrMessageEvent):
        """解绑 QQ 号。"""
        ukey = _user_key(event)
        qq = self.user_store.get_qq(ukey)
        if not qq:
            yield self._message(event, "你还没有绑定 QQ 号。")
            return
        await self.user_store.remove_qq(ukey)
        others = []
        if self.user_store.get_lxns_token(ukey):
            others.append("落雪")
        if self.user_store.get_divingfish_token(ukey):
            others.append("水鱼")
        hint = (
            f"\n仍可使用 {' / '.join(others)} 查分器查询。"
            if others
            else "\n⚠️ 你已没有任何绑定的查分方式，请发送 `绑定水鱼` 或 `绑定QQ <QQ号>` 重新绑定。"
        )
        yield self._message(event, f"✅ 已解绑 QQ: {qq}{hint}")

    def _lxns_redirect_uri(self) -> str:
        return (self.config.get("lxns_redirect_uri", "") or "").strip() or _OAUTH_REDIRECT

    async def bind_lxns(self, event: AstrMessageEvent):
        """落雪 OAuth 绑定 — 生成链接，等待用户发送密钥。"""
        client_id = self.config.get("lxns_client_id", "")
        client_secret = self.config.get("lxns_client_secret", "")

        if not client_id or not client_secret:
            yield self._message(
                event,
                "⚠️ 管理员未配置落雪 OAuth 应用。\n"
                "请在插件配置中填写 `lxns_client_id` 和 `lxns_client_secret`。",
            )
            return

        redirect_uri = self._lxns_redirect_uri()
        oauth_url = (
            f"https://maimai.lxns.net/oauth/authorize"
            f"?response_type=code"
            f"&client_id={client_id}"
            f"&redirect_uri={redirect_uri}"
            f"&scope={_OAUTH_SCOPE}"
        )

        ukey = _user_key(event)

        async def _on_timeout() -> None:
            try:
                await event.send(self._message(event, "⏰ 落雪绑定超时，请重新发送 `绑定落雪` 获取新链接。"))
            except Exception:
                pass

        self._pending_oauth.start(ukey, True, ttl_seconds=5 * 60, on_timeout=_on_timeout)

        yield self._message(
            event,
            f"🔗 请点击链接授权落雪查分器：\n{oauth_url}\n\n"
            f"授权后页面会显示一串密钥，请在 **5 分钟内** 直接发送到聊天窗口即可。",
        )

    async def try_oauth_code(self, event: AstrMessageEvent):
        """检测用户是否在等待发送 OAuth 密钥。如果是且格式匹配，尝试交换。"""
        ukey = _user_key(event)
        if not self._pending_oauth.has(ukey):
            return

        text = event.get_message_str().strip()
        if len(text) < 10 or len(text) > 60 or " " in text:
            return

        client_id = self.config.get("lxns_client_id", "")
        client_secret = self.config.get("lxns_client_secret", "")
        logger.info(f"[oauth] 用户 {ukey} 尝试交换 code")

        try:
            access_token, refresh_token, expires_in = await self.lxns.oauth_exchange(
                text, client_id, client_secret, self._lxns_redirect_uri()
            )
        except Exception as e:
            logger.debug(f"OAuth 交换尝试失败（非密钥消息）: {e}")
            return

        self._pending_oauth.pop(ukey)
        self._expired_tokens.discard(ukey)
        await self.user_store.set_lxns_token(
            ukey, access_token, refresh_token, expires_at=time.time() + expires_in
        )

        gid = _group_id(event)
        if gid:
            await self.group_store.set_prober("maimai", "lxns", gid)

        yield self._message(
            event,
            "✅ 落雪查分器绑定成功！已自动切换舞萌查分器为落雪。\n"
            "如需使用水鱼查分器，请发送：更改查分器 水鱼",
        )

    async def unbind_lxns(self, event: AstrMessageEvent):
        """解绑落雪查分器。"""
        ukey = _user_key(event)
        token = self.user_store.get_lxns_token(ukey)
        if not token:
            yield self._message(event, "你还没有绑定落雪查分器。")
            return
        await self.user_store.remove_lxns_token(ukey)
        yield self._message(event, "✅ 已解绑落雪查分器。")

    async def bind_divingfish(self, event: AstrMessageEvent):
        """绑定水鱼 Import-Token。"""
        args = event.get_message_str().strip().split(maxsplit=1)
        ukey = _user_key(event)

        if len(args) >= 2:
            token = _MENTION_PREFIX_RE.sub("", args[1]).strip()
            if len(token) < 50:
                yield self._message(event, "Token 格式不正确，请检查后重试。")
                return
            async for r in self.df_bind_and_switch(event, ukey, token):
                yield r
            return

        async def _on_timeout() -> None:
            try:
                await event.send(self._message(event, "⏰ 水鱼绑定超时，请重新发送「绑定水鱼」。"))
            except Exception:
                pass

        self._pending_df.start(ukey, True, ttl_seconds=5 * 60, on_timeout=_on_timeout)
        yield self._message(
            event,
            "🔗 请前往水鱼查分器获取 Import-Token：\n"
            "https://maimai.diving-fish.com/\n\n"
            "1. 登录查分器\n"
            "2. 点击右上角「编辑个人资料」\n"
            "3. 复制「成绩导入 Token」\n"
            "4. 在 **5 分钟内** 直接发送到聊天窗口即可",
        )

    async def try_df_token(self, event: AstrMessageEvent):
        """检测用户是否在等待发送水鱼 Token，成功时 yield 绑定结果（并发安全）。"""
        ukey = _user_key(event)
        if not self._pending_df.has(ukey):
            return

        text = event.get_message_str().strip()
        text = _MENTION_PREFIX_RE.sub("", text).strip()
        if len(text) < 50 or len(text) > 300 or " " in text:
            return

        self._pending_df.pop(ukey)
        async for r in self.df_bind_and_switch(event, ukey, text):
            yield r

    async def try_pending(self, event: AstrMessageEvent):
        """统一处理等待中的 OAuth code 或水鱼 Token。"""
        ukey = _user_key(event)
        if self._pending_oauth.has(ukey):
            async for r in self.try_oauth_code(event):
                yield r
            return
        if self._pending_df.has(ukey):
            async for r in self.try_df_token(event):
                yield r
            return

    async def df_bind_and_switch(self, event: AstrMessageEvent, user_key: str, token: str):
        """绑定水鱼 Token 并自动切换查分器。"""
        await self.user_store.set_divingfish_token(user_key, token)
        gid = _group_id(event)
        if gid:
            await self.group_store.set_prober("maimai", "divingfish", gid)
        yield self._message(
            event,
            "✅ 水鱼查分器绑定成功！已自动切换舞萌查分器为水鱼。\n"
            "如需使用落雪查分器，请发送：更改查分器 落雪",
        )

    async def unbind_divingfish(self, event: AstrMessageEvent):
        """解绑水鱼 Import-Token。"""
        ukey = _user_key(event)
        token = self.user_store.get_divingfish_token(ukey)
        if not token:
            yield self._message(event, "你还没有绑定水鱼查分器。")
            return
        await self.user_store.remove_divingfish_token(ukey)
        yield self._message(event, "✅ 已解绑水鱼查分器。")

    async def account_status(self, event: AstrMessageEvent):
        """查看当前账号绑定状态。"""
        ukey = _user_key(event)

        qq = self.user_store.get_qq(ukey)
        qq_status = f"✅ {qq}" if qq else "❌ 未绑定"

        lxns_token = self.user_store.get_lxns_token(ukey)
        token_expired = ukey in self._expired_tokens
        if lxns_token:
            lxns_status = "✅ 已授权"
        elif token_expired:
            lxns_status = "⚠️ 已失效"
        else:
            lxns_status = "❌ 未绑定"

        df_token = self.user_store.get_divingfish_token(ukey)
        divingfish_status = "✅ 已绑定" if df_token else "❌ 未绑定"

        lines = [
            "📋 **账号绑定状态**\n",
            "| 项目 | 状态 |",
            "|------|------|",
            f"| QQ 号 | {qq_status} |",
            f"| 落雪查分器 | {lxns_status} |",
            f"| 水鱼查分器 | {divingfish_status} |",
            "",
        ]

        if token_expired:
            lines.append("⚠️ **落雪授权已失效**，请重新绑定。")
            lines.append("")

        lines.extend([
            "---",
            "**绑定指引：**",
            "• `绑定QQ <QQ号>` — 绑定 QQ",
            "• `绑定落雪` — 授权落雪查分器（推荐）",
            "• `绑定水鱼` — 获取水鱼 Import-Token",
            "• `解绑QQ` — 取消 QQ 绑定",
            "• `解绑落雪` / `解绑水鱼` — 取消授权",
        ])
        if not qq and not lxns_token and not df_token:
            lines.append("")
            lines.append("⚠️ 你还没有绑定任何查分方式，请先绑定 QQ、水鱼或落雪。")

        yield self._message(event, "\n".join(lines))
