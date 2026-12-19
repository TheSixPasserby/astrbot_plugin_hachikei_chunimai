"""CHUNITHM 命令：B30、单曲查询、搜歌、ID 查询、别名查询。"""

from __future__ import annotations

import asyncio
import re
from typing import TYPE_CHECKING, Any

from ..clients.lxns import full_song_list
from ..clients.cover import CoverCache
from ..core.errors import MaimaiError, describe_error
from ..core.event import extract_at_qq, image_result, markdown_result, plain_result
from ..core.logging import get_logger
from ..core.utils import fmt_rate
from ..data.chu_data import (
    CHU_CHAIN_LABELS,
    CHU_CLEAR_LABELS,
    CHU_DIFF_LABELS,
    CHU_FC_LABELS,
    ChuDataManager,
    chu_rank_label,
)
from ..data.unified import chu_rating, from_chunithm
from ..render.b30 import B30PlayerMeta, render_b30
from .score_common import enrich_score, fetch_avatar, fetch_player_asset, prefetch_covers, render_image_async, resolve_lxns_player

from .song_card import song_picture

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent
    from ..clients.lxns import LxnsAPI

logger = get_logger(__name__)

_CHU_ALIAS_QUERY_RE = re.compile(r"^(.+)\s有什么别[名称]$")
_CHU_ALIAS_SEARCH_RE = re.compile(r"^(.+?)(是什么歌|是啥歌)$")


def _format_chu_song_detail(song) -> str:
    levels = " / ".join(f"{d.get('level', '?')}" for d in song.difficulties)
    return (
        f"🎵 {song.title} (ID:{song.id})\n"
        f"  曲师: {song.artist}\n"
        f"  分类: {song.genre} | BPM: {song.bpm}\n"
        f"  难度: {levels}"
    )


