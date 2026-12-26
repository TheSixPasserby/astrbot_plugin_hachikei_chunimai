"""查分公共辅助：落雪玩家解析、封面预取与图片后台渲染封装。"""

from __future__ import annotations

import asyncio
import re
from time import perf_counter
from typing import TYPE_CHECKING, Any, Callable

from ..core.logging import get_logger
from ..render.image_utils import card_to_base64

from dataclasses import dataclass, field
from ..data.filters import ALL_VERSIONS, CHU_VERSIONS, chu_version
from ..data.mai_data import MusicDataManager, achievements_label
from ..data.unified import UnifiedScore, from_chunithm, from_lxns_maimai, from_divingfish_chart, chu_rating
from ..render.b50 import B50PlayerMeta
from ..render.b30 import B30PlayerMeta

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
    """按优先级解析落雪玩家：显式好友码 > OAuth Token > QQ 开发者 API。

    返回 ``(player_dict, friend_code, use_oauth)``。
    """
    player: dict | None = None
    fc: int | None = None
    use_oauth = False

    if friend_code is not None:
        player = await (
            lxns.chu_player_by_fc(friend_code) if game == "chunithm" else lxns.mai_player_by_fc(friend_code)
        )
        fc = (player or {}).get("friend_code") or friend_code
        return player, fc, False

    if lxns_token:
        try:
            player = await lxns.oauth_get_player(lxns_token, game)
            fc = (player or {}).get("friend_code")
            use_oauth = bool(player)
        except Exception as e:
            logger.warning(f"落雪 OAuth 查询失败 ({game}): {e}")

    if not player and qq:
        player = await (lxns.chu_player_by_qq(qq) if game == "chunithm" else lxns.mai_player_by_qq(qq))
        fc = (player or {}).get("friend_code")

    return player, fc, use_oauth


async def fetch_avatar(
    cache: CoverCache | None,
    url: str,
    key: str,
    *,
    timeout: float = 3.0,
):
    """安全拉取玩家头像，失败或未配置缓存时返回 None。"""
    if cache is None or not url:
        return None
    try:
        return await cache.get_image_url(url, cache_key=key, timeout=timeout)
    except Exception:
        return None


async def prefetch_covers(
    cover_cache: CoverCache | None,
    scores: list,
    music_id_fn: Callable[[Any], int] = lambda s: s.music_id,
    *,
    completion: bool = False,
) -> dict[int, object]:
    """并发预取封面，返回 ``music_id -> PIL.Image``。"""
    if not cover_cache or not scores:
        return {}
    ids = list(dict.fromkeys(music_id_fn(s) for s in scores))
    start = perf_counter()
    if hasattr(cover_cache, "get_thumbnails"):
        imgs = await cover_cache.get_thumbnails(ids, completion=completion)
    else:
        imgs = await cover_cache.get_many(ids)
    logger.debug(f"预取曲绘 {len(ids)} 张，耗时 {(perf_counter()-start)*1000:.0f} ms")
    return dict(zip(ids, imgs))


async def render_image_async(
    render_fn: Callable[..., Any],
    *args: Any,
    label: str = "图片",
    **kwargs: Any,
) -> str | None:
    """在工作线程中执行图片渲染并编码为纯 base64 字符串，失败返回 None。"""

    queued = perf_counter()

    def _sync() -> str | None:
        try:
            start = perf_counter()
            img = render_fn(*args, **kwargs)
            drawn = perf_counter()
            payload = card_to_base64(img)
            logger.debug(
                f"图片准备完成 {img.width}×{img.height}，排队 {(start-queued)*1000:.0f} ms，"
                f"绘制 {(drawn-start)*1000:.0f} ms，编码 {(perf_counter()-drawn)*1000:.0f} ms，"
                f"Base64 {len(payload)/1024:.0f} KiB"
            )
            return payload
        except Exception as e:
            logger.warning(f"{label}渲染失败: {e}")
            return None

    return await asyncio.to_thread(_sync)


