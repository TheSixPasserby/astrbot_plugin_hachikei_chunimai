"""CHUNITHM 命令：B30、单曲查询、搜歌、ID 查询、别名查询。"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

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
from ..data.unified import from_chunithm
from ..render.b30 import render_b30
from .score_common import prefetch_covers, render_image_async, resolve_lxns_player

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
    **_: Any,
):
    """CHUNITHM B30 查询（优先复用 ChuDataManager 缓存定数表）。"""
    try:
        args = event.get_message_str().strip().split(maxsplit=1)
        query = args[1].strip() if len(args) > 1 else None
        fc_arg = int(query) if query and query.isdigit() else None

        ds_map = data_mgr.get_ds_map()
        if not ds_map:
            try:
                song_data = await lxns.chu_song_list()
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
        bests = bests_data.get("bests", [])
        selections = bests_data.get("selections", [])
        new_bests = bests_data.get("new_bests", [])

        name = player.get("name", "未知")
        rating = player.get("rating", 0)

        def _to_unified(item: dict):
            return from_chunithm(
                item, ds=ds_map.get((int(item.get("id", 0)), int(item.get("level_index", 3))))
            )

        best_scores = [_to_unified(b) for b in bests]
        selection_scores = [_to_unified(s_) for s_ in selections]
        new_best_scores = [_to_unified(n) for n in new_bests]

        owns_cache = cover_cache is None
        cache = cover_cache or CoverCache(
            data_mgr.cover_dir, game="chunithm", lxns=lxns, http_proxy=lxns.http_proxy
        )
        try:
            covers = await prefetch_covers(cache, best_scores + selection_scores + new_best_scores)
        finally:
            if owns_cache:
                await cache.close()

        b64 = await render_image_async(
            render_b30,
            name,
            float(rating or 0),
            [("Best 30", best_scores), ("Selection 10", selection_scores), ("New Best 20", new_best_scores)],
            covers,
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
                r = s.get("rating", 0)
                total += r
                fc = CHU_FC_LABELS.get(s.get("full_combo", ""), "-").upper()
                rank = fmt_rate(s.get("rank"))
                lv = ds_map.get((int(s.get("id", 0)), int(s.get("level_index", 3))))
                ds_str = f"{lv:.1f}" if lv is not None else "?"
                lines.append(
                    f"| {i} | {_fmt_song(s)} | {ds_str} "
                    f"| {s.get('score', 0)} | {rank} | {r:.2f} | {fc} |"
                )
            lines.append(f"\n**{title} 均值: {total / min(limit, len(items)):.2f}**\n")

        _render_table("Best 30", bests, 30)
        _render_table("Selection 10", selections, 10)
        _render_table("New Best 20", new_bests, 20)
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
            [s for s in (all_scores or []) if s.get("id") == song.id],
            key=lambda s: int(s.get("level_index", 0)),
        )
        if not matched:
            yield plain_result(event, f"未找到「{song.title}」的成绩记录。")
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
