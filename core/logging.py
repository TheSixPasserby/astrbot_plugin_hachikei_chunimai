"""统一日志获取：在 AstrBot 环境使用框架 logger，单测/离线环境回退标准库 logging。"""

from __future__ import annotations

import logging


def get_logger(name: str = "astrbot_plugin_hachikei_chunimai"):
    """返回日志记录器。"""
    try:
        from astrbot.api import logger as astrbot_logger
        return astrbot_logger
    except ImportError:
        return logging.getLogger(name)
