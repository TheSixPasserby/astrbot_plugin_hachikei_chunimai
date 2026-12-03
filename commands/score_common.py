"""查分公共辅助：落雪玩家解析、封面预取与图片后台渲染封装。"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any, Callable

from ..core.logging import get_logger
from ..render.image_utils import image_to_base64

if TYPE_CHECKING:
    from ..clients.cover import CoverCache
    from ..clients.lxns import LxnsAPI

logger = get_logger(__name__)


async def resolve_lxns_player(
    lxns: LxnsAPI,
    game: str,
    *,
    lxns_token: str = "",
    qq: int | None = None,
    friend_code: int | None = None,
) -> tuple[dict | None, int | None, bool]:
    """按优先级解析落雪玩家：OAuth Token > QQ 开发者 API > 好友码。

    返回 ``(player_dict, friend_code, use_oauth)``。
    """
    player: dict | None = None
    fc: int | None = None
    use_oauth = False

    if lxns_token:
        try:
            player = await lxns.oauth_get_player(lxns_token, game)
            fc = player.get("friend_code")
            use_oauth = True
        except Exception as e:
            logger.warning(f"落雪 OAuth 查询失败 ({game}): {e}")

    if not player and qq:
        player = await (
            lxns.chu_player_by_qq(qq) if game == "chunithm" else lxns.mai_player_by_qq(qq)
        )
        fc = player.get("friend_code")
    elif not player and friend_code is not None:
        player = await (
            lxns.chu_player_by_fc(friend_code) if game == "chunithm" else lxns.mai_player_by_fc(friend_code)
        )
        fc = player.get("friend_code") or friend_code

    return player, fc, use_oauth


async def prefetch_covers(
    cover_cache: CoverCache | None,
    scores: list,
    music_id_fn: Callable[[Any], int] = lambda s: s.music_id,
) -> dict[int, object]:
    """并发预取封面，返回 ``music_id -> PIL.Image``。"""
    if not cover_cache or not scores:
        return {}
    ids = [music_id_fn(s) for s in scores]
    imgs = await cover_cache.get_many(ids)
    return dict(zip(ids, imgs))


async def render_image_async(
    render_fn: Callable[..., Any],
    *args: Any,
    label: str = "图片",
    **kwargs: Any,
) -> str | None:
    """在工作线程中执行图片渲染并编码为纯 base64 字符串，失败返回 None。"""
    def _sync() -> str | None:
        try:
            img = render_fn(*args, **kwargs)
            return image_to_base64(img)
        except Exception as e:
            logger.warning(f"{label}渲染失败: {e}")
            return None

    return await asyncio.to_thread(_sync)
