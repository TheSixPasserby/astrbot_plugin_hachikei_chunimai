"""组合筛选、扩展查分及曲库工具。"""

from __future__ import annotations
import asyncio
import json
import random
import re
import sys
from collections import defaultdict
from dataclasses import asdict, replace
from functools import wraps
from pathlib import Path

from ..core.event import plain_result, markdown_result, image_result
from ..core.logging import get_logger
from ..data.ds_history import version_label
from ..render.ds_history import DSHistoryCardData, HistoryColumn, HistoryRow, render_ds_history_card
from ..data.filters import (
    parse_mai_filter,
    parse_chu_filter,
    match_mai_chart,
    match_chu_chart,
    match_mai_score,
    match_chu_score,
    filter_help_text,
    ALL_VERSIONS,
    VERSION_MAP,
    CHU_VERSIONS,
    chu_version,
    QueryFilter,
)
from ..data.mai_data import MusicDataManager, achievements_label
from ..data.unified import (
    UnifiedScore,
    compute_mai_b40_ra,
    chu_rating,
    bump_mai_ideal_achievement,
    bump_chu_ideal_score,
    chu_rank_label,
)
from ..data.player_compare import compare_players, format_player_compare
from ..data.plate_roadmap import plan_plate_roadmap, format_plate_roadmap
from ..data.b50_analysis import analyze_best_pool, format_best_analysis
from ..render.chu_op_card import ChuOPCardEntry, ChuOPCardData, render_chu_op_card
from ..render.compare_card import CompareCardData, render_compare_card
from ..render.plate_roadmap_card import PlateRoadmapCardData, render_plate_roadmap_card
from ..render.b50_analysis_card import BestAnalysisCardData, render_best_analysis_card
from ..render.canvas import ASSETS_DIR
from ..render.sprites import chu_trophy_index, load_game_sprite
from ..data.chu_op import analyze_chu_op, format_chu_op_summary
from ..data.player_stats import compute_player_stats, format_player_stats
from ..render.rating_table import (
    RatingMatrixCell, RatingMatrixRow, RatingMatrixData, render_rating_table_card,
)
from ..render.profile_card import ProfileCardData, render_profile_card
from ..render.rating_plan import RatingPlanCardData, RatingPlanCardStep, render_rating_plan_card
from ..data.rating_planner import format_rating_plan, plan_chu_rating, plan_mai_rating
from ..data.plates import resolve_mai_plate_id, resolve_chu_trophy_banner
from ..render.plate_preview import render_avatar_gallery, render_plate_card, render_plate_gallery
from ..core.utils import DIFF_INDEX_TO_LABEL
from .collections import find_collection
from .song_card import fitted_ds
from .plate_catalog import find_plates
from ..render.completion import CompletionItem, render_completion_table
from ..render.dan import DanCourseCardData, DanTrackCard, render_dan_card
from ..render.trend import TrendPoint, render_rating_trend
from ..render.b50 import render_b50
from ..render.b30 import render_b30
from ..render.image_utils import image_to_base64
from .chu_score import rank_chu_o30
from .score_common import (
    _split_text_flag,
    fetch_player_asset,
    fetch_mai_all_scores,
    fetch_chu_all_scores,
    lxns_rows,
    lxns_bundle,
    render_image_async,
    prefetch_covers,
)

logger = get_logger(__name__)
CHU = "chunithm"
MAI = "maimai"


class QueryError(ValueError):
    pass


def guarded(fn):
    @wraps(fn)
    async def run(event, *args, **kwargs):
        try:
            async for result in fn(event, *args, **kwargs):
                yield result
        except QueryError as exc:
            yield plain_result(event, str(exc))
        except Exception as exc:
            logger.warning(f"{fn.__name__} 失败 ({type(exc).__name__})")
            yield plain_result(event, "查询失败，请检查查分器、账号绑定及查询权限。")

    return run


def _arg(event, arg=None):
    if arg is not None:
        return arg
    parts = event.get_message_str().strip().split(maxsplit=1)
    return parts[1] if len(parts) == 2 else ""


def _game_arg(text, game=None):
    if game is None:
        if text.startswith("中二"):
            return CHU, text[2:].strip()
        if text.lower().startswith("chu") and not text.lower().startswith("chunithm"):
            return CHU, text[3:].strip()
    return game or MAI, text


def _query(text, game):
    q = (parse_chu_filter if game == CHU else parse_mai_filter)(text)
    if not q.summary or q.unmatched:
        raise QueryError("无法识别条件：" + ("".join(q.unmatched) or text) + "\n" + filter_help_text(game))
    return q


def _page(text):
    parts = text.rsplit(maxsplit=1)
    if len(parts) == 2 and parts[-1].isascii() and parts[-1].isdigit() and len(parts[-1]) <= 5:
        return parts[0], max(1, int(parts[-1]))
    return text, 1


def _paged(lines, page, title):
    if not lines:
        raise QueryError("没有符合条件的记录。")
    pages = (len(lines) + 19) // 20
    if page > pages:
        raise QueryError(f"页码超出范围，共 {pages} 页。")
    return f"{title} · {len(lines)} 条 · {page}/{pages} 页\n" + "\n".join(lines[(page - 1) * 20 : page * 20])


def _line(s):
    value = str(s.score) if s.score is not None else f"{s.achievements or 0:.4f}%"
    return f"{s.music_id} {s.title} [{s.level_label} {s.ds or 0:g}] {value} · {s.rating:g}"


def _library(rt, game):
    return (rt.chu_data, rt.chu_covers) if game == CHU else (rt.music_data, rt.mai_covers)


def _charts(mgr, game, q):
    if game == CHU:
        for m in mgr.songs.values():
            if m.disabled:
                continue
            for d in m.difficulties:
                i = d["difficulty"]
                if match_chu_chart(q, m, i):
                    yield m, i, d.get("level_value") or 0
    else:
        for m in mgr.music_list:
            for i, ds in enumerate(m.ds):
                if match_mai_chart(q, m, i):
                    yield m, i, ds


async def _player(rt, event, game, allow_partial=False):
    p = await (fetch_chu_all_scores if game == CHU else fetch_mai_all_scores)(rt, event)
    if p.partial and not allow_partial:
        name = "落雪" if p.prober == "lxns" else "水鱼"
        raise QueryError(f"仅取得最佳成绩，无法核对全量成绩，请绑定{name}并检查授权。")
    return p


def _mai_plan_candidates(mgr):
    return [
        UnifiedScore(int(m.id), m.title, i, ds=ds, type=m.type,
                     fit_diff=fitted_ds(m, i), is_new=m.basic_info.is_new)
        for m in mgr.music_list if int(m.id) < 100000
        for i, ds in enumerate(m.ds[:5])
    ]


def _chu_plan_candidates(mgr):
    return [
        UnifiedScore(m.id, m.title, d["difficulty"], ds=d.get("level_value"),
                     is_new=chu_version(d.get("version") or m.version) == CHU_VERSIONS[-1])
        for m in mgr.songs.values() if not m.disabled
        for d in m.difficulties if 0 <= d["difficulty"] < 5
    ]


def _rating_range(text, game):
    """用十分位整数表示闭区间，避免逐次累加的浮点误差。"""
    chu = game == CHU
    cap = 157 if chu else 155
    if not text:
        return 135, 150 if chu else 149
    level = re.fullmatch(r"([1-9]|1[0-5])(\+?)", text)
    if level:
        base = int(level[1]) * 10
        split = 5 if chu else 6
        if level[2]:
            if base + split <= cap:
                return base + split, min(base + 9, cap)
        else:
            return base, base if not chu and base == 150 else base + split - 1
    number = r"[0-9]{1,2}(?:\.[0-9])?"
    match = re.fullmatch(rf"({number})(?:(?:\s*[-~～]\s*|\s+)({number}))?", text)
    if match:
        lo = round(float(match[1]) * 10)
        if match[2]:
            hi = round(float(match[2]) * 10)
            if 10 <= lo <= hi <= cap:
                return lo, min(hi, lo + 15)
        elif 10 <= lo <= cap and "." in text:
            return max(10, lo - 5), min(cap, lo + 5)
    cmd = "中二ra表" if chu else "ra表"
    raise QueryError(f"用法：{cmd} [14、14+、13.8 或 13.6-14.5] [文字]（定数 1.0～{cap/10:.1f}）")