async def fetch_player_asset(cache: CoverCache | None, game: str, kind: str, asset):
    """按游戏、资源种类和数字 ID 隔离缓存，兼容落雪对象与本地偏好。"""
    asset_id = str(asset.get("id") if isinstance(asset, dict) else asset)
    if not asset_id.isascii() or not asset_id.isdigit():
        return None
    url = f"https://assets2.lxns.net/{game}/{kind}/{asset_id}.png"
    return await fetch_avatar(cache, url, f"lxns_{game}_{kind}_{asset_id}")


@dataclass
class MaiPlayerBundle:
    name: str
    rating: float
    scores: list[UnifiedScore]
    meta: B50PlayerMeta | B30PlayerMeta
    prober: str
    b15_keys: set[tuple[int, int]] = field(default_factory=set)
    partial: bool = False


def enrich_score(s, mgr, chu=False):
    i = s.level_index
    m = mgr.find_by_id(s.music_id) if chu else mgr.music_list.by_id(s.music_id)
    if m:
        s.title = m.title
        if chu:
            s.ds = m.get_level_value(i) or s.ds
            diff = next((d for d in m.difficulties if d.get("difficulty") == i), {})
            s.version = chu_version(diff.get("version") or m.version)
            s.charter = diff.get("note_designer") or ""
            s.genre = m.genre
            s.is_new = s.version == CHU_VERSIONS[-1]
        elif 0 <= i < len(m.ds):
            s.ds = m.ds[i]
            s.type = m.type
            s.genre = m.basic_info.genre
            s.version = m.basic_info.version
            s.is_new = m.basic_info.is_new
            if i < len(m.charts):
                s.charter = m.charts[i].charter
                s.max_dx_score = sum(m.charts[i].notes) * 3
            if m.stats and i < len(m.stats):
                s.fit_diff = getattr(m.stats[i], "fit_diff", None)
    if chu:
        s.rating = s.rating or chu_rating(s.ds or 0, s.score or 0)
    else:
        s.rating = int(
            s.rating
            or MusicDataManager.compute_ra(s.ds or 0, s.achievements or 0, is_ap=s.fc in ("ap", "app"))
        )
        s.rate = s.rate or achievements_label(s.achievements or 0)
    return s


async def lxns_rows(rt, event, game, endpoint, friend_code=None):
    creds = await rt.resolve_credentials(event)
    api = rt.lxns
    player, fc, oauth = await resolve_lxns_player(
        api, game, lxns_token=creds.lxns_token, qq=creds.qq, friend_code=friend_code
    )
    if not player:
        raise ValueError("请绑定落雪或提供好友码。")
    if endpoint == "score_history" and fc and hasattr(api, "player_rating_trend"):
        try:
            daily = await api.player_rating_trend(fc, game)
            if daily:
                return player, daily
        except Exception:
            logger.debug("落雪趋势接口不可用，尝试历史接口")
    rows = None
    if oauth:
        try:
            rows = await getattr(api, "oauth_get_" + endpoint)(creds.lxns_token, game)
        except Exception:
            if not fc:
                raise
    if rows is None and fc:
        rows = await getattr(api, ("chu_" if game == "chunithm" else "mai_") + endpoint)(fc)
    return player, rows or []