async def chu_b30_handler(
    event: AstrMessageEvent,
    lxns: LxnsAPI,
    data_mgr: ChuDataManager,
    qq: int | None = None,
    lxns_token: str = "",
    cover_cache: CoverCache | None = None,
    user_prefs: dict[str, str] | None = None,
    b50: bool = False,
    **_: Any,
):
    """CHUNITHM B30 查询（优先复用 ChuDataManager 缓存定数表）。"""
    prefs = user_prefs or {}
    try:
        args = event.get_message_str().strip().split(maxsplit=1)
        query = args[1].strip() if len(args) > 1 else None
        fc_arg = int(query) if query and query.isdigit() else None

        ds_map = data_mgr.get_ds_map()
        if not ds_map:
            try:
                song_data = await full_song_list(lxns.chu_song_list)
                for s in song_data.get("songs", []):
                    sid = int(s["id"])
                    for diff in s.get("difficulties", []):
                        ds_map[(sid, diff["difficulty"])] = diff["level_value"]
            except Exception as e:
                logger.warning(f"CHUNITHM 歌曲数据加载失败: {e}")

        if qq is None:
            qq = extract_at_qq(event)

        player, friend_code, use_oauth = await resolve_lxns_player(
            lxns, "chunithm", lxns_token=lxns_token, qq=qq, friend_code=fc_arg
        )
        if not player or not friend_code:
            yield plain_result(event, "未找到玩家。请先执行 `绑定QQ <QQ号>` 绑定，或使用 `绑定落雪` 授权。")
            return

        bests_data = (
            await lxns.oauth_get_bests(lxns_token, "chunithm")
            if use_oauth
            else await lxns.chu_bests(friend_code)
        )
        bests = bests_data.get("bests") or []
        selections = bests_data.get("selections") or []
        new_bests = bests_data.get("new_bests") or []

        name = player.get("name", "未知")
        rating = player.get("rating", 0)

        def _to_unified(item: dict):
            return from_chunithm(
                item, ds=ds_map.get((int(item.get("id", 0)), int(item.get("level_index", 3))))
            )

        if b50:
            selections = []
            if not new_bests:
                rows = (await lxns.oauth_get_scores(lxns_token, "chunithm") if use_oauth
                        else await lxns.chu_scores(friend_code))
                old, new = [], []
                for row in rows or []:
                    score = enrich_score(_to_unified(row), data_mgr, chu=True)
                    if row.get("rating") is None and score.ds:
                        row = dict(row, rating=chu_rating(score.ds, score.score))
                    (new if row.get("is_new", score.is_new) else old).append(row)
                def top(items, count):
                    return sorted(items, key=lambda r: float(r.get("rating") or 0), reverse=True)[:count]
                new_bests = top(new, 20)
                bests = bests or top(old, 30)
            bests, new_bests = bests[:30], new_bests[:20]

        best_scores = [_to_unified(b) for b in bests]
        selection_scores = [_to_unified(s_) for s_ in selections]
        new_best_scores = [_to_unified(n) for n in new_bests]

        char_obj = player.get("character") or {}
        char_id = char_obj.get("id") if isinstance(char_obj, dict) else None
        char_id = prefs.get("chu_character_id") or char_id
        if char_id is not None:
            avatar_url = f"https://assets2.lxns.net/chunithm/character/{char_id}.png"
            avatar_key = f"chu_char_{char_id}"
        elif qq and fc_arg is None:
            avatar_url = f"https://q1.qlogo.cn/g?b=qq&nk={qq}&s=100"
            avatar_key = f"qq_{qq}"
        else:
            avatar_url = ""
            avatar_key = ""

        owns_cache = cover_cache is None
        cache = cover_cache or CoverCache(
            data_mgr.cover_dir, game="chunithm", lxns=lxns, http_proxy=lxns.http_proxy
        )
        try:
            covers, avatar, nameplate = await asyncio.gather(
                prefetch_covers(cache, best_scores + selection_scores + new_best_scores),
                fetch_avatar(cache, avatar_url, avatar_key),
                fetch_player_asset(cache, "chunithm", "plate", prefs.get("chu_plate_id") or player.get("name_plate")),
            )
        finally:
            if owns_cache:
                await cache.close()

        trophy = player.get("trophy") or {}
        class_emblem = player.get("class_emblem") or {}
        meta = B30PlayerMeta(
            prober="lxns",
            over_power=float(player.get("over_power") or 0.0),
            over_power_progress=float(player.get("over_power_progress") or 0.0),
            trophy_text=str(trophy.get("name", "")) if isinstance(trophy, dict) else "",
            trophy_color=str(trophy.get("color", "")) if isinstance(trophy, dict) else "",
            class_emblem_base=int(class_emblem.get("base") or 0) if isinstance(class_emblem, dict) else 0,
            class_emblem_medal=int(class_emblem.get("medal") or 0) if isinstance(class_emblem, dict) else 0,
            avatar=avatar, nameplate=nameplate,
        )

        sections = [("Best 30", best_scores), ("New 20" if b50 else "New Best 20", new_best_scores)]
        if not b50:
            sections.append(("Selection 10", selection_scores))
        b64 = await render_image_async(
            render_b30,
            name,
            float(rating or 0),
            sections,
            covers,
            meta=meta,
            label="B30 图片",
        )
        if b64:
            yield image_result(event, b64)
            return

        lines = [f"🎵 {name} 的 CHUNITHM Rating 构成", f"总 Rating: {rating}", ""]

        def _fmt_song(s: dict) -> str:
            idx = int(s.get("level_index", 3))
            diff = CHU_DIFF_LABELS[idx] if 0 <= idx < len(CHU_DIFF_LABELS) else "?"
            return f"{s.get('song_name', '?')} [{diff}]"

        def _render_table(title: str, items: list, limit: int) -> None:
            if not items:
                return
            lines.append(f"## {title}\n")
            lines.append("| # | 曲名 | 定数 | 分数 | 评级 | Rating | FC |")
            lines.append("|---|------|------|------|------|--------|-----|")
            total = 0.0
            for i, s in enumerate(items[:limit], 1):
                r = float(s.get("rating") or 0)
                total += r
                fc = CHU_FC_LABELS.get(s.get("full_combo", ""), "-").upper()
                rank = fmt_rate(s["rank"]) if s.get("rank") else chu_rank_label(int(s.get("score") or 0))
                lv = ds_map.get((int(s.get("id", 0)), int(s.get("level_index", 3))))
                ds_str = f"{lv:.1f}" if lv is not None else "?"
                lines.append(
                    f"| {i} | {_fmt_song(s)} | {ds_str} "
                    f"| {s.get('score', 0)} | {rank} | {r:.2f} | {fc} |"
                )
            lines.append(f"\n**{title} 均值: {total / min(limit, len(items)):.2f}**\n")

        _render_table("Best 30", bests, 30)
        _render_table("New 20" if b50 else "New Best 20", new_bests, 20)
        _render_table("Selection 10", selections, 10)
        lines.extend(["", "——————————————", "由落雪咖啡屋提供数据"])
        yield markdown_result(event, "\n".join(lines))

    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        logger.exception("CHUNITHM B30 查询异常")
        yield plain_result(event, f"查询失败：{e}")