async def _rating_floors(rt, event, game):
    try:
        creds = await rt.resolve_credentials(event)
        if not creds.has_any:
            return {}
        player = await _player(rt, event, game, allow_partial=game == MAI)
        if game == CHU:
            best, _ = rank_chu_o30(player.scores, rt.chu_data.songs)
            return {"o30": best[29].rating} if len(best) >= 30 else {}

        pools = {"b35": {}, "b15": {}}
        for score in player.scores:
            if score.music_id >= 100000 or score.rating <= 0:
                continue
            key = score.music_id, score.level_index
            pool = pools["b15" if score.is_new or key in player.b15_keys else "b35"]
            pool[key] = max(pool.get(key, 0), score.rating)
        return {
            key: int(sorted(pools[key].values(), reverse=True)[size - 1])
            for key, size in (("b35", 35), ("b15", 15)) if len(pools[key]) >= size
        }
    except Exception:
        # 地板仅用于辅助标色，查分器不可用时仍可离线查询。
        return {}


def rating_table_data(game, bounds, floors):
    lo, hi = bounds
    chu = game == CHU
    if chu:
        thresholds = (975_000, 990_000, 1_000_000, 1_005_000, 1_007_500, 1_009_000)
        subheaders = ("975k", "990k", "1,000k", "1,005k", "1,007.5k", "1,009k")
    else:
        thresholds = (97.0, 98.0, 99.0, 99.5, 100.0, 100.5)
        subheaders = tuple(f"{ach:.1f}%" for ach in thresholds)

    rows = []
    for tick in range(lo, hi + 1):
        ds = tick / 10
        cells = []
        for target in thresholds:
            value = chu_rating(ds, target) if chu else MusicDataManager.compute_ra(ds, target)
            hits = [key for key, floor in floors.items() if value > floor]
            highlight = "both" if len(hits) == 2 else hits[0] if hits else ""
            cells.append(RatingMatrixCell(f"{value:.2f}" if chu else str(value), highlight))
        rows.append(RatingMatrixRow(f"{ds:.1f}", tuple(cells)))

    subtitle = " · ".join(f"{key.upper()} 地板 {value:.2f}" if chu else f"{key.upper()} 地板 {value}"
                          for key, value in floors.items())
    legend = [(key, f"可进 {key.upper()}") for key in floors]
    if len(floors) == 2:
        legend.append(("both", "两池均可进"))
    cmd = "中二ra表" if chu else "ra表"
    return RatingMatrixData(
        game, f"定数 Rating 速查表 · {lo/10:.1f} ~ {hi/10:.1f}",
        subtitle or f"输入 {cmd} <等级/区间> 查询任意定数段",
        ("S", "S+", "SS", "SS+", "SSS", "SSS+"), subheaders, tuple(rows), tuple(legend),
    )


def _rating_table_text(data):
    def line(ds, values):
        return f"{ds:>4}" + "".join(f"{value:>9}" for value in values)

    lines = [data.title, data.subtitle, line("DS", data.grade_headers), line("", data.grade_subheaders)]
    marks = {"": "", "b35": "*", "b15": "+", "both": "#", "o30": "*"}
    for row in data.rows:
        lines.append(line(row.ds_label, (c.value_text + marks[c.highlight] for c in row.cells)))
    if data.legend:
        lines.append(" · ".join(f"{marks[key]} {caption}" for key, caption in data.legend))
    return "\n".join(lines)


@guarded
async def rating_table_handler(event, rt, arg=None, *, game=MAI):
    text, text_only = _split_text_flag(_arg(event, arg))
    bounds = _rating_range(text, game)
    data = rating_table_data(game, bounds, await _rating_floors(rt, event, game))
    if not text_only:
        pic = await render_image_async(render_rating_table_card, data, label="定数速查表")
        if pic:
            yield image_result(event, pic)
            return
    yield plain_result(event, _rating_table_text(data))


async def _card_covers(cache, entries):
    ids = list(dict.fromkeys(e.music_id for e in entries))
    if cache and ids:
        try:
            return dict(zip(ids, await cache.get_many(ids)))
        except Exception:
            logger.debug("卡片曲绘不可用")
    return {}


@guarded
async def player_compare_handler(event, rt, arg=None, *, game=MAI):
    text, text_only = _split_text_flag(_arg(event, arg))
    tokens = text.split()
    if len(tokens) not in (1, 2):
        raise QueryError("用法：中二对比 <对方好友码/用户名> [文字]" if game == CHU
                         else "用法：对比 <对方用户名/好友码> [文字]")
    if game == CHU and any(not re.fullmatch(r"[0-9]+", t) or not t.strip("0") for t in tokens):
        raise QueryError("中二对比请提供有效的数字好友码，不支持用户名。")

    async def fetch(token):
        if game == CHU:
            return await fetch_chu_all_scores(rt, event, friend_code=int(token))
        return await fetch_mai_all_scores(rt, event, username=token)

    left = await fetch(tokens[0]) if len(tokens) == 2 else await _player(rt, event, game, allow_partial=True)
    right = await fetch(tokens[-1])
    res = await asyncio.to_thread(
        compare_players, left.scores, right.scores, game=game, left_name=left.name, right_name=right.name,
        left_rating=left.rating, right_rating=right.rating,
    )
    if not text_only:
        pic = await render_image_async(
            render_compare_card, CompareCardData(**asdict(res)),
            getattr(left.meta, "avatar", None), getattr(right.meta, "avatar", None), label="玩家对比卡",
        )
        if pic:
            yield image_result(event, pic)
            return
    yield plain_result(event, format_player_compare(res))


async def _roadmap_banner(cache, game, label, q, goal):
    if not cache:
        return None
    try:
        if game == CHU:
            _, tier = resolve_chu_trophy_banner(label, versions=q.versions, goal=goal)
            idx = chu_trophy_index("bronze" if tier == "copper" else tier)
            return await asyncio.to_thread(load_game_sprite, ASSETS_DIR, f"chu/trophy/{idx}.png")
        pid, _ = resolve_mai_plate_id(label, versions=q.versions, plate_goal=q.plate_goal)
        if pid:
            return await fetch_player_asset(cache, game, "plate", pid)
    except Exception:
        logger.debug("清牌路线横幅不可用")
    return None


