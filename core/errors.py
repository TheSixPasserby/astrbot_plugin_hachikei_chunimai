"""自定义异常类与中文错误描述映射。"""

from __future__ import annotations


class MaimaiError(Exception):
    """maimai / CHUNITHM 相关操作的基础异常。"""


class UserNotFoundError(MaimaiError):
    """用户在查分器中未找到。"""


class UserNotExistsError(MaimaiError):
    """用户不存在。"""


class UserDisabledQueryError(MaimaiError):
    """用户关闭了查询功能。"""


class TokenError(MaimaiError):
    """Token 相关错误。"""


class TokenNotFoundError(TokenError):
    """Token 未找到。"""


class TokenDisableError(TokenError):
    """Token 已被禁用。"""


class ServerError(MaimaiError):
    """服务器错误。"""


class MusicNotPlayError(MaimaiError):
    """歌曲未游玩。"""


class MusicNotFoundError(MaimaiError):
    """歌曲未找到。"""


class AliasNotFoundError(MaimaiError):
    """别名未找到。"""


class PermissionDeniedError(MaimaiError):
    """权限不足。"""


class MaimaiDependencyError(MaimaiError):
    """依赖库缺失或版本不兼容。"""


# 异常 -> 用户友好中文消息 的映射
_ERROR_MESSAGES: dict[type[MaimaiError], str] = {
    UserNotFoundError: "查分器里没有找到该用户。可发送 `绑定水鱼`、`绑定QQ <QQ号>` 或 `绑定账号` 查看绑定指引。",
    UserNotExistsError: "查分器里没有这个用户。若你用的是自己的账号，请发送 `绑定水鱼` 或 `绑定QQ <QQ号>` 后重试。",
    UserDisabledQueryError: "该用户关闭了第三方查询权限。请在查分器隐私设置中开启，或使用 `绑定落雪` / `绑定水鱼` 进行本人授权查询。",
    TokenNotFoundError: "未找到 Token，请发送 `绑定水鱼` 获取 Import-Token。",
    TokenDisableError: "Token 已被禁用，请在查分器中重新启用。",
    TokenError: "Token 错误，请重新绑定。",
    ServerError: "查分器服务器错误，请稍后再试。",
    MusicNotPlayError: "未查询到该歌曲的游玩记录。",
    MusicNotFoundError: "未找到匹配的歌曲。",
    AliasNotFoundError: "未找到匹配的别名。",
    PermissionDeniedError: "权限不足，需要管理员权限。",
}


def describe_error(exc: Exception) -> str:
    """将异常转换为用户友好的中文消息。"""
    if isinstance(exc, MaimaiDependencyError):
        return f"依赖错误：{exc}"
    if isinstance(exc, ServerError):
        detail = str(exc).strip()
        return f"服务器错误：{detail}" if detail else _ERROR_MESSAGES[ServerError]
    for exc_type, msg in _ERROR_MESSAGES.items():
        if isinstance(exc, exc_type):
            return msg
    return f"未知错误：{type(exc).__name__}: {exc}"