async def chu_minfo_handler(
    event: AstrMessageEvent,
    lxns: LxnsAPI,
    data_mgr: ChuDataManager,
    qq: int | None = None,
    lxns_token: str = "",
    cover_cache=None,
    ds_history=None,
    **_: Any,
):
    """CHUNITHM 单曲成绩查询。"""
    try:
        args = event.get_message_str().strip().split(maxsplit=1)
        if len(args) < 2:
            yield plain_result(event, "用法：chuminfo <歌曲名/ID>")
            return

        query = args[1].strip()
        if qq is None:
            qq = extract_at_qq(event)

        player, fc, use_oauth = await resolve_lxns_player(
            lxns, "chunithm", lxns_token=lxns_token, qq=qq
        )
        if not player or not fc:
            yield plain_result(event, "未找到玩家。请先执行 `绑定QQ <QQ号>` 绑定，或使用 `绑定落雪` 授权。")
            return

        song = data_mgr.resolve_song(query)
        if not song:
            yield plain_result(event, "未找到匹配的歌曲。")
            return

        all_scores = (
            await lxns.oauth_get_scores(lxns_token, "chunithm")
            if use_oauth
            else await lxns.chu_scores(fc)
        )
        matched = sorted(
            [s for s in (all_scores or []) if str(s.get("id", "")).isdigit() and int(s.get("id", -1)) == song.id],
            key=lambda s: int(s.get("level_index", 0)),
        )
        if not matched:
            yield plain_result(event, f"未找到「{song.title}」的成绩记录。")
            return

        if (pic := await song_picture(event, data_mgr, song, "chunithm", cover_cache, ds_history, matched)):
            yield pic
            return
        lines = [f"🎵 {song.title} (ID:{song.id})"]
        for score in matched:
            idx = int(score.get("level_index", 3))
            diff = CHU_DIFF_LABELS[idx] if 0 <= idx < len(CHU_DIFF_LABELS) else "?"
            fc_label = CHU_FC_LABELS.get(score.get("full_combo", ""), "-")
            chain_label = CHU_CHAIN_LABELS.get(score.get("full_chain", ""), "-")
            clear_label = CHU_CLEAR_LABELS.get(score.get("clear", ""), "-")
            rank = chu_rank_label(score.get("score", 0))
            lines.append(
                f"  [{diff}] {score.get('score', 0)} ({rank}) | "
                f"CLEAR:{clear_label} FC:{fc_label} Chain:{chain_label} | Ra:{score.get('rating', 0):.2f}"
            )
        yield plain_result(event, "\n".join(lines))

    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        logger.exception("CHUNITHM minfo 异常")
        yield plain_result(event, f"查询失败：{e}")