@guarded
async def plate_roadmap_handler(event, rt, arg=None, *, game=MAI):
    text, text_only = _split_text_flag(_arg(event, arg))
    label, flags = re.subn("不看拟合|原定数", "", text)
    label = label.strip()
    chu = game == CHU
    usage = "用法：中二清牌路线 14+ aj [文字]" if chu else "用法：清牌路线 真将 / 14+ sss+ [原定数] [文字]"
    if not label:
        raise QueryError(usage)
    q = _query(label, game)
    goals = q.status + [rank for rank in (q.min_rank, q.exact_rank) if rank]
    goal = goals[0] if goals else "sss"
    supported = {"clear", "fc", "sss", "sss+"} | ({"ss", "ss+", "aj", "ajc"} if chu else {"ap", "fdx"})
    if not q.has_chart_condition or len(goals) > 1 or goal not in supported or q.target_ach is not None or q.dx_stars:
        raise QueryError(usage)
    mgr = rt.chu_data if chu else rt.music_data
    required = []
    for m, i, ds in _charts(mgr, game, q):
        if not 0 <= i < 5 or (not chu and int(m.id) >= 100000):
            continue
        if not chu and i == 4 and q.plate_goal and q.versions and not q.diffs and not {"舞", "霸"}.intersection(q.versions):
            continue
        required.append(UnifiedScore(int(m.id), m.title, i, ds=ds, type="" if chu else m.type,
                                     fit_diff=None if chu else fitted_ds(m, i)))
    if not required:
        raise QueryError("没有符合条件的谱面。")
    p = await _player(rt, event, game, allow_partial=True)
    res = await asyncio.to_thread(plan_plate_roadmap, required, p.scores, game=game,
                                  plate_name=label, goal=goal, use_fit_diff=not flags)
    if not text_only:
        fields = asdict(res)
        fields.pop("all_remaining")
        card = PlateRoadmapCardData(player_name=p.name, **fields)
        cache = getattr(rt, "chu_covers" if chu else "mai_covers", None)
        entries = res.quick_wins[:6] + res.steady_picks[:6] + res.boss_charts[:6]
        covers = await _card_covers(cache, entries)
        banner = await _roadmap_banner(cache, game, label, q, goal)
        pic = await render_image_async(render_plate_roadmap_card, card, covers=covers,
                                       plate_image=banner, label="清牌路线卡")
        if pic:
            yield image_result(event, pic)
            return
    yield plain_result(event, format_plate_roadmap(res))


@guarded
async def best_analysis_handler(event, rt, arg=None, *, game=MAI):
    text, text_only = _split_text_flag(_arg(event, arg))
    chu = game == CHU
    if text and not (chu and text.lower() == "b50"):
        raise QueryError("用法：o30分析 [b50] [文字]" if chu else "用法：b50分析 [文字]")
    p = await _player(rt, event, game, allow_partial=True)
    if chu and not text:
        rows, total = rank_chu_o30(p.scores, rt.chu_data.songs)
        pools, mode = {"O30": rows}, "o30"
    else:
        # 在截取名额之前去重，避免同一谱面重复占位、重复计入总分。
        best = {}
        for s in p.scores:
            if not 0 <= s.level_index < 5 or (not chu and s.music_id >= 100000):
                continue
            key = (s.music_id, s.level_index)
            if key not in best or _order(s) > _order(best[key]):
                best[key] = s
        (_, old), (_, new) = best_sections(p, best.values(), QueryFilter(include_new=True), game, 50)
        if chu:
            pools, mode = {"B30": old, "N20": new}, "chub50"
            total = round(sum(s.rating for s in old + new) / 50, 2)
        else:
            pools, mode = {"B35": old, "B15": new}, "b50"
            total = sum(int(s.rating) for s in old + new)
    res = await asyncio.to_thread(analyze_best_pool, pools, game=game, mode=mode,
                                  player_name=p.name, total_rating=total)
    if not text_only:
        pic = await render_image_async(render_best_analysis_card, BestAnalysisCardData(**asdict(res)),
                                       getattr(p.meta, "avatar", None), label="底分分析卡")
        if pic:
            yield image_result(event, pic)
            return
    yield plain_result(event, format_best_analysis(res))


@guarded
async def chu_op_handler(event, rt, arg=None):
    per_song_best = True
    top_n = None
    text, text_only = _split_text_flag(_arg(event, arg))
    for token in text.lower().split():
        if token in {"按谱面", "谱面", "chart", "all"}:
            per_song_best = False
        elif top_n is None and re.fullmatch(r"[0-9]{1,2}", token) and 1 <= int(token) <= 20:
            top_n = int(token)
        else:
            raise QueryError("用法：chuop [按谱面] [1-20] [文字]")
    p = await _player(rt, event, CHU, allow_partial=True)
    report = await asyncio.to_thread(
        analyze_chu_op, p.scores, _chu_plan_candidates(rt.chu_data),
        per_song_best=per_song_best, top_n=top_n or 10,
    )
    if not text_only:
        card = ChuOPCardData(
            player_name=p.name, mode_label="按曲最佳" if per_song_best else "按谱面",
            total_op=report.total_op, max_total_op=report.max_total_op, op_percent=report.op_percent,
            played_count=report.played_count, catalog_count=report.catalog_count,
            top_entries=tuple(ChuOPCardEntry(**asdict(e)) for e in report.top_entries),
            potential_entries=tuple(ChuOPCardEntry(**asdict(e)) for e in report.potential_entries),
        )
        covers = await _card_covers(getattr(rt, "chu_covers", None), report.top_entries + report.potential_entries)
        pic = await render_image_async(render_chu_op_card, card, covers, getattr(p.meta, "avatar", None),
                                       label="中二 OP 卡片")
        if pic:
            yield image_result(event, pic)
            return
    yield plain_result(event, format_chu_op_summary(report, player_name=p.name))


@guarded
async def player_profile_handler(event, rt, arg=None, *, game=MAI):
    text, text_only = _split_text_flag(_arg(event, arg))
    if text:
        raise QueryError(f"用法：{'中二' if game == CHU else ''}个人分析 [文字]")
    p = await _player(rt, event, game, allow_partial=True)
    summary = await asyncio.to_thread(
        compute_player_stats, p.scores, game=game, player_name=p.name, rating=p.rating,
    )
    if not text_only:
        pic = await render_image_async(
            render_profile_card, ProfileCardData(**asdict(summary)), getattr(p.meta, "avatar", None),
            label="玩家画像卡",
        )
        if pic:
            yield image_result(event, pic)
            return
    yield plain_result(event, format_player_stats(summary))


def rating_plan_card_data(plan, player_name):
    fields = asdict(plan)
    steps = [RatingPlanCardStep(step_no=i, **step)
             for i, step in enumerate(fields.pop("steps")[:10], 1)]
    return RatingPlanCardData(**fields, player_name=player_name, steps=steps)


@guarded
async def rating_plan_handler(event, rt, arg=None, *, game="maimai"):
    text, text_only = _split_text_flag(_arg(event, arg))
    if game == CHU:
        match = re.fullmatch(r"([0-9]{1,2}(?:\.[0-9]+)?)(?:\s+(o30|b50))?", text, re.I)
        if not match or float(match[1]) <= 0:
            raise QueryError("用法：中二推分规划 17.00 [o30|b50] [文字]")
        p = await _player(rt, event, CHU, allow_partial=True)
        plan = await asyncio.to_thread(
            plan_chu_rating, p.scores, float(match[1]), mode=(match[2] or "o30").lower(),
            candidates=_chu_plan_candidates(rt.chu_data),
        )
    else:
        match = re.fullmatch(r"([0-9]{1,5})(?:\s*(不看拟合|原定数))?", text)
        if not match or int(match[1]) <= 0:
            raise QueryError("用法：推分规划 16000 [不看拟合|原定数] [文字]")
        p = await _player(rt, event, MAI, allow_partial=True)
        b35, b15 = [], []
        for s in p.scores:
            if s.music_id < 100000:
                is_new = s.is_new or (s.music_id, s.level_index) in p.b15_keys
                (b15 if is_new else b35).append(s)
        plan = await asyncio.to_thread(
            plan_mai_rating, b35, b15, int(match[1]), candidates=_mai_plan_candidates(rt.music_data),
            use_fit_diff=match[2] is None,
        )
    if not text_only:
        card = rating_plan_card_data(plan, p.name)
        cache = getattr(rt, "chu_covers" if game == CHU else "mai_covers", None)
        cover_map = {}
        if cache and card.steps:
            ids = [step.music_id for step in card.steps]
            try:
                cover_map = dict(zip(ids, await cache.get_many(ids)))
            except Exception as exc:
                logger.warning(f"推分路线封面获取失败 ({type(exc).__name__})")
        pic = await render_image_async(render_rating_plan_card, card, cover_map, label="推分路线卡")
        if pic:
            yield image_result(event, pic)
            return
    yield plain_result(event, format_rating_plan(plan))


