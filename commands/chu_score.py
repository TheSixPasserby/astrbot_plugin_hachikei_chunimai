"""CHUNITHM 命令：B30、O30、单曲查询、搜歌、ID 查询、别名查询。"""

from __future__ import annotations

import asyncio
import re
from typing import TYPE_CHECKING, Any, Iterable

from ..clients.lxns import full_song_list
from ..clients.cover import CoverCache
from ..core.errors import MaimaiError, describe_error
from ..core.event import extract_at_qq, image_result, markdown_result, plain_result
from ..core.logging import get_logger
from ..core.utils import fmt_rate, parse_range
from ..data.chu_data import (
    CHU_CHAIN_LABELS,
    CHU_CLEAR_LABELS,
    CHU_DIFF_LABELS,
    CHU_FC_LABELS,
    ChuDataManager,
    ChuSong,
    chu_rank_label,
)
from ..data.unified import UnifiedScore, chu_rating, from_chunithm
from ..render.b30 import B30PlayerMeta, render_b30
from ..render.scoreline_card import ScorelineCardData, ScorelineItem, render_scoreline_card
from .score_common import _split_text_flag, optional_jacket
from .score_common import enrich_score, fetch_avatar, fetch_player_asset, prefetch_covers, render_image_async, resolve_lxns_player

from .song_card import song_picture

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent
    from ..clients.lxns import LxnsAPI

logger = get_logger(__name__)

_CHU_ALIAS_QUERY_RE = re.compile(r"^(.+?)\s*有什么别[名称]$")
_CHU_ALIAS_SEARCH_RE = re.compile(r"^(.+?)(是什么歌|是啥歌)$")
_CHU_SCORELINE_RE = re.compile(
    r"^(?:分数线|chuline|中二分数线)\s+([a-zA-Z0-9.+wW]+)\s+(.+?)"
    r"(?:\s+(绿|黄|红|紫|黑|basic|advanced|expert|master|ultima|ult))?$",
    re.I,
)
_CHU_SCORELINE_RANKS = {
    "sss+": 1009000, "sss": 1007500, "ss+": 1005000, "ss": 1000000,
    "s+": 990000, "s": 975000, "aaa": 950000, "aa": 925000, "a": 900000,
}
_CHU_DIFF_PARSE = {
    "绿": 0, "basic": 0, "bas": 0,
    "黄": 1, "advanced": 1, "adv": 1,
    "红": 2, "expert": 2, "exp": 2,
    "紫": 3, "master": 3, "mas": 3,
    "黑": 4, "ultima": 4, "ult": 4,
}


def compute_chu_score_line(total_notes: int, target: int) -> dict[str, float | int]:
    """按 CHUNITHM 真实计分规则（满分 1,010,000）计算各判定扣分与容错。"""
    if total_notes <= 0:
        raise ValueError("该谱面物量数据异常（总物量为 0），无法计算分数线。")
    if target > 1_010_000 or target < 0:
        raise ValueError("目标分数需在 0 ~ 1010000 之间。")
    gap = 1_010_000 - target
    j_loss = 10_000.0 / total_notes
    a_loss = 510_000.0 / total_notes
    m_loss = 1_010_000.0 / total_notes
    return {
        "total_notes": total_notes,
        "gap": gap,
        "justice_loss": j_loss,
        "attack_loss": a_loss,
        "miss_loss": m_loss,
        "max_justice": int(gap / j_loss + 1e-9),
        "max_attack": int(gap / a_loss + 1e-9),
        "max_miss": int(gap / m_loss + 1e-9),
    }


def _format_chu_song_detail(song) -> str:
    levels = " / ".join(f"{d.get('level', '?')}" for d in song.difficulties)
    return (
        f"🎵 {song.title} (ID:{song.id})\n"
        f"  曲师: {song.artist}\n"
        f"  分类: {song.genre} | BPM: {song.bpm}\n"
        f"  难度: {levels}"
    )


def select_chu_o30(
    raw_scores: list[dict], ds_map: dict[tuple[int, int], float], data_mgr: ChuDataManager,
) -> tuple[list[UnifiedScore], float]:
    """全版本按谱面去重，未满 30 张的空位按零分计。"""
    scores = (
        from_chunithm(item, ds=ds_map.get((int(item.get("id", 0)), int(item.get("level_index", 3)))))
        for item in raw_scores if not item.get("disabled")
    )
    return rank_chu_o30(scores, getattr(data_mgr, "songs", {}))