async def lxns_bundle(rt, event, game, endpoint="scores", friend_code=None):
    p, rows = await lxns_rows(rt, event, game, endpoint, friend_code)
    chu = game == "chunithm"
    mgr = rt.chu_data if chu else rt.music_data
    cache = rt.chu_covers if chu else rt.mai_covers
    # 好友码 /scores 可能仅含评级和灯色，不能把缺失的数值当成零分。
    field_name = "score" if chu else "achievements"
    partial = any(row.get(field_name) is None for row in rows)
    if partial:
        fc = p.get("friend_code") or friend_code
        if not fc or endpoint != "scores":
            raise ValueError("缺少详细成绩，请绑定落雪。")
        best = await (rt.lxns.chu_bests(fc) if chu else rt.lxns.mai_bests(fc))
        keys = ("bests", "new_bests") if chu else ("standard", "dx")
        rows = [row for key in keys for row in (best.get(key) or [])]
    scores = []
    for row in rows:
        s = (from_chunithm if chu else from_lxns_maimai)(row, ds=row.get("level_value") or row.get("ds"))
        s.upload_time = row.get("upload_time") or row.get("play_time") or ""
        scores.append(enrich_score(s, mgr, chu))
    meta = (
        B30PlayerMeta()
        if chu
        else B50PlayerMeta(
            prober="lxns", course_rank=p.get("course_rank") or 0, class_rank=p.get("class_rank") or 0
        )
    )
    trophy = p.get("trophy")
    if isinstance(trophy, dict):
        meta.trophy_text = trophy.get("name") or ""
        meta.trophy_color = trophy.get("color") or ""
    if chu:
        meta.over_power = float(p.get("over_power") or 0)
        meta.over_power_progress = float(p.get("over_power_progress") or 0)
        emblem = p.get("class_emblem")
        if isinstance(emblem, dict):
            meta.class_emblem_base = int(emblem.get("base") or 0)
            meta.class_emblem_medal = int(emblem.get("medal") or 0)
    meta.avatar, meta.nameplate, frame = await asyncio.gather(
        fetch_player_asset(
            cache, game, "character" if chu else "icon", p.get("character" if chu else "icon")
        ),
        fetch_player_asset(cache, game, "plate", p.get("name_plate")),
        fetch_player_asset(cache, game, "frame", None if chu else p.get("frame")),
    )
    if not chu:
        meta.frame = frame
    return MaiPlayerBundle(
        p.get("name") or "玩家",
        p.get("rating") or 0,
        scores,
        meta,
        "lxns",
        {
            (s.music_id, s.level_index)
            for s in sorted((x for x in scores if x.is_new), key=lambda x: -x.rating)[:15]
        },
        partial,
    )


async def fetch_chu_all_scores(rt, event, friend_code=None):
    return await lxns_bundle(rt, event, "chunithm", friend_code=friend_code)


async def fetch_mai_all_scores(rt, event, username="", *, prober=None):
    source = prober or rt.get_prober(event, "maimai")
    if username.isdigit() or (source == "lxns" and not username):
        return await lxns_bundle(rt, event, "maimai", friend_code=int(username) if username else None)
    source = "divingfish"
    c = await rt.resolve_credentials(event)
    if not username and not c.df_token and not c.qq:
        raise ValueError("请绑定水鱼或设置查分器为落雪。")
    args = {"username": username} if username else {"qqid": c.qq}
    token = c.df_token if not username else ""
    api = rt.api
    profile = await api.query_user_b50(**({"token": token} if token else args))
    charts = profile.charts
    recent = (charts.dx or []) if charts else []
    best = ((charts.sd or []) if charts else []) + recent
    partial = False
    try:
        rows = (
            await api.query_player_records(import_token=token)
            if token
            else await api.query_user_plate(**args, version=ALL_VERSIONS)
        )
    except Exception:
        if not best:
            raise
        partial = True
        rows = []
    partial = partial or bool(best and not rows)
    all_rows = {(r.song_id, r.level_index): r for r in [*rows, *best]}
    scores = [enrich_score(from_divingfish_chart(r), rt.music_data) for r in all_rows.values()]
    meta = B50PlayerMeta(
        prober=source, course_rank=profile.additional_rating or 0, plate_text=profile.plate or ""
    )
    if not username and c.qq:
        meta.avatar = await fetch_avatar(
            rt.mai_covers, f"https://q1.qlogo.cn/g?b=qq&nk={c.qq}&s=100", f"qq_{c.qq}"
        )
    return MaiPlayerBundle(
        profile.nickname or username or "玩家",
        profile.rating or 0,
        scores,
        meta,
        source,
        {(r.song_id, r.level_index) for r in recent},
        partial,
    )


def _split_text_flag(text):
    text = text.strip()
    match = re.search(r"(?:文字|纯文本|(?<![a-z])text)$", text, re.I)
    return (text[:match.start()].rstrip(), True) if match else (text, False)


async def optional_jacket(cache, music_id):
    if cache:
        try:
            return await cache.get(int(music_id))
        except Exception:
            logger.debug("分数线曲绘不可用")
    return None