def chu_rise_suggestion(score: UnifiedScore, level: str | None = None):
    """按当前成绩计算下一档目标及单曲 Rating 增量。"""
    ds, current = score.ds, score.score
    if ds is None or ds <= 0 or current is None or not 0 < current < 1009000:
        return None
    chart_level = str(int(ds)) + ("+" if ds >= int(ds) + 0.5 else "")
    if level and level != chart_level:
        return None
    tiers = (975000, 990000, 1000000, 1005000, 1007500, 1009000)
    next_tier = next(t for t in tiers if t > current)
    target = min(max(current + 5000, next_tier), 1009000)
    old_ra, new_ra = chu_rating(ds, current), chu_rating(ds, target)
    gain = round(new_ra - old_ra, 2)
    if gain >= 0.01:
        return gain, score.title, score.level_label, old_ra, new_ra, target
    return None


@guarded
async def chu_rise_score_handler(event, rt, arg=None):
    """优先推荐当前单曲 Rating 较低、提升空间较大的谱面。"""
    match = re.fullmatch(r"(?:((?:1[0-5]|[1-9])\+?)(?:\s+([1-9]\d{0,3}))?)?", _arg(event, arg).strip())
    if not match:
        raise QueryError("用法：churise [等级] [条数]，例如 churise 14+ 10")
    level, count = match.groups()
    player = await _player(rt, event, CHU, allow_partial=True)
    rows = [row for s in player.scores if (row := chu_rise_suggestion(s, level))]
    if not rows:
        yield plain_result(event, "暂无符合条件的中二推分建议。")
        return
    rows.sort(key=lambda row: (row[3], -row[0]))
    scope = "（仅最佳成绩）" if player.partial else ""
    lines = [f"中二推分 {level or '全部等级'} · 单曲 Rating{scope}"]
    for i, (gain, title, label, old, new, target) in enumerate(rows[:int(count or 15)], 1):
        lines.append(f"{i}. {title} [{label}] → {target}  {old:.2f} → {new:.2f} (+{gain:.2f})")
    yield plain_result(event, "\n".join(lines))


def _selected(rt, p, game, q):
    mgr, _ = _library(rt, game)
    keys = {(int(m.id), i) for m, i, _ in _charts(mgr, game, q)} if q.has_chart_condition else None
    match = match_chu_score if game == CHU else match_mai_score
    for s in p.scores:
        if (keys is None or (s.music_id, s.level_index) in keys) and match(q, s):
            yield s


def _order(s):
    return s.rating, s.score or s.achievements or 0


def best_sections(p, scores, q, game, size):
    chu = game == CHU
    pool = []
    for record in scores:
        s = replace(record)
        if chu:
            if q.ideal:
                s.score = bump_chu_ideal_score(s.score or 0)
                s.rating = chu_rating(s.ds or 0, s.score)
        else:
            if q.ideal:
                s.achievements = bump_mai_ideal_achievement(s.achievements or 0)
                s.rate = achievements_label(s.achievements)
            if q.fit_ds and s.fit_diff:
                s.ds = s.fit_diff
            if size == 40:
                s.rating = compute_mai_b40_ra(s.ds or 0, s.achievements or 0)
            elif q.ideal or q.fit_ds:
                s.rating = MusicDataManager.compute_ra(
                    s.ds or 0, s.achievements or 0, is_ap=s.fc in ("ap", "app")
                )
        pool.append(s)
    if q.random_pick:
        random.shuffle(pool)
    else:
        pool.sort(key=_order, reverse=True)
    if not q.full_pool and (
        q.include_new or size == 40 or size == 50 and (q.ideal or q.fit_ds) and not q.random_pick
    ):
        old, new = [], []
        for s in pool:
            (new if s.is_new or (s.music_id, s.level_index) in p.b15_keys else old).append(s)
        a, b = (30, 20) if chu else (size - 15, 15)
        return [(f"旧版本 Best {a}", old[:a]), (f"新版本 Best {b}" if chu else f"当前版本 Best {b}", new[:b])]
    return [(f"{q.summary} Best {size}", pool[:size])]


async def _cards(event, rt, p, game, sections, rating=None):
    rows = [s for _, items in sections for s in items]
    if not rows:
        raise QueryError("没有符合条件的成绩。")
    if rating is None:
        rating = sum(s.rating for s in rows) / (len(rows) if game == CHU else 1)
    name = p.name + ("（仅 B50）" if p.partial else "")
    try:
        covers = await prefetch_covers(_library(rt, game)[1], rows)
        pic = await render_image_async(
            render_b30 if game == CHU else render_b50, name, rating, sections, covers, meta=p.meta
        )
        if pic:
            return image_result(event, pic)
    except Exception:
        logger.warning("成绩图片不可用，回退文字")
    return markdown_result(
        event,
        f"# {name} · Rating {rating:g}\n"
        + "\n".join("## " + title + "\n" + "\n".join(map(_line, items)) for title, items in sections),
    )


@guarded
async def mai_b40_handler(event, rt):
    p = await fetch_mai_all_scores(rt, event, _arg(event))
    yield await _cards(event, rt, p, MAI, best_sections(p, p.scores, QueryFilter(), MAI, 40))


@guarded
async def recent_50_handler(event, rt):
    game, arg = _game_arg(_arg(event))
    if arg and not arg.isdigit():
        raise QueryError("用法：r50 [中二] [数字好友码]")
    p = await lxns_bundle(rt, event, game, "recents", int(arg) if arg else None)
    yield await _cards(event, rt, p, game, [("最近游玩记录 Recent 50", p.scores[:50])], p.rating)


@guarded
async def song_50_handler(event, rt):
    game, arg = _game_arg(_arg(event))
    colors = "绿黄红紫黑彩" if game == CHU else "绿黄红紫白"
    i = colors.index(arg[0]) if arg and arg[0] in colors else None
    name = arg if i is None else arg[1:].strip()
    if not name:
        raise QueryError("用法：歌50 [难度颜色]曲名/别名/ID")
    song = rt.chu_data.resolve_song(name) if game == CHU else rt.music_data.resolve_music(name)[0]
    if not song:
        raise QueryError("未唯一匹配，请改用曲目 ID。")
    p = await _player(rt, event, game)
    best = max(
        (s for s in p.scores if s.music_id == int(song.id) and (i is None or i == s.level_index)),
        key=_order,
        default=None,
    )
    if not best:
        raise QueryError("尚未游玩该谱面。")
    yield await _cards(event, rt, p, game, [("歌50 · " + song.title, [best] * 50)])


@guarded
async def custom_best_handler(event, rt, arg=None, *, game=None, size=50, overall=False):
    game, text = _game_arg(_arg(event, arg), game)
    q = _query(text, game)
    p = await _player(rt, event, game, size == 40)
    selected = _selected(rt, p, game, q)
    if overall:
        rows, rating = rank_chu_o30((replace(s) for s in selected), rt.chu_data.songs)
        yield await _cards(event, rt, p, game, [(f"O30 · {q.summary} Best 30", rows)], rating)
        return
    sections = best_sections(p, selected, q, game, size)
    yield await _cards(event, rt, p, game, sections)


@guarded
async def score_list_handler(event, rt, arg=None, *, game=None):
    game, text = _game_arg(_arg(event, arg), game)
    text, page = _page(text)
    if not text:
        yield plain_result(event, filter_help_text(game))
        return
    q = _query(text, game)
    p = await _player(rt, event, game)
    rows = sorted(_selected(rt, p, game, q), key=_order, reverse=True)
    yield plain_result(event, _paged(list(map(_line, rows)), page, p.name + " · " + q.summary))