def rank_chu_o30(
    scores: Iterable[UnifiedScore], songs: dict[int, ChuSong],
) -> tuple[list[UnifiedScore], float]:
    """直接查询与随心配 O30 共用同一套排名规则。"""
    best = {}

    def order(score):
        return score.rating, score.score or 0

    for score in scores:
        key = score.music_id, score.level_index
        song = songs.get(score.music_id)
        if score.level_index >= 5 or getattr(song, "disabled", False):
            continue
        if any(d.get("disabled") and d.get("difficulty") == score.level_index
               for d in getattr(song, "difficulties", ())):
            continue
        if not score.title and song:
            score.title = getattr(song, "title", "")
        if score.rating <= 0 and score.ds and score.score:
            score.rating = chu_rating(score.ds, score.score)
        if score.rating > 0 and (key not in best or order(score) > order(best[key])):
            best[key] = score
    top30 = sorted(best.values(), key=order, reverse=True)[:30]
    return top30, round(sum(s.rating for s in top30) / 30.0, 2) if top30 else 0.0


async def chu_b30_handler(
    event: AstrMessageEvent,
    lxns: LxnsAPI,
    data_mgr: ChuDataManager,
    qq: int | None = None,
    lxns_token: str = "",
    cover_cache: CoverCache | None = None,
    user_prefs: dict[str, str] | None = None,
    b50: bool = False,
    o30: bool = False,
    **_: Any,
):
    """CHUNITHM B30 / B50 / O30 查询（优先复用 ChuDataManager 缓存定数表）。"""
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

        rows = []
        if o30:
            try:
                rows = (await lxns.oauth_get_scores(lxns_token, "chunithm") if use_oauth
                        else await lxns.chu_scores(friend_code))
            except Exception as exc:
                logger.warning("O30 全量成绩不可用，回退至最佳成绩：%s", type(exc).__name__)

        bests, selections, new_bests = [], [], []
        if not rows:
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

        if b50 and not o30:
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

        if o30:
            best_scores, rating = select_chu_o30(rows or bests + new_bests + selections, ds_map, data_mgr)
            sections = [("O30 · 全曲 Best 30", best_scores)]
        else:
            best_scores = [_to_unified(b) for b in bests]
            selection_scores = [_to_unified(s_) for s_ in selections]
            new_best_scores = [_to_unified(n) for n in new_bests]

            sections = [("Best 30", best_scores), ("New 20" if b50 else "New Best 20", new_best_scores)]
            if not b50:
                sections.append(("Selection 10", selection_scores))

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
                prefetch_covers(cache, [s for _, scores in sections for s in scores]),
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

        b64 = await render_image_async(
            render_b30,
            name,
            float(rating or 0),
            sections,
            covers,
            meta=meta,
            label="O30 图片" if o30 else "B30 图片",
        )
        if b64:
            yield image_result(event, b64)
            return

        if o30:
            lines = [f"# 🎵 {name} 的 CHUNITHM O30 (不分新旧)", f"O30 Rating (÷30): {rating:.2f}", "",
                     "| # | 曲名 | 难度 | 定数 | 分数 | Rating |", "|---|---|---|---|---|---|"]
            for i, score in enumerate(best_scores, 1):
                lines.append(f"| {i} | {score.title} | {score.level_label} | {score.ds or '-'} "
                             f"| {score.score} | {score.rating:.2f} |")
            yield markdown_result(event, "\n".join(lines))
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
        logger.exception("CHUNITHM B30 / B50 / O30 查询异常")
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
        m = _CHU_ALIAS_QUERY_RE.match(text.removeprefix("中二").strip())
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
        m = _CHU_ALIAS_SEARCH_RE.match(text.removeprefix("中二").strip())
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