async def chu_search_handler(
    event: AstrMessageEvent,
    data_mgr: ChuDataManager,
    cover_cache=None,
    ds_history=None,
    **_: Any,
):
    """CHUNITHM 歌曲搜索。"""
    try:
        args = event.get_message_str().strip().split(maxsplit=1)
        if len(args) < 2:
            yield plain_result(event, "用法：chusearch <关键词>")
            return

        keyword = args[1].strip()
        results = data_mgr.find_by_keyword(keyword)
        if not results:
            yield plain_result(event, f"未找到包含「{keyword}」的歌曲。")
            return

        if len(results) == 1:
            if (pic := await song_picture(event, data_mgr, results[0], "chunithm", cover_cache, ds_history)):
                yield pic
                return
            yield plain_result(event, _format_chu_song_detail(results[0]))
            return

        lines = [f"找到 {len(results)} 首歌曲："]
        for s in results[:20]:
            lines.append(f"  {s.id}. {s.title} [{s.artist}]")
        if len(results) > 20:
            lines.append(f"  ...还有 {len(results) - 20} 首")
        yield plain_result(event, "\n".join(lines))

    except Exception as e:
        yield plain_result(event, f"查询失败：{e}")


async def chu_id_handler(
    event: AstrMessageEvent,
    data_mgr: ChuDataManager,
    cover_cache=None,
    ds_history=None,
    **_: Any,
):
    """CHUNITHM 按 ID 查询。"""
    try:
        args = event.get_message_str().strip().split()
        if len(args) < 2:
            yield plain_result(event, "用法：chuid <编号>")
            return

        song = data_mgr.find_by_id(args[1])
        if not song:
            yield plain_result(event, f"未找到 ID 为 {args[1]} 的歌曲。")
            return

        if (pic := await song_picture(event, data_mgr, song, "chunithm", cover_cache, ds_history)):
            yield pic
            return
        yield plain_result(event, _format_chu_song_detail(song))
    except Exception as e:
        yield plain_result(event, f"查询失败：{e}")


async def chu_alias_query_handler(
    event: AstrMessageEvent,
    data_mgr: ChuDataManager,
    **_: Any,
):
    """查询 CHUNITHM 歌曲别名：X有什么别名。"""
    try:
        text = event.get_message_str().strip()
        m = _CHU_ALIAS_QUERY_RE.match(text)
        if not m:
            return

        song = data_mgr.resolve_song(m.group(1).strip())
        if not song:
            yield plain_result(event, "未找到匹配的歌曲。")
            return

        aliases = data_mgr.get_aliases(song.id)
        if aliases:
            yield plain_result(
                event,
                f"🎵 {song.title} (ID:{song.id}) 的别名：\n" + "\n".join(f"  - {a}" for a in aliases),
            )
        else:
            yield plain_result(event, f"🎵 {song.title} 暂无别名。")
    except Exception as e:
        logger.exception("CHUNITHM 别名查询异常")
        yield plain_result(event, f"查询失败：{e}")


async def chu_search_alias_handler(
    event: AstrMessageEvent,
    data_mgr: ChuDataManager,
    **_: Any,
):
    """别名查歌：xxx是什么歌（CHUNITHM）。"""
    try:
        text = event.get_message_str().strip()
        m = _CHU_ALIAS_SEARCH_RE.match(text)
        if not m:
            return

        alias_name = m.group(1).strip()
        results = data_mgr.find_by_keyword(alias_name)
        if not results:
            yield plain_result(event, f"未找到「{alias_name}」对应的歌曲。")
            return

        lines = [f"🎵 找到 {len(results)} 首相关歌曲："]
        for song in results[:10]:
            levels = " / ".join(d.get("level", "?") for d in song.difficulties if not d.get("disabled"))
            lines.append(f"  {song.id}. {song.title} ({levels})")
        if len(results) > 10:
            lines.append(f"  ...还有 {len(results) - 10} 首")
        yield plain_result(event, "\n".join(lines))

    except Exception as e:
        logger.exception("CHUNITHM 别名查歌异常")
        yield plain_result(event, f"查询失败：{e}")