def history_card_data(history):
    return DSHistoryCardData(
        **{
            **vars(history),
            "columns": [HistoryColumn(**vars(c)) for c in history.columns],
            "rows": [HistoryRow(**vars(r)) for r in history.rows],
        }
    )


@guarded
async def ds_history_handler(event, rt, arg=None, *, game=None):
    game, key = _game_arg(_arg(event, arg).strip(), game)
    if not key:
        raise QueryError("用法：定数历史 <歌名/别名/ID> 或 中二定数历史 <关键词>")
    mgr, cache = _library(rt, game)
    matches = rt.ds_history.search(game, key, mgr)
    if not matches:
        if arg is not None:  # 自然语言后缀仅接受曲库命中
            return
        raise QueryError("没有找到这首歌。")
    if len(matches) > 1:
        yield plain_result(
            event,
            f"匹配 {len(matches)} 首，请用 ID 查询：\n"
            + "\n".join(f"{sid}  {title}" for sid, title, _ in matches[:20]),
        )
        return
    sid, _, live = matches[0]
    history = rt.ds_history.get_history(game, sid, live)
    cover = None
    if cache:
        try:
            cover = await cache.get(int(sid))
        except Exception:
            logger.warning("历史卡曲绘加载失败")
    pic = await render_image_async(render_ds_history_card, history_card_data(history), cover)
    if pic:
        yield image_result(event, pic)
        return
    lines = [
        f"# {history.title} ({sid}) 定数历史",
        " / ".join(
            c.short_name + (" CN" if c.is_cn_current else " JP" if c.is_jp_ahead else "")
            for c in history.columns
        ),
    ]
    for row in history.rows:
        lines.append(row.diff_label + "  " + " / ".join("-" if v is None else f"{v:.1f}" for v in row.values))
    yield markdown_result(event, "\n".join(lines))


async def refresh_ds_history_handler(event, rt):
    if not rt.is_admin(event):
        yield plain_result(event, "仅管理员可更新定数历史。")
        return
    status = await rt.ds_history.refresh_from_remote(http_proxy=rt.http_proxy)
    yield plain_result(
        event,
        "\n".join(
            name + ("更新成功" if status[g] else "更新失败，保留原数据")
            for g, name in [(MAI, "舞萌"), (CHU, "中二")]
        ),
    )


async def table_result(event, mgr, cache, game, text, mode="ds_table", player=None, rt=None, *, page=1):
    chu = game == CHU
    ds_mode = mode == "ds_table"
    jp = ds_mode and re.search("日服|jp", text, re.I)
    if jp:
        level = re.sub("日服|jp", "", text, flags=re.I).strip()
        match_level = re.fullmatch(r"(\d{1,2}(?:[+]|[.]\d)?)(?:\s+(\d{1,4}))?", level)
        if not rt or not match_level:
            raise QueryError("用法：日服 14+ [页码]")
        level, number = match_level.groups()
        page = int(number or page)
        version = version_label(rt.ds_history.load(game)["jp_latest"])
        text = f"日服最新 ({version}) {level}"
        q = QueryFilter()
    else:
        q = _query(text, game)
    if ds_mode and q.has_score_condition and rt:
        player = await _player(rt, event, game)
    scores = {(s.music_id, s.level_index): s for s in player.scores} if player else {}
    match = match_chu_score if chu else match_mai_score
    items = []
    if ds_mode and (q.has_score_condition) and player is None:
        raise QueryError("成绩条件请使用完成表，如 13将完成表。")
    if jp:
        for chart in rt.ds_history.list_jp_ds_charts(game, level):
            sid = int(chart["song_id"])
            kind = "" if chu else ("dx" if 10000 <= sid < 100000 else "sd")
            items.append(CompletionItem(sid, chart["title"], chart["diff_index"], chart["ds"], kind))
    for m, i, ds in () if jp else _charts(mgr, game, q):
        if q.plate_goal and q.versions and not q.diffs and i == 4 and not set(q.versions) & {"舞", "霸"}:
            continue
        t = CompletionItem(int(m.id), m.title, i, ds, "" if chu else m.type.lower())
        s = scores.get((t.music_id, i))
        if ds_mode and q.has_score_condition and (not s or not match(q, s)):
            continue
        if s:
            t.played = True
            t.completed = match(q, s)
            t.rate = chu_rank_label(s.score or 0) if chu else s.rate
            t.fc = s.full_combo if chu else s.fc
            t.fs, t.clear, t.achievements, t.score = s.fs, s.clear, s.achievements, s.score
        items.append(t)
    if not items:
        raise QueryError("没有符合条件的谱面。")
    total = len(items)
    done = sum(t.completed for t in items)
    played = [t for t in items if t.played]
    pills = (
        [("谱面", str(total))]
        if ds_mode
        else [
            (
                "SSS+",
                str(
                    sum((t.score or 0) >= 1009000 if chu else (t.achievements or 0) >= 100.5 for t in played)
                ),
            ),
            (
                "SSS",
                str(sum((t.score or 0) >= 1007500 if chu else (t.achievements or 0) >= 100 for t in played)),
            ),
            ("FC", str(sum(bool(t.fc) for t in played))),
            ("AJ" if chu else "AP", str(sum(t.fc.startswith(("alljustice", "ap")) for t in played))),
        ]
    )
    if mode == "unfinished":
        items = [t for t in items if not t.completed]
    if not items:
        return plain_result(event, f"已全部完成！{done}/{total}")
    if ds_mode and q.random_pick:
        items = [random.choice(items)]
        pills = [("随机", "1")]
    if ds_mode and not jp and len(items) > 240:
        raise QueryError(f"匹配 {len(items)} 张谱面，超过 240 张，请增加等级或难度条件。")
    pages = (len(items) + 239) // 240
    if not 1 <= page <= pages:
        raise QueryError(f"页码范围 1–{pages}")
    groups = defaultdict(list)
    items.sort(key=lambda t: -t.ds)
    page_items = items[(page - 1) * 240:page * 240]
    for t in page_items:
        groups[f"{t.ds:.1f}"].append(t)
    title = (
        ("中二 " if chu else "")
        + text
        + (" 定数表" if ds_mode else "未完成表" if mode == "unfinished" else "进度表" if chu else "完成表")
    )
    subtitle = ((player.name + " · ") if player else "") + q.summary
    if jp:
        subtitle = f"共 {total} 张"
        if pages > 1:
            subtitle += f" · 第{page}页 / 共{pages}页 · 等级后加空格和页码翻页"
    elif pages > 1:
        title += f"   第{page}页 / 共{pages}页"
    if cache:
        try:
            pid = banner = None
            if not ds_mode:
                if chu:
                    banner = resolve_chu_trophy_banner(text, versions=q.versions)
                else:
                    pid, _ = resolve_mai_plate_id(text, versions=q.versions, plate_goal=q.plate_goal)
            covers, plate = await asyncio.gather(
                prefetch_covers(cache, page_items, completion=True),
                fetch_player_asset(cache, game, "plate", pid),
            )
            pic = await render_image_async(
                render_completion_table,
                title,
                subtitle,
                list(groups.items()),
                covers,
                game=game,
                mode=mode,
                total_count=total,
                completed_count=done,
                extra_pills=pills,
                plate_image=plate,
                trophy_banner=banner,
            )
            if pic:
                return image_result(event, pic)
        except Exception:
            logger.warning("曲绘表回退 Markdown")
    lines = [f"# {title}", subtitle]
    if not jp:
        lines.append(f"共 {total} 张" if ds_mode else f"已完成 {done}/{total}")
    for label, row in groups.items():
        lines.append("## " + label)
        for t in row:
            mark = "" if ds_mode else "✓" if t.completed else t.rate or "未游玩"
            lines.append(
                f"{t.music_id} {t.title} {'绿黄红紫黑彩'[t.level_index] if chu else '绿黄红紫白'[t.level_index]} {mark}"
            )
    return markdown_result(event, "\n".join(lines))