async def chu_score_line_handler(
    event: AstrMessageEvent,
    data_mgr: ChuDataManager,
    cover_cache: CoverCache | None = None,
    **_: Any,
):
    """CHUNITHM 分数线计算（支持分数与 SSS+/SSS 等评级简写）。"""
    try:
        text, text_only = _split_text_flag(event.get_message_str().strip().lstrip("/"))
        m = _CHU_SCORELINE_RE.match(text)
        if not m:
            yield plain_result(
                event,
                "用法：chuline <目标分数或评级> <歌曲名/ID> [难度]\n"
                "例如：中二分数线 1007500 ENDYMION 紫  或  chuline sss+ 2184 黑",
            )
            return

        raw_target = m.group(1).strip().lower()
        if raw_target in _CHU_SCORELINE_RANKS:
            target = _CHU_SCORELINE_RANKS[raw_target]
        elif raw_target.endswith("w"):
            try:
                target = int(round(float(raw_target[:-1]) * 10000))
            except ValueError:
                yield plain_result(event, "目标分数格式错误。")
                return
        else:
            try:
                target = int(float(raw_target))
            except ValueError:
                yield plain_result(event, "目标分数格式错误，请输入如 1007500 或 SSS+。")
                return

        query = m.group(2).strip()
        diff_token = (m.group(3) or "").strip().lower()
        diff_idx = _CHU_DIFF_PARSE.get(diff_token, 3)

        song = data_mgr.resolve_song(query)
        if not song:
            yield plain_result(event, "未找到匹配的 CHUNITHM 歌曲。")
            return

        diff = next((d for d in song.difficulties if d.get("difficulty") == diff_idx), None)
        if not diff:
            yield plain_result(event, f"该歌曲没有 {CHU_DIFF_LABELS[diff_idx]} 难度。")
            return

        notes = diff.get("notes") or {}
        total_notes = int(notes.get("total") or 0) if isinstance(notes, dict) else 0
        if total_notes <= 0 and isinstance(notes, dict):
            total_notes = sum(int(notes.get(k) or 0) for k in ("tap", "hold", "slide", "air", "flick"))
        try:
            calc = compute_chu_score_line(total_notes, target)
        except ValueError as err:
            yield plain_result(event, str(err))
            return

        lv = diff.get("level", "?")
        ds = diff.get("level_value")
        ds_text = f" / {float(ds):.1f}" if ds is not None else ""
        if not text_only:
            rows = tuple(
                ScorelineItem(key.upper(), f"≤ {calc['max_' + key]}", f"-{calc[key + '_loss']:.1f}", accent)
                for key, accent in (("justice", "great"), ("attack", "good"), ("miss", "miss"))
            )
            stats = tuple((k.upper(), int(notes[k] or 0)) for k in ("tap", "hold", "slide", "air", "flick")
                          if k in notes)
            card = ScorelineCardData(
                game="chunithm", music_id=song.id, title=song.title, chart_type="",
                level_index=diff_idx, level_label=str(lv), ds=float(ds or 0),
                target_label=f"{target:,}", budget_label=f"{calc['gap']:,} 分",
                note_stats=(("TOTAL", total_notes),) + stats, rows=rows,
                tips=("1 ATTACK = 51 JUSTICE，1 MISS = 101 JUSTICE。", "每行独立计算，混合判定共用容错空间。"),
            )
            cover = await optional_jacket(cover_cache, song.id)
            pic = await render_image_async(render_scoreline_card, card, cover, label="中二分数线卡")
            if pic:
                yield image_result(event, pic)
                return
        yield plain_result(
            event,
            f"🎵 {song.title} [{CHU_DIFF_LABELS[diff_idx]}]（{lv}{ds_text}）\n"
            f"目标: {target:,}（容错空间 {calc['gap']:,} 分）\n"
            f"总 Note 数: {calc['total_notes']}\n"
            f"允许 JUSTICE: ≤ {calc['max_justice']} 个（1 个 -{calc['justice_loss']:.1f}）\n"
            f"允许 ATTACK: ≤ {calc['max_attack']} 个（1 个 -{calc['attack_loss']:.1f}，约 51×J）\n"
            f"允许 MISS: ≤ {calc['max_miss']} 个（1 个 -{calc['miss_loss']:.1f}，约 101×J）",
        )
    except Exception as e:
        logger.exception("CHUNITHM 分数线计算异常")
        yield plain_result(event, f"计算失败：{e}")


