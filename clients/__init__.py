"""外部集成客户端包：DivingFish / Yuzuchan / Lxns / 二维码同步 / 封面缓存 / QQ 官Bot 指令面板。"""

from .qqbot_panel import DEFAULT_QQBOT_COMMANDS, PanelCommandItem, QQBotPanelClient

__all__ = [
    "DEFAULT_QQBOT_COMMANDS",
    "PanelCommandItem",
    "QQBotPanelClient",
]