@guarded
async def completion_table_handler(event, rt, arg=None, *, game=None, unfinished=False):
    game, text = _game_arg(_arg(event, arg), game)
    if not text:
        hint = "中二称号完成表按版本或等级统计全曲达成进度，如 中二完成表 VERSE全SSS、14+AJ未完成表。\n" if game == CHU else ""
        yield plain_result(event, hint + filter_help_text(game))
        return
    page = 1
    if match := re.search(r"第([0-9]{1,5})页$", text):
        page = int(match[1])
        text = text[:match.start()].strip()
    _query(text, game)
    p = await _player(rt, event, game)
    yield await table_result(
        event, *_library(rt, game), game, text, "unfinished" if unfinished else "completion", p, page=page
    )


@guarded
async def chu_ds_table_handler(event, rt, arg=None):
    yield await table_result(event, rt.chu_data, rt.chu_covers, CHU, _arg(event, arg), rt=rt)


@guarded
async def random_score_handler(event, rt):
    m = re.fullmatch(r"(牛逼|丢人)?\s*(\d{1,2})?", _arg(event))
    if not m or not 1 <= int(m[2] or 5) <= 15:
        raise QueryError("用法：sjcj [牛逼|丢人] [1~15]")
    p = await _player(rt, event, MAI)
    rows = list(_selected(rt, p, MAI, parse_mai_filter(m[1] or "")))
    yield plain_result(
        event, _paged(list(map(_line, random.sample(rows, min(len(rows), int(m[2] or 5))))), 1, "随机成绩")
    )


def _day(row):
    return str(
        row.get("date") or row.get("upload_time") or row.get("play_time") or row.get("timestamp") or ""
    )[:10]


def _reconstruct(scores, game):
    days = defaultdict(list)
    for s in scores:
        if s.upload_time:
            days[s.upload_time[:10]].append(s)
    pools = [{}, {}]
    result = {}
    for day, rows in sorted(days.items()):
        for s in rows:
            pool = pools[int(s.is_new)]
            key = (s.music_id, s.level_index)
            pool[key] = max(s.rating, pool.get(key, 0))
        a, b = (30, 20) if game == CHU else (35, 15)
        best = sorted(pools[0].values(), reverse=True)[:a] + sorted(pools[1].values(), reverse=True)[:b]
        result[day] = sum(best) / (len(best) if game == CHU else 1)
    return result


@guarded
async def rating_trend_handler(event, rt):
    game = {"中二": CHU, "舞萌": MAI, "": MAI, "chu": CHU}.get(_arg(event))
    if not game:
        raise QueryError("用法：trend [舞萌|中二]")
    daily = {}
    try:
        player, rows = await lxns_rows(rt, event, game, "score_history")
        for r in rows:
            day = _day(r)
            if day and r.get("rating") is not None and not (r.get("id") and "level_index" in r):
                daily[day] = max(daily.get(day, 0), float(r["rating"]))
    except Exception:
        logger.warning("落雪历史不可用，尝试按上传日推算")
    subtitle = "底分趋势 · 每日最高"
    if not daily:
        p = await lxns_bundle(rt, event, game)
        player = {"name": p.name, "rating": p.rating}
        if p.partial:
            raise QueryError("未取得完整历史，请绑定落雪并检查授权。")
        daily = _reconstruct(p.scores, game)
        subtitle = "底分趋势 · 按现有成绩上传日估算"
    if not daily:
        raise QueryError("暂无历史或带上传时间的成绩。")
    pts = [TrendPoint(day, v) for day, v in sorted(daily.items())]
    pic = await render_image_async(
        render_rating_trend,
        player.get("name", "玩家"),
        game,
        pts,
        current_rating=player.get("rating") or 0,
        subtitle=subtitle,
    )
    yield (
        image_result(event, pic)
        if pic
        else plain_result(event, subtitle + "\n" + "\n".join(f"{t.label} {t.rating:g}" for t in pts[-20:]))
    )


@guarded
async def mai_jacket_handler(event, rt, *, game=None):
    from .mai_search import _format_music_info
    from .chu_score import _format_chu_song_detail

    cmd = event.get_message_str().strip().lstrip("/").partition(" ")[0].lower()
    if not game:
        game = CHU if cmd in ("chujacket", "中二封面") else MAI
    arg = _arg(event)
    if not arg:
        raise QueryError("用法：封面 <ID/歌名/别名>（中二可用 中二封面 <歌名/ID>）")
    if game == CHU:
        song = rt.chu_data.resolve_song(arg)
        if not song:
            raise QueryError("未找到匹配的 CHUNITHM 歌曲，请改用曲目 ID。")
        charters = " / ".join(str(d.get("note_designer") or "-") for d in song.difficulties)
        yield plain_result(event, _format_chu_song_detail(song) + f"\n谱师：{charters}")
        try:
            cover = await rt.chu_covers.get(int(song.id))
            yield image_result(event, await asyncio.to_thread(image_to_base64, cover))
        except Exception:
            yield plain_result(event, "封面暂不可用。")
        return
    m = rt.music_data.resolve_music(arg)[0]
    if not m:
        raise QueryError("未唯一匹配，请改用曲目 ID。")
    yield plain_result(
        event, _format_music_info(m) + "\n谱师：" + " / ".join(c.charter or "-" for c in m.charts)
    )
    try:
        cover = await rt.mai_covers.get(int(m.id))
        yield image_result(event, await asyncio.to_thread(image_to_base64, cover))
    except Exception:
        yield plain_result(event, "封面暂不可用。")


# 在独立解释器中运行，超时可终止，避免正则回溯长时间持有主进程 GIL。
_REGEX_SCRIPT = """import json,re,sys
pattern,titles=json.load(sys.stdin)
rx=re.compile(pattern,re.I)
print(json.dumps([i for i,t in enumerate(titles) if rx.search(t)]))
"""


async def _regex(pattern, songs):
    if len(pattern) > 100:
        raise QueryError("正则表达式最多 100 字。")
    try:
        re.compile(pattern, re.I)
    except (re.error, OverflowError) as exc:
        raise QueryError(f"正则错误：{exc}") from exc
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-S",
        "-c",
        _REGEX_SCRIPT,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
    )
    try:
        data = json.dumps([pattern, [m.title for m in songs]]).encode()
        output, _ = await asyncio.wait_for(proc.communicate(data), 1.5)
    except asyncio.TimeoutError as exc:
        raise QueryError("正则匹配超时，请简化表达式。") from exc
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    return [songs[i] for i in json.loads(output)]


@guarded
async def search_handler(event, rt, arg=None, *, kind="filter", pick=False, game=None):
    game, text = _game_arg(_arg(event, arg), game)
    if not text:
        raise QueryError("请提供正则、版本名或筛选条件。")
    if kind == "version" and text.lower() in {v.lower() for v in ALL_VERSIONS}:
        page = 1
    else:
        text, page = _page(text)
    mgr, _ = _library(rt, game)
    songs = list(mgr.songs.values() if game == CHU else mgr.music_list)
    if kind == "regex":
        songs = await _regex(text, songs)
    elif kind == "version":
        labels = [v for v in (CHU_VERSIONS if game == CHU else ALL_VERSIONS) if v.lower() == text.lower()]
        if not labels and game == MAI:
            labels = VERSION_MAP.get(text.removesuffix("代"), [])
        if not labels:
            raise QueryError("未知版本，请使用版本全名或代号。")
        songs = [
            m for m in songs if (chu_version(m.version) if game == CHU else m.basic_info.version) in labels
        ]
    else:
        q = _query(text, game)
        keys = None
        if q.has_score_condition:
            p = await _player(rt, event, game)
            keys = {(s.music_id, s.level_index) for s in _selected(rt, p, game, q)}
        songs = list(
            {m.id: m for m, i, _ in _charts(mgr, game, q) if keys is None or (int(m.id), i) in keys}.values()
        )
        if (pick or q.random_pick) and songs:
            songs = [random.choice(songs)]
    yield plain_result(event, _paged([f"{m.id} · {m.title}" for m in songs], page, text))