async def chu_search_base_handler(
    event: AstrMessageEvent,
    data_mgr: ChuDataManager,
    **_: Any,
):
    """CHUNITHM 按定数或定数范围查歌。"""
    args = event.get_message_str().strip().split(maxsplit=1)
    if len(args) < 2:
        yield plain_result(event, "用法：chubase <定数或范围，如 14.5 或 14.0-14.5>")
        return
    bounds = parse_range(args[1])
    if bounds is None:
        yield plain_result(event, "格式错误，请输入如 14.5 或 14.0-14.5")
        return
    low, high = bounds
    results: list[tuple[float, str]] = []
    for song in data_mgr.songs.values():
        for d in song.difficulties:
            val = d.get("level_value")
            if val is None:
                continue
            ds = float(val)
            if low <= ds <= high:
                idx = int(d.get("difficulty", 3))
                label = CHU_DIFF_LABELS[idx] if 0 <= idx < len(CHU_DIFF_LABELS) else str(idx)
                results.append((ds, f"{song.id}. [{label} {ds:.1f}] {song.title}"))
    results.sort(key=lambda x: (x[0], x[1]))
    if not results:
        yield plain_result(event, f"未找到 CHUNITHM 定数在 {low}-{high} 范围内的谱面。")
        return
    lines = [f"CHUNITHM 定数 {low}~{high} 的谱面 ({len(results)} 个)："]
    lines.extend(f"  {row}" for _, row in results[:30])
    if len(results) > 30:
        lines.append(f"  ...还有 {len(results) - 30} 个")
    yield plain_result(event, "\n".join(lines))


async def chu_search_bpm_handler(
    event: AstrMessageEvent,
    data_mgr: ChuDataManager,
    **_: Any,
):
    """CHUNITHM 按 BPM 或范围查歌。"""
    args = event.get_message_str().strip().split(maxsplit=1)
    if len(args) < 2:
        yield plain_result(event, "用法：chubpm <BPM或范围，如 200 或 180-210>")
        return
    bounds = parse_range(args[1])
    if bounds is None:
        yield plain_result(event, "格式错误，请输入如 200 或 180-210")
        return
    low, high = bounds
    results = [s for s in data_mgr.songs.values() if s.bpm and low <= float(s.bpm) <= high]
    results.sort(key=lambda s: (s.bpm, s.id))
    if not results:
        yield plain_result(event, f"未找到 BPM 在 {low}-{high} 范围内的 CHUNITHM 歌曲。")
        return
    lines = [f"CHUNITHM BPM {low}~{high} 的歌曲 ({len(results)} 首)："]
    lines.extend(f"  {s.id}. {s.title} [BPM:{s.bpm}]" for s in results[:30])
    if len(results) > 30:
        lines.append(f"  ...还有 {len(results) - 30} 首")
    yield plain_result(event, "\n".join(lines))


async def chu_search_artist_handler(
    event: AstrMessageEvent,
    data_mgr: ChuDataManager,
    **_: Any,
):
    """CHUNITHM 按曲师查歌。"""
    args = event.get_message_str().strip().split(maxsplit=1)
    if len(args) < 2:
        yield plain_result(event, "用法：chuartist <曲师名>")
        return
    kw = args[1].strip().lower()
    results = [s for s in data_mgr.songs.values() if kw in (s.artist or "").lower()]
    if not results:
        yield plain_result(event, f"未找到曲师包含「{kw}」的 CHUNITHM 歌曲。")
        return
    lines = [f"CHUNITHM 曲师包含「{kw}」的歌曲 ({len(results)} 首)："]
    lines.extend(f"  {s.id}. {s.title} — {s.artist}" for s in results[:30])
    if len(results) > 30:
        lines.append(f"  ...还有 {len(results) - 30} 首")
    yield plain_result(event, "\n".join(lines))


async def chu_search_charter_handler(
    event: AstrMessageEvent,
    data_mgr: ChuDataManager,
    **_: Any,
):
    """CHUNITHM 按谱师查歌。"""
    args = event.get_message_str().strip().split(maxsplit=1)
    if len(args) < 2:
        yield plain_result(event, "用法：chucharter <谱师名>")
        return
    kw = args[1].strip().lower()
    results: list[str] = []
    for song in data_mgr.songs.values():
        for d in song.difficulties:
            designer = str(d.get("note_designer") or "")
            if designer and kw in designer.lower():
                idx = int(d.get("difficulty", 3))
                label = CHU_DIFF_LABELS[idx] if 0 <= idx < len(CHU_DIFF_LABELS) else str(idx)
                results.append(f"{song.id}. [{label}] {song.title} ({designer})")
    if not results:
        yield plain_result(event, f"未找到谱师包含「{kw}」的 CHUNITHM 谱面。")
        return
    lines = [f"CHUNITHM 谱师包含「{kw}」的谱面 ({len(results)} 个)："]
    lines.extend(f"  {row}" for row in results[:30])
    if len(results) > 30:
        lines.append(f"  ...还有 {len(results) - 30} 个")
    yield plain_result(event, "\n".join(lines))
