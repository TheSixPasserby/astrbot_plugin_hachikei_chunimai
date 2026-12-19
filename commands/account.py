"""账号绑定：绑定/解绑 QQ、落雪 OAuth、水鱼 Import-Token，账号状态。

使用 PendingManager 管理等待会话，消除裸 task 泄漏与 _pending_df_message 共享竞态。
"""

from __future__ import annotations

import re
import time
from typing import TYPE_CHECKING

from ..core.event import group_id as _group_id, plain_result, user_key as _user_key
from ..core.event import image_result
from ..data.plates import resolve_mai_plate_id
from ..render.plate_preview import render_plate_card
from .collections import find_collection
from .plate_catalog import find_plates
from .score_common import fetch_player_asset, render_image_async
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


_APPEARANCE = {
    "mai_icon_id": "舞萌头像", "chu_character_id": "中二角色", "mai_plate_id": "舞萌牌子", "chu_plate_id": "中二牌子",
    "mai_frame_id": "舞萌背景框", "b50_theme": "舞萌主题",
}
_THEMES = {"晴空": "prism", "彩虹": "prism", "圆": "circle", "环": "circle",
           "魔法": "magical", "绿": "magical"}


class AccountService:
    """账号绑定服务：封装 OAuth / 水鱼 Token 的等待状态与业务逻辑。"""

    def __init__(
        self,
        user_store: UserStore,
        group_store: GroupConfigStore,
        config: dict,
        lxns: LxnsAPI,
        cover_cache=None,
        runtime=None,
    ) -> None:
        self.user_store = user_store
        self.group_store = group_store
        self.config = config
        self.lxns = lxns
        self.cover_cache = cover_cache
        self.runtime = runtime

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

    async def _set_appearance(self, event: AstrMessageEvent, key: str, usage: str):
        args = event.get_message_str().split()[1:]
        uid = _user_key(event)
        if key == "mai_icon_id" and args and args[0].lower() in ("中二", "舞萌", "mai", "chu"):
            if args.pop(0).lower() in ("中二", "chu"):
                key = "chu_character_id"
        if key == "mai_plate_id":
            if args and args[0].lower() in ("中二", "舞萌", "mai", "chu"):
                game = args.pop(0).lower()
            else:
                gid = _group_id(event)
                game = self.user_store.get_game_mode(uid) or (
                    self.group_store.get_group_game_mode(gid) if gid else "maimai"
                )
            if game in ("中二", "chunithm", "chu"):
                key = "chu_plate_id"
        value = args[0].lower() if len(args) == 1 else ""
        plate = key in ("mai_plate_id", "chu_plate_id")
        details = {}
        icon = key in ("mai_icon_id", "chu_character_id")
        if plate or icon:
            game = "chunithm" if key.startswith("chu_") else "maimai"
            value = " ".join(args)
        if value in ("重置", "默认", "清除"):
            value = ""
        elif key == "b50_theme":
            value = _THEMES.get(value, value)
            if value not in ("prism", "circle", "magical"):
                yield self._message(event, usage)
                return
        elif icon and value and not re.fullmatch(r"[0-9]+", value):
            try:
                matches = await find_collection(self.runtime or self, game, value, picker=True)
            except Exception:
                yield self._message(event, "头像目录暂时不可用，请稍后再试或指定 ID。")
                return
            if len(matches) != 1:
                choices = "\n".join(f"#{r['id']} {r['name']}" for r in matches[:8])
                yield self._message(event, "请指定头像 ID：\n" + choices if choices else "未找到匹配的头像。")
                return
            value = str(matches[0]["id"])
        elif plate and value and not re.fullmatch(r"[0-9]+", value):
            pid = resolve_mai_plate_id(value)[0] if game == "maimai" else None
            if not pid:
                matches = await find_plates(self.runtime or self, game, value)
                if len(matches) != 1:
                    choices = "\n".join(f"#{r['id']} {r['name']}" for r in matches[:8])
                    yield self._message(event, "请指定牌子 ID：\n" + choices if choices else usage)
                    return
                details = matches[0]
                pid = details["id"]
            else:
                details["name"] = value
            value = str(pid)
        elif not re.fullmatch(r"[0-9]+", value):
            yield self._message(event, usage)
            return
        await self.user_store.set_pref(uid, key, value)
        if plate and value:
            cache = getattr(self.runtime, "chu_covers" if game == "chunithm" else "mai_covers", self.cover_cache)
            img = await fetch_player_asset(cache, game, "plate", value)
            if img is not None:
                title = f"{_APPEARANCE[key]}已设为 {details.get('name') or value}"
                pic = await render_image_async(render_plate_card, title, int(value), img,
                                               details.get("description") or "", details.get("genre") or "", game=game)
                if pic:
                    yield image_result(event, pic)
                    return
        action = f"已设为 {value}" if value else "已重置"
        yield self._message(event, f"{_APPEARANCE[key]}{action}。")

    async def set_icon(self, event: AstrMessageEvent):
        async for result in self._set_appearance(event, "mai_icon_id", "用法：设置头像 [mai|chu] <ID|关键词|重置>"):
            yield result

    async def set_plate(self, event: AstrMessageEvent):
        async for result in self._set_appearance(event, "mai_plate_id", "用法：设置牌子 [mai|chu] <ID|牌子名|重置>"):
            yield result

    async def set_frame(self, event: AstrMessageEvent):
        async for result in self._set_appearance(event, "mai_frame_id", "用法：设置背景框 <ID|重置>"):
            yield result

    async def set_theme(self, event: AstrMessageEvent):
        async for result in self._set_appearance(event, "b50_theme", "用法：设置主题 <circle|prism|magical|默认>"):
            yield result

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

        prefs = self.user_store.get_prefs(ukey)
        items = [f"{label} {prefs[k]}" for k, label in _APPEARANCE.items() if prefs.get(k)]
        if items:
            lines.extend(["个人外观：" + " · ".join(items), ""])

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

    async def set_prober(self, event: AstrMessageEvent, game: str):
        """设置个人默认查分器。"""
        parts = event.get_message_str().strip().lstrip("/").split()
        choices = {"水鱼": "divingfish", "落雪": "lxns", "自动": ""}
        if len(parts) != 2 or parts[1] not in choices:
            yield plain_result(event, "用法：设置查分器 水鱼 / 落雪 / 自动")
            return
        game = {"中二数据源": "chunithm", "舞萌数据源": "maimai"}.get(parts[0], game)
        await self.user_store.set_pref(_user_key(event), f"prober_{game}", choices[parts[1]])
        hint = "（中二成绩接口目前仅支持落雪）" if game == "chunithm" and parts[1] == "水鱼" else ""
        yield plain_result(event, f"个人 {game} 查分器已设为{parts[1]}{hint}")