# PRiSM PLUS 课题与生命值规则，来源 https://moegirl.uk/index.php?title=Maimai系列
COURSES = json.loads((Path(__file__).parents[1] / "data" / "courses.json").read_text("utf-8"))
DIFFICULTIES = ["BASIC", "ADVANCED", "EXPERT", "MASTER", "Re:MASTER"]


def _rule(name):
    hp, g, good, miss, heal = COURSES[name][0]
    return f"{name} · HP {hp} · 回复 +{heal} · Great {g} / Good {good} / Miss {miss}"


def _bounds(name):
    _, span, tracks = COURSES[name]
    levels = span.split(" ~ ") if span else [x.split()[-1] for _, x in tracks]
    starts = [int(x.rstrip("+")) + (0.6 if x.endswith("+") else 0) for x in levels]
    high = max(starts)
    return min(starts), round(high + (0.3 if high % 1 else 0.5), 1)


def _find_course_music(music_list, title: str, is_dx: bool):
    want = "DX" if is_dx else "SD"
    exact = [m for m in music_list if m.title == title]
    for m in exact:
        if m.type.upper() == want:
            return m
    return exact[0] if exact else None


@guarded
async def dan_course_handler(event, rt):
    name = _arg(event)
    if not name:
        yield plain_result(
            event, "PRiSM PLUS · 段位表\n" + "\n".join(_rule(k) for k, v in COURSES.items() if v[2])
        )
        return
    if name not in COURSES:
        raise QueryError("未知段位，请发送「段位表」查看列表。")
    low, high = _bounds(name)
    hp, g, good, miss, heal = COURSES[name][0]
    lines = ["PRiSM PLUS · " + _rule(name), f"参考定数 {low:.1f} ~ {high:.1f}"]
    try:
        p = await _player(rt, event, MAI)
    except Exception:
        p = None
    found = []
    track_cards: list[DanTrackCard] = []
    for t_no, (title, desc) in enumerate(COURSES[name][2], 1):
        kind, diff, lv_label = desc.split()
        d_idx = DIFFICULTIES.index(diff)
        is_dx = kind == "[DX]"
        s = (
            next(
                (
                    s
                    for s in p.scores
                    if s.title == title
                    and s.level_index == d_idx
                    and (s.type.lower() == "dx") == is_dx
                ),
                None,
            )
            if p
            else None
        )
        if s:
            found.append(s)
        lines.append(f"{title} {desc}" + (f" · {s.achievements:.4f}%" if s else " · 无记录" if p else ""))
        music = _find_course_music(rt.music_data.music_list, title, is_dx)
        mid = int(music.id) if music else None
        ds_val = float(music.ds[d_idx]) if music and 0 <= d_idx < len(music.ds) else None
        track_cards.append(
            DanTrackCard(
                track_no=t_no,
                song_id=mid,
                title=title,
                chart_type="DX" if is_dx else "SD",
                diff_index=d_idx,
                level_label=lv_label,
                ds=ds_val,
                achievements=s.achievements if s else None,
                rate=s.rate if s else "",
                fc=s.fc if s else "",
            )
        )
    estimate = ""
    if p:
        estimate = (
            "记录不足"
            if len(found) < 4
            else "四曲均 AP，可完走"
            if all(s.fc in ("ap", "app") for s in found)
            else "有望完走"
            if min(s.achievements for s in found) >= 100.5
            else "建议先练习最低分曲目"
        )
        lines.append("完走参考：" + estimate + "（无逐判定记录，无法精算扣血）")
    covers_cache = getattr(rt, "mai_covers", None)
    if covers_cache is not None and track_cards:
        song_ids = [t.song_id for t in track_cards if t.song_id is not None]
        cover_imgs = await covers_cache.get_many(song_ids) if song_ids else []
        cover_map = dict(zip(song_ids, cover_imgs))
        card = DanCourseCardData(
            course_name=name,
            hp=hp,
            great=g,
            good=good,
            miss=miss,
            heal=heal,
            ds_range=f"{low:.1f} ~ {high:.1f}",
            tracks=track_cards,
            is_random=False,
            player_name=p.name if p else "",
            estimate=estimate,
        )
        pic = await render_image_async(render_dan_card, card, cover_map, label="段位认证卡片")
        if pic:
            yield image_result(event, pic)
            return
    yield plain_result(event, "\n".join(lines))


@guarded
async def random_dan_handler(event, rt, arg=None):
    name = (
        (_arg(event, arg) or "expert上级")
        .lower()
        .replace("红", "expert")
        .replace("紫", "master")
        .replace(" ", "")
    )
    if name in ("超上", "超上级"):
        name = "expert超上级"
    if name not in COURSES:
        raise QueryError("未知模式，如 expert上级、紫上级、初段。")
    low, high = _bounds(name)
    hp, g, good, miss, heal = COURSES[name][0]
    tracks = COURSES[name][2]
    diffs = (
        {DIFFICULTIES.index(x.split()[1]) for _, x in tracks}
        if tracks
        else {2}
        if name.startswith("expert")
        else {3, 4}
    )
    pool = {}
    for m in rt.music_data.music_list:
        for i, ds in enumerate(m.ds):
            if i in diffs and low <= ds <= high:
                lv_lbl = m.level[i] if i < len(m.level) else f"{ds:.1f}"
                pool.setdefault(m.title, []).append((m, i, ds, lv_lbl))
    if len(pool) < 4:
        raise QueryError("曲库中符合条件的不同曲目不足 4 首。")
    chosen = [random.choice(group) for group in random.sample(list(pool.values()), 4)]
    covers_cache = getattr(rt, "mai_covers", None)
    if covers_cache is not None:
        track_cards = [
            DanTrackCard(
                track_no=t_no,
                song_id=int(m.id),
                title=m.title,
                chart_type=m.type.upper() if getattr(m, "type", "") else "DX",
                diff_index=i,
                level_label=str(lv_lbl),
                ds=float(ds),
            )
            for t_no, (m, i, ds, lv_lbl) in enumerate(chosen, 1)
        ]
        song_ids = [t.song_id for t in track_cards if t.song_id is not None]
        cover_imgs = await covers_cache.get_many(song_ids) if song_ids else []
        cover_map = dict(zip(song_ids, cover_imgs))
        card = DanCourseCardData(
            course_name=name,
            hp=hp,
            great=g,
            good=good,
            miss=miss,
            heal=heal,
            ds_range=f"{low:.1f} ~ {high:.1f}",
            tracks=track_cards,
            is_random=True,
        )
        pic = await render_image_async(render_dan_card, card, cover_map, label="随机段位卡片")
        if pic:
            yield image_result(event, pic)
            return
    yield plain_result(
        event,
        _rule(name)
        + "\n"
        + "\n".join(f"{m.id} {m.title} · {DIFFICULTIES[i]} {ds}" for m, i, ds, _ in chosen),
    )


_HEALTH_ENDPOINTS = (
    ("水鱼查分器 (Diving-Fish)", "https://www.diving-fish.com/api/maimaidxprober/music_data"),
    ("落雪 API (Lxns)", "https://maimai.lxns.net/api/v0/maimai/collection-genre/list"),
    ("落雪素材 CDN", "https://assets2.lxns.net/maimai/plate/6117.png"),
    ("柚子别名库 (Yuzuchan)", "https://www.yuzuchan.moe/api/maimaidx/maimaidxalias"),
)


