"""别名命令：别名管理、投票、查询、WebSocket 推送。"""

from __future__ import annotations

import asyncio
import json
import re
from typing import TYPE_CHECKING, Any

from ..core.errors import MaimaiError, describe_error
from ..core.event import group_id as get_group_id, plain_result
from ..core.logging import get_logger
from ..core.models import PushAliasStatus
from ..data.mai_data import MusicDataManager

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent
    from ..clients.divingfish import MaimaiAPI

logger = get_logger(__name__)

_ALIAS_QUERY_RE = re.compile(r"^(?:id\s?)?(.+?)\s*有什么别[名称]$")
_ALIAS_APPLY_RE = re.compile(r"^(?:aliasadd|添加别名|增加别名|增添别名|添加别称)\s+(.+)$", re.I)
_ALIAS_LOCAL_RE = re.compile(r"^(?:aliaslocal|添加本地别名|添加本地别称)\s+(.+)$", re.I)
_ALIAS_AGREE_RE = re.compile(r"^(?:aliasvote|同意别名|同意别称)\s+(.+)$", re.I)
_ALIAS_PUSH_TOGGLE_RE = re.compile(
    r"^(?:(开启|关闭)(?:别名推送|别称推送)|aliastoggle\s*(开启|关闭|on|off))$",
    re.I,
)


def _safe_int(val: Any, default: int | None = None) -> int | None:
    try:
        return int(str(val).strip())
    except (ValueError, TypeError):
        return default


async def update_alias_handler(
    event: AstrMessageEvent,
    data_mgr: MusicDataManager,
    **_: Any,
):
    """更新别名库。"""
    try:
        await data_mgr.load_alias_data()
        yield plain_result(event, f"✅ 别名库已更新，共 {len(data_mgr.alias_list)} 条。")
    except Exception as e:
        yield plain_result(event, f"更新失败：{e}")


async def alias_query_handler(
    event: AstrMessageEvent,
    data_mgr: MusicDataManager,
    **_: Any,
):
    """查询歌曲别名：X有什么别名。"""
    try:
        text = event.get_message_str().strip()
        m = _ALIAS_QUERY_RE.match(text)
        if not m:
            return

        query = m.group(1).strip()
        music, candidates = data_mgr.resolve_music(query)
        if not music:
            music = candidates[0] if candidates else None
        if not music:
            yield plain_result(event, "未找到匹配的歌曲。")
            return

        aliases = data_mgr.get_aliases_for_music(music.id)
        if aliases:
            yield plain_result(
                event,
                f"🎵 {music.title} (ID:{music.id}) 的别名：\n" + "\n".join(f"  - {a}" for a in aliases),
            )
        else:
            yield plain_result(event, f"🎵 {music.title} 暂无别名。")

    except Exception as e:
        yield plain_result(event, f"查询失败：{e}")


async def alias_apply_handler(
    event: AstrMessageEvent,
    api: MaimaiAPI,
    data_mgr: MusicDataManager,
    uuid: str = "",
    **_: Any,
):
    """提交别名申请（支持 `aliasadd` 与 `添加别名`）。"""
    try:
        text = event.get_message_str().strip()
        m = _ALIAS_APPLY_RE.match(text)
        if not m:
            yield plain_result(event, "用法：添加别名 <歌曲ID/名称> <别名>")
            return

        args = m.group(1).strip().split(maxsplit=1)
        if len(args) < 2:
            yield plain_result(event, "用法：添加别名 <歌曲ID/名称> <别名>")
            return

        query, alias_name = args[0].strip(), args[1].strip()
        music, candidates = data_mgr.resolve_music(query)
        if not music:
            music = candidates[0] if candidates else None
        if not music:
            yield plain_result(event, "未找到匹配的歌曲。")
            return

        user_id = _safe_int(event.get_sender_id())
        if user_id is None:
            yield plain_result(event, "当前平台用户 ID 非纯数字，暂无法向柚子别名服务器提交申请。")
            return
        gid = _safe_int(get_group_id(event), default=0) or 0

        await api.post_alias(int(music.id), alias_name, user_id, gid, uuid)
        yield plain_result(event, f"✅ 别名申请已提交：{music.title} -> {alias_name}")

    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        logger.exception("提交别名异常")
        yield plain_result(event, f"提交失败：{e}")


async def alias_local_apply_handler(
    event: AstrMessageEvent,
    data_mgr: MusicDataManager,
    **_: Any,
):
    """添加本地别名（支持 `aliaslocal` 与 `添加本地别名`）。"""
    try:
        text = event.get_message_str().strip()
        m = _ALIAS_LOCAL_RE.match(text)
        if not m:
            yield plain_result(event, "用法：添加本地别名 <歌曲ID/名称> <别名>")
            return

        args = m.group(1).strip().split(maxsplit=1)
        if len(args) < 2:
            yield plain_result(event, "用法：添加本地别名 <歌曲ID/名称> <别名>")
            return

        query, alias_name = args[0].strip(), args[1].strip()
        music, candidates = data_mgr.resolve_music(query)
        if not music:
            music = candidates[0] if candidates else None
        if not music:
            yield plain_result(event, "未找到匹配的歌曲。")
            return

        added = await data_mgr.add_local_alias(music, alias_name)
        if added:
            yield plain_result(event, f"✅ 本地别名已添加：{music.title} -> {alias_name}")
        else:
            yield plain_result(event, "该别名已存在。")

    except Exception as e:
        yield plain_result(event, f"添加失败：{e}")


