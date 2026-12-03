"""跨平台事件信息提取与响应构造。"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent, MessageEventResult

_AT_PATTERN = re.compile(r"@(\S+)")


def user_key(event: AstrMessageEvent) -> str:
    """返回全局唯一用户键 ``<platform>:<sender_id>``。"""
    return f"{event.get_platform_name()}:{event.get_sender_id()}"


def group_id(event: AstrMessageEvent) -> str:
    """跨平台获取群/频道/会话 ID（含 QQ 官方频道与 group_openid 回退）。"""
    try:
        gid = event.get_group_id()
        if gid:
            return str(gid)
    except Exception:
        pass
    try:
        msg = event.message_obj
        for attr in ("group_id", "channel_id", "group_openid"):
            val = getattr(msg, attr, None)
            if val:
                return str(val)
    except Exception:
        pass
    try:
        sid = event.session_id
        if sid:
            return str(sid)
    except Exception:
        pass
    return ""


def is_group_message(event: AstrMessageEvent) -> bool:
    """判断是否来自群聊/频道（不将私聊 session_id 误判为群聊）。"""
    try:
        if event.get_group_id():
            return True
    except Exception:
        pass
    try:
        msg = event.message_obj
        for attr in ("group_id", "channel_id", "group_openid"):
            if getattr(msg, attr, None):
                return True
    except Exception:
        pass
    return False


def is_self_message(event: AstrMessageEvent) -> bool:
    """判断消息是否由机器人自身发出。"""
    try:
        return event.get_sender_id() == event.get_self_id()
    except AttributeError:
        return False


def extract_at_qq(event: AstrMessageEvent) -> int | None:
    """从 @提及 组件中提取首个数字 QQ 号。"""
    try:
        from astrbot.api.message_components import At
        for comp in event.get_messages():
            if isinstance(comp, At):
                val = str(comp.qq).strip()
                if val.isdigit():
                    return int(val)
    except Exception:
        pass
    return None


def extract_at_targets(event: AstrMessageEvent) -> list[str]:
    """从消息中提取所有 @提及 的用户 ID 字符串。"""
    targets: list[str] = []
    try:
        from astrbot.api.message_components import At
        for comp in event.get_messages():
            if isinstance(comp, At):
                targets.append(str(comp.qq))
    except Exception:
        pass
    if not targets:
        try:
            text = event.get_message_str()
            for m in _AT_PATTERN.finditer(text):
                targets.append(m.group(1))
        except Exception:
            pass
    return targets


def get_platform_adapter_name(event: AstrMessageEvent) -> str:
    """归一化平台适配器名称。"""
    name = event.get_platform_name().lower()
    if "onebot" in name or "aiocqhttp" in name or "napcat" in name:
        return "onebot"
    if "kook" in name:
        return "kook"
    return "qq_official"


def plain_result(event: AstrMessageEvent, text: str) -> MessageEventResult:
    """构造纯文本消息结果（兼容仅有 make_result 或 plain_result 的事件/桩件）。"""
    if hasattr(event, "plain_result"):
        return event.plain_result(text)
    if hasattr(event, "make_result"):
        return event.make_result().message(text)
    from astrbot.api.event import MessageEventResult
    return MessageEventResult().message(text)


def markdown_result(event: AstrMessageEvent, text: str) -> MessageEventResult:
    """构造 Markdown 文本结果。"""
    res = event.make_result()
    if hasattr(res, "use_markdown"):
        res = res.use_markdown(True)
    return res.message(text)


def image_result(event: AstrMessageEvent, b64: str) -> MessageEventResult:
    """构造 base64 图片结果（要求 b64 不含 ``base64://`` 前缀）。"""
    return event.make_result().base64_image(b64)