async def probe_endpoint(client, url: str, timeout: float = 4.0) -> tuple[bool, str]:
    """轻量探测上游服务连通性与延迟（复用已有 BaseHTTPClient 会话）。"""
    import time
    from aiohttp import ClientTimeout

    t0 = time.perf_counter()
    try:
        session = await client._get_session()
        async with session.head(
            url, proxy=getattr(client, "http_proxy", None), timeout=ClientTimeout(total=timeout)
        ) as res:
            ms = int((time.perf_counter() - t0) * 1000)
            if 200 <= res.status < 400 or res.status == 405:
                return True, f"正常 ({ms}ms)"
            return False, f"HTTP {res.status} ({ms}ms)"
    except asyncio.TimeoutError:
        return False, "超时"
    except Exception as exc:
        return False, f"异常 ({type(exc).__name__})"


@guarded
async def server_status_handler(event, rt):
    """检测水鱼 / 落雪 / 柚子等上游服务连通性与本地曲库状态。"""
    client = getattr(rt, "api", None) or getattr(rt, "lxns", None)
    lines = ["🩺 音游查分器与本地数据状态"]
    if client is not None and hasattr(client, "_get_session"):
        results = await asyncio.gather(
            *(probe_endpoint(client, url) for _, url in _HEALTH_ENDPOINTS)
        )
        for (label, _), (ok, detail) in zip(_HEALTH_ENDPOINTS, results):
            icon = "✅" if ok else "⚠️"
            lines.append(f"  {icon} {label}: {detail}")
    mai_n = len(getattr(rt.music_data, "music_list", []) or []) if getattr(rt, "music_data", None) else 0
    chu_n = len(getattr(rt.chu_data, "songs", {}) or {}) if getattr(rt, "chu_data", None) else 0
    ds_h = getattr(rt, "ds_history", None)
    mai_h = len(ds_h._load(MAI).get("songs", {})) if ds_h is not None else 0
    chu_h = len(ds_h._load(CHU).get("songs", {})) if ds_h is not None else 0
    qr_ok = getattr(rt, "qr_sync", None) is not None
    lines.extend([
        "",
        "📦 本地曲库与模块",
        f"  舞萌曲库: {mai_n} 首 | 定数历史快照: {mai_h} 首 (至日服 MAGiCAL)",
        f"  中二曲库: {chu_n} 首 | 定数历史快照: {chu_h} 首 (至日服 Mate Plus)",
        f"  扫码同步 (maimai-py): {'✅ 已就绪' if qr_ok else '⚪ 未启用'}",
    ])
    yield plain_result(event, "\n".join(lines))


@guarded
async def plate_info_handler(event, rt, arg=None, *, game=None):
    """按名称或 ID 查询牌子，列表每页展示十二张。"""
    command = event.get_message_str().strip().lstrip("/").partition(" ")[0]
    browse = "牌子列表" in command
    if browse and not game:
        game = CHU if command == "中二牌子列表" else MAI
    game, keyword = _game_arg(_arg(event, arg).strip(), game)
    page = 1
    if browse and (m := re.search(r"(?:^|\s)([0-9]{1,9})$", keyword)):
        page = int(m[1])
        keyword = keyword[:m.start()].strip()
    if not browse and not keyword:
        yield plain_result(event, "用法：查牌子 <名称或ID>，或 牌子列表 [关键词] [页码]")
        return
    items = await find_plates(rt, game, keyword)
    if not items:
        yield plain_result(event, "没有匹配的牌子或目录暂不可用。")
        return
    pages = (len(items)+11)//12
    if not 1 <= page <= pages:
        yield plain_result(event, f"页码范围 1–{pages}")
        return
    rows = items[(page-1)*12:page*12]
    cache = getattr(rt, "chu_covers" if game == CHU else "mai_covers", None)
    title = f"{'中二' if game == CHU else '舞萌'}牌子列表   {page}/{pages}"
    images = await asyncio.gather(*(fetch_player_asset(cache, game, "plate", r["id"]) for r in rows))
    if any(img is not None for img in images):
        entries = [(int(r["id"]), r["name"], r.get("description") or "", img)
                   for r, img in zip(rows, images)]
        if len(items) == 1:
            pid, name, desc, img = entries[0]
            pic = await render_image_async(render_plate_card, name, pid, img, desc,
                                           rows[0].get("genre") or "", game=game)
        else:
            pic = await render_image_async(render_plate_gallery, title, entries, game=game)
        if pic:
            yield image_result(event, pic)
            return
    lines = [title] + [f"#{r['id']} {r['name']}  {r.get('description') or ''}" for r in rows]
    target = rows[0]["id"] if len(items) == 1 else "<ID>"
    lines.append(f"设置牌子 {'chu' if game == CHU else 'mai'} {target}")
    yield plain_result(event, "\n".join(lines))


@guarded
async def collection_handler(event, rt, *, game=MAI, trophies=False):
    text = _arg(event)
    if not trophies and text.split() and text.split()[0].lower() in ("chu", "中二", "mai", "舞萌"):
        prefix, *rest = text.split(maxsplit=1)
        game = CHU if prefix.lower() in ("chu", "中二") else MAI
        text = rest[0] if rest else ""
    keyword, page = _page(text)
    if text.isdecimal() and len(text) <= 5:
        keyword, page = "", max(1, int(text))
    rows = await find_collection(rt, game, keyword, trophies=trophies)
    title = ("中二" if game == CHU else "舞萌") + ("称号" if trophies else "头像")
    cache = getattr(rt, "chu_covers" if game == CHU else "mai_covers", None)
    if not trophies and rows and callable(getattr(cache, "get_image_url", None)):
        pages = (len(rows) + 11) // 12
        if not 1 <= page <= pages:
            raise QueryError(f"页码超出范围，共 {pages} 页。")
        rows = rows[(page-1)*12:page*12]
        kind = "character" if game == CHU else "icon"
        images = await asyncio.gather(*(fetch_player_asset(cache, game, kind, r["id"]) for r in rows))
        entries = [(r["id"], r["name"], img) for r, img in zip(rows, images)]
        title = f"{title}列表   {page}/{pages}"
        pic = await render_image_async(render_avatar_gallery, title, entries, game=game)
        if pic:
            yield image_result(event, pic)
        else:
            yield plain_result(event, "\n".join([title] + [f"#{i} {name}" for i, name, _ in entries]))
        return
    tiers = {
        "normal": "普通", "bronze": "铜", "silver": "银", "gold": "金", "rainbow": "彩虹",
        "platina": "白金", "ultima": "ULTIMA", "image": "图片",
    }
    lines = []
    for item in rows:
        color = str(item.get("color") or "normal").lower()
        badge = f"【{tiers.get(color, color)}】" if trophies else ""
        line = f"#{item['id']} {badge}{item['name']}"
        if trophies:
            line += " · " + (item.get("description") or "暂无解锁说明")
        lines.append(line)
    yield plain_result(event, _paged(lines, page, title))


@guarded
async def fit_ds_handler(event, rt):
    args = _arg(event).split()
    usage = "用法：拟合定数查歌 <下限> [上限] [页码]"
    try:
        if not 1 <= len(args) <= 3:
            raise ValueError
        low = float(args[0])
        high = float(args[1]) if len(args) > 1 else low
        page = int(args[2]) if len(args) == 3 else 1
        if not 0 <= low <= high < float("inf") or page < 1:
            raise ValueError
    except ValueError:
        raise QueryError(usage)
    rows = []
    for song in rt.music_data.music_list:
        for i, ds in enumerate(song.ds):
            fit = fitted_ds(song, i)
            if fit is not None and low <= fit <= high:
                label = DIFF_INDEX_TO_LABEL.get(i, str(i))
                rows.append((fit, f"{fit:.2f} ({ds:.1f}) {fit-ds:+.2f}  #{song.id} [{label}] {song.title}"))
    yield plain_result(event, _paged([line for _, line in sorted(rows)], page, "拟合定数 (原定数) 差值"))