async def alias_agree_handler(
    event: AstrMessageEvent,
    api: MaimaiAPI,
    **_: Any,
):
    """同意别名投票（支持 `aliasvote` 与 `同意别名`）。"""
    try:
        text = event.get_message_str().strip()
        m = _ALIAS_AGREE_RE.match(text)
        if not m:
            yield plain_result(event, "用法：同意别名 <投票Tag>")
            return

        tag = m.group(1).strip()
        user_id = _safe_int(event.get_sender_id())
        if user_id is None:
            yield plain_result(event, "当前平台用户 ID 非纯数字，暂无法参与柚子别名投票。")
            return
        result = await api.post_agree_user(tag, user_id)
        yield plain_result(event, f"✅ 已投票：{result}")

    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        yield plain_result(event, f"投票失败：{e}")


async def alias_status_handler(
    event: AstrMessageEvent,
    api: MaimaiAPI,
    **_: Any,
):
    """查看当前投票。"""
    try:
        statuses = await api.get_alias_status()
        if not statuses:
            yield plain_result(event, "当前没有进行中的别名投票。")
            return

        lines = ["📋 当前别名投票"]
        for s in statuses:
            lines.append(f"  [{s.Tag}] {s.Name} -> {s.ApplyAlias} (票数:{s.Votes})")
        yield plain_result(event, "\n".join(lines))

    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        yield plain_result(event, f"查询失败：{e}")


async def alias_push_handler(
    event: AstrMessageEvent,
    group_store,
    **_: Any,
):
    """开启/关闭别名推送（群级，支持中英文命令）。"""
    try:
        text = event.get_message_str().strip()
        m = _ALIAS_PUSH_TOGGLE_RE.match(text)
        if not m:
            yield plain_result(event, "用法：开启别名推送 / 关闭别名推送（或 aliastoggle 开启/关闭）")
            return

        action = (m.group(1) or m.group(2) or "").lower()
        enable = action in ("开启", "on")
        gid = get_group_id(event)
        if not gid:
            yield plain_result(event, "此命令只能在群聊中使用。")
            return

        await group_store.toggle_alias_push(gid, enable)
        if enable:
            session = getattr(event, "unified_msg_origin", "") or ""
            if session:
                await group_store.set_and_save_alias_push_session(gid, session)
        else:
            await group_store.remove_alias_push_session(gid)
        yield plain_result(event, f"✅ 群别名推送已{'开启' if enable else '关闭'}。")

    except Exception as e:
        yield plain_result(event, f"操作失败：{e}")


# --- WebSocket 别名推送服务 ---

class AliasPushService:
    """WebSocket 别名推送后台服务。"""

    def __init__(self, api: MaimaiAPI, uuid: str) -> None:
        self.api = api
        self.uuid = uuid
        self._task: asyncio.Task | None = None

    async def start(self, context, group_store) -> None:
        if self._task:
            return
        self._task = asyncio.create_task(self._run(context, group_store))

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
            self._task = None

    async def _run(self, context, group_store) -> None:
        try:
            import aiohttp
        except ImportError:
            logger.warning("aiohttp 未安装，别名推送不可用")
            return

        url = f"wss://www.yuzuchan.moe/api/maimaidx/ws/{self.uuid}"
        proxy = self.api.http_proxy
        while True:
            try:
                async with aiohttp.ClientSession(trust_env=proxy is None) as session:
                    async with session.ws_connect(url, proxy=proxy) as ws:
                        logger.info("别名推送 WebSocket 已连接")
                        async for msg in ws:
                            if msg.type == aiohttp.WSMsgType.TEXT:
                                await self._handle_message(msg.data, context, group_store)
                            elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                                break
            except asyncio.CancelledError:
                return
            except Exception as e:
                logger.warning(f"别名推送 WebSocket 断开: {e}，60秒后重连")
            await asyncio.sleep(60)

    async def _handle_message(self, data: str, context, group_store) -> None:
        try:
            msg = json.loads(data)
            status = PushAliasStatus.model_validate(msg)
            text = f"🔔 别名{status.Type}: {status.Status.Name}"
            if hasattr(status.Status, "ApplyAlias"):
                text += f" -> {status.Status.ApplyAlias}"
            await self._broadcast(context, group_store, text)
        except Exception as e:
            logger.warning(f"处理别名推送消息失败: {e}")

    async def _broadcast(self, context, group_store, text: str) -> None:
        sessions = group_store.get_all_alias_push_sessions()
        if not sessions:
            return

        try:
            from astrbot.api.message_components import Plain
            from astrbot.core.message.message_event_result import MessageChain
        except ImportError:
            logger.warning("无法导入 AstrBot 消息组件，跳过广播")
            return

        for gid, session in sessions.items():
            if not group_store.is_alias_push_enabled(gid) or not session:
                continue
            try:
                chain = MessageChain(chain=[Plain(text)])
                await context.send_message(session, chain)
            except Exception as e:
                logger.debug(f"别名推送广播到 {gid} 失败: {e}")
