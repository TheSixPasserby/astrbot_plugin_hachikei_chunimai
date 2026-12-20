"""maimai 查分命令：B50（水鱼/落雪）、minfo（水鱼/落雪）、ginfo、分数线、分数计算、排名。"""

from __future__ import annotations

import asyncio
import re
from typing import TYPE_CHECKING, Any

from ..clients.lxns import full_song_list
from ..clients.cover import CoverCache
from ..core.errors import MaimaiError, MusicNotPlayError, describe_error
from ..core.event import extract_at_qq, image_result, markdown_result, plain_result
from ..core.logging import get_logger
from ..core.utils import (
    DIFF_INDEX_TO_LABEL,
    MAIMAI_DIFF_LABELS,
    df_id_to_lxns,
    lxns_id_to_df,
    fmt_fc,
    fmt_rate,
    parse_diff_index,
)
from ..data.mai_data import MusicDataManager, maimai_constants
from ..data.unified import from_divingfish_chart, from_lxns_maimai
from ..render.b50 import B50PlayerMeta, render_b50
from ..render.ginfo import GinfoCardData, render_ginfo_card
from ..render.image_utils import image_to_base64, pie_chart
from ..render.scoreline_card import ScorelineCardData, ScorelineItem, render_scoreline_card
from .score_common import _split_text_flag, optional_jacket
from .score_common import fetch_avatar, fetch_player_asset, prefetch_covers, render_image_async, resolve_lxns_player

from .song_card import song_picture

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent
    from ..clients.divingfish import MaimaiAPI
    from ..clients.lxns import LxnsAPI

logger = get_logger(__name__)

_SCORELINE_RE = re.compile(
    r"^(?:分数线|mailine)\s+([a-zA-Z0-9.+]+)%?\s+(.+?)"
    r"(?:\s+(绿|黄|红|紫|白|basic|advanced|expert|master|remaster|re:master))?$",
    re.I,
)
_MAI_SCORELINE_RANKS = {
    "sss+": 100.5, "sss": 100.0, "ss+": 99.5, "ss": 99.0,
    "s+": 98.0, "s": 97.0, "aaa": 94.0, "aa": 90.0, "a": 80.0,
}
_SCORE_CALC_RE = re.compile(r"^([\d.]+)的([\d.]+)是多少分$")
_DIST_LABELS = ["D", "C", "B", "BB", "BBB", "A", "AA", "AAA", "S", "S+", "SS", "SS+", "SSS", "SSS+"]


def compute_mai_score_line(notes: Any, target: float) -> dict[str, float | int]:
    """按 maimai DX 真实加权计分规则（总分上限 101.0%）计算各判定扣分与容错。"""
    tap = int(getattr(notes, "tap", 0) or 0)
    hold = int(getattr(notes, "hold", 0) or 0)
    slide = int(getattr(notes, "slide", 0) or 0)
    touch = int(getattr(notes, "touch", 0) or 0)
    brk = int(getattr(notes, "brk", 0) or 0)
    total_notes = tap + hold + slide + touch + brk
    base_weight = tap + 2 * hold + 3 * slide + touch + 5 * brk
    max_ach = 101.0 if brk > 0 else 100.0
    if total_notes <= 0 or base_weight <= 0:
        raise ValueError("该谱面物量数据异常（总物量为 0），无法计算分数线。")
    gap = max_ach - target
    if gap < -1e-9:
        raise ValueError(f"目标超过理论最高达成率 ({max_ach:.1f}%)，无法计算。")
    gap = max(0.0, gap)
    tap_great = 20.0 / base_weight
    tap_good = 50.0 / base_weight
    tap_miss = 100.0 / base_weight
    res: dict[str, float | int] = {
        "total_notes": total_notes,
        "base_weight": base_weight,
        "brk": brk,
        "max_ach": max_ach,
        "gap": gap,
        "tap_great_loss": tap_great,
        "hold_great_loss": tap_great * 2,
        "slide_great_loss": tap_great * 3,
        "tap_good_loss": tap_good,
        "tap_miss_loss": tap_miss,
        "max_tap_great": int(gap / tap_great + 1e-9),
        "max_tap_good": int(gap / tap_good + 1e-9),
        "max_tap_miss": int(gap / tap_miss + 1e-9),
    }
    if brk > 0:
        b50 = 0.25 / brk
        b100 = 0.50 / brk
        b2000 = (100.0 / base_weight) + (0.60 / brk)
        res.update({
            "break_50_loss": b50,
            "break_100_loss": b100,
            "break_2000_loss": b2000,
            "max_break_50": int(gap / b50 + 1e-9),
        })
    return res


def _format_multi_match(results: list, limit: int = 10) -> str:
    names = "\n".join(f"  {m.id}. {m.title}" for m in results[:limit])
    return f"找到多首歌曲，请指定 ID：\n{names}"


def _fill_max_dx_scores(scores: list, music_data: MusicDataManager | None) -> None:
    """根据曲库谱面物量（tap+hold+slide+touch+break）×3 回填每条成绩的 DX 理论满分。"""
    if music_data is None or not music_data.music_list:
        return
    for s in scores:
        if s.max_dx_score > 0:
            continue
        music = music_data.music_list.by_id(s.music_id)
        if music and 0 <= s.level_index < len(music.charts):
            notes = music.charts[s.level_index].notes
            total = sum(int(x or 0) for x in notes)
            if total > 0:
                s.max_dx_score = total * 3


async def mai_b50_handler(
    event: AstrMessageEvent,
    api: MaimaiAPI,
    data_mgr: MusicDataManager,
    qq: int | None = None,
    token: str | None = None,
    cover_cache: CoverCache | None = None,
    user_prefs: dict[str, str] | None = None,
    **_: Any,
):
    """水鱼 Best 50 图片与 Markdown 回退查询。"""
    prefs = user_prefs or {}
    try:
        args = event.get_message_str().strip().split(maxsplit=1)
        username = args[1].strip() if len(args) > 1 else None
        if qq is None and not username:
            qq = extract_at_qq(event)

        if username:
            user_info = await api.query_user_b50(username=username)
        else:
            user_info = await api.query_user_b50(qqid=qq, token=token)
        if not user_info.charts:
            yield plain_result(event, "未找到游玩记录。")
            return

        name = user_info.nickname or user_info.username or "未知"
        sd_charts = user_info.charts.sd or []
        dx_charts = user_info.charts.dx or []

        sd_scores = [from_divingfish_chart(c) for c in sd_charts]
        dx_scores = [from_divingfish_chart(c) for c in dx_charts]
        _fill_max_dx_scores(sd_scores + dx_scores, data_mgr)

        owns_cache = cover_cache is None
        cache = cover_cache or CoverCache(data_mgr.cover_dir, http_proxy=api.http_proxy)
        try:
            avatar_url = f"https://q1.qlogo.cn/g?b=qq&nk={qq}&s=100" if (qq and not username) else ""
            avatar_key = f"qq_{qq}" if (qq and not username) else ""
            covers, avatar, nameplate, frame = await asyncio.gather(
                prefetch_covers(cache, sd_scores + dx_scores),
                fetch_player_asset(cache, "maimai", "icon", prefs["mai_icon_id"])
                if prefs.get("mai_icon_id") else fetch_avatar(cache, avatar_url, avatar_key),
                fetch_player_asset(cache, "maimai", "plate", prefs.get("mai_plate_id")),
                fetch_player_asset(cache, "maimai", "frame", prefs.get("mai_frame_id")),
            )
        finally:
            if owns_cache:
                await cache.close()

        meta = B50PlayerMeta(
            prober="divingfish",
            course_rank=int(user_info.additional_rating or 0),
            plate_text=str(user_info.plate or ""),
            avatar=avatar, nameplate=nameplate, frame=frame,
            theme=prefs.get("b50_theme", "circle"),
        )

        b64 = await render_image_async(
            render_b50,
            name,
            float(user_info.rating or 0),
            [("SD Best 35", sd_scores), ("DX Best 15", dx_scores)],
            covers,
            meta=meta,
            label="B50 图片",
        )
        if b64:
            yield image_result(event, b64)
            return

        lines = [f"# 🎵 {name} 的 Best 50\n", f"**Rating: {user_info.rating}**\n"]

        def _fmt_song(c) -> str:
            diff = MAIMAI_DIFF_LABELS[c.level_index] if 0 <= c.level_index < 5 else "?"
            stype = (getattr(c, "type", "") or "SD").upper()
            return f"【{stype}】{c.title} [{diff}]"

        def _render_table(title: str, items: list, limit: int) -> None:
            if not items:
                return
            total = sum(c.ra for c in items)
            lines.append(f"## {title} (总Ra: {total})\n")
            lines.append("| # | 曲名 | 定数 | 达成率 | 评级 | Ra | FC |")
            lines.append("|---|------|------|--------|------|-----|-----|")
            for i, c in enumerate(items[:limit], 1):
                ds = f"{c.ds:.1f}" if c.ds else "?"
                lines.append(
                    f"| {i} | {_fmt_song(c)} | {ds} | {c.achievements:.4f}% | "
                    f"{fmt_rate(c.rate)} | {c.ra} | {fmt_fc(c.fc)} |"
                )
            lines.append("")

        _render_table("SD Best 35", sd_charts, 35)
        _render_table("DX Best 15", dx_charts, 15)
        lines.extend([
            "",
            "——————————————",
            "由水鱼查分器提供数据",
            "发送「更改查分器 水鱼/落雪」以切换",
        ])
        yield markdown_result(event, "\n".join(lines))

    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        logger.exception("B50 查询异常")
        yield plain_result(event, f"查询失败：{e}")


async def mai_minfo_handler(
    event: AstrMessageEvent,
    api: MaimaiAPI,
    data_mgr: MusicDataManager,
    qq: int | None = None,
    token: str | None = None,
    cover_cache=None,
    ds_history=None,
    **_: Any,
):
    """水鱼单曲成绩查询（优先使用 Import-Token 调现代 POST /player/record）。"""
    try:
        args = event.get_message_str().strip().split(maxsplit=1)
        if len(args) < 2:
            yield plain_result(event, "用法：minfo <歌曲名/ID/别名>")
            return

        query = args[1].strip()
        music, candidates = data_mgr.resolve_music(query)
        if not music:
            if len(candidates) > 1:
                yield plain_result(event, _format_multi_match(candidates))
            else:
                yield plain_result(event, "未找到匹配的歌曲。")
            return

        if qq is None:
            qq = extract_at_qq(event)
        try:
            if token:
                records = await api.query_player_record(
                    music_id=int(music.id), import_token=token
                )
            else:
                records = await api.query_user_record_dev(qqid=qq, music_id=int(music.id))
        except MusicNotPlayError:
            yield plain_result(event, f"未查询到 {music.title} 的游玩记录。")
            return

        if (pic := await song_picture(event, data_mgr, music, "maimai", cover_cache, ds_history, records)):
            yield pic
            return
        lines = [f"🎵 {music.title} (ID:{music.id})"]
        for r in records:
            label = DIFF_INDEX_TO_LABEL.get(r.level_index, "?")
            fc = r.fc.upper() if r.fc else "-"
            fs = r.fs.upper() if r.fs else "-"
            lines.append(
                f"  [{label}] {r.achievements:.4f}% | DX:{r.dxScore} | "
                f"Ra:{r.ra} | FC:{fc} FS:{fs}"
            )
        yield plain_result(event, "\n".join(lines))

    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        logger.exception("minfo 查询异常")
        yield plain_result(event, f"查询失败：{e}")


async def mai_ginfo_handler(
    event: AstrMessageEvent,
    api: MaimaiAPI,
    data_mgr: MusicDataManager,
    qq: int | None = None,
    cover_cache: CoverCache | None = None,
    ds_history=None,
    **_: Any,
):
    """全球歌曲统计（有封面缓存时输出 2027 高清统计卡片，否则回退文字 + 饼图）。"""
    try:
        args = event.get_message_str().strip().split()
        if len(args) < 2:
            yield plain_result(event, "用法：ginfo <歌曲名/ID> [难度]")
            return

        query = args[1]
        diff_idx = parse_diff_index(args[2], default=3) if len(args) >= 3 else 3
        assert diff_idx is not None

        music, candidates = data_mgr.resolve_music(query)
        if not music:
            music = candidates[0] if candidates else None
        if not music:
            yield plain_result(event, "未找到匹配的歌曲。")
            return

        if diff_idx >= len(music.level):
            yield plain_result(event, f"该歌曲没有 {DIFF_INDEX_TO_LABEL.get(diff_idx, str(diff_idx))} 难度。")
            return

        stats = music.stats[diff_idx] if music.stats and diff_idx < len(music.stats) else None
        if not stats:
            yield plain_result(event, "暂无该难度的统计数据。")
            return

        label = DIFF_INDEX_TO_LABEL.get(diff_idx, str(diff_idx))
        if cover_cache is not None:
            try:
                rank_dist: list[tuple[str, float]] = []
                if stats.dist:
                    total_dist = float(sum(v for v in stats.dist if v > 0))
                    if total_dist > 0:
                        low_sum = sum(v for v in stats.dist[:5] if v > 0)
                        ordered = [
                            ("SSS+", stats.dist[13] if len(stats.dist) > 13 else 0),
                            ("SSS", stats.dist[12] if len(stats.dist) > 12 else 0),
                            ("SS+", stats.dist[11] if len(stats.dist) > 11 else 0),
                            ("SS", stats.dist[10] if len(stats.dist) > 10 else 0),
                            ("S+", stats.dist[9] if len(stats.dist) > 9 else 0),
                            ("S", stats.dist[8] if len(stats.dist) > 8 else 0),
                            ("AAA", stats.dist[7] if len(stats.dist) > 7 else 0),
                            ("AA", stats.dist[6] if len(stats.dist) > 6 else 0),
                            ("A", stats.dist[5] if len(stats.dist) > 5 else 0),
                            ("≤BBB", low_sum),
                        ]
                        rank_dist = [(k, v / total_dist * 100.0) for k, v in ordered]
                fc_dist: list[tuple[str, float]] = []
                counts = getattr(stats, "fc_dist", None)
                if counts and len(counts) == 5 and (fc_total := sum(counts)) > 0:
                    fc_dist = [
                        (lbl, value / fc_total * 100.0)
                        for lbl, value in zip(("FC", "FC+", "AP", "AP+"), counts[1:])
                    ]
                jp_ds = None
                if ds_history is not None:
                    try:
                        jp_ds = ds_history.get_jp_latest_ds("maimai", str(music.id), diff_idx)
                    except Exception:
                        jp_ds = None
                charter = music.charts[diff_idx].charter if diff_idx < len(music.charts) else ""
                card = GinfoCardData(
                    song_id=str(music.id),
                    title=music.title,
                    artist=music.basic_info.artist,
                    chart_type=music.type,
                    diff_index=diff_idx,
                    level_label=str(music.level[diff_idx]),
                    ds=float(music.ds[diff_idx]) if diff_idx < len(music.ds) else 0.0,
                    fit_diff=float(stats.fit_diff) if stats.fit_diff else None,
                    jp_ds=jp_ds,
                    charter=charter,
                    play_count=int(stats.cnt or 0),
                    avg_ach=float(stats.avg or 0.0),
                    avg_dx=float(stats.avg_dx or 0.0),
                    std_dev=float(stats.std_dev or 0.0),
                    rank_dist=rank_dist,
                    fc_dist=fc_dist,
                )
                cover = await cover_cache.get(int(music.id))
                pic = await render_image_async(render_ginfo_card, card, cover, label="全服统计卡片")
                if pic:
                    yield image_result(event, pic)
                    return
            except Exception:
                logger.exception("ginfo 卡片渲染失败，回退文字模式")

        lines = [
            f"📊 {music.title} [{label}] 全球统计",
            f"游玩次数: {stats.cnt:.0f}" if stats.cnt else "游玩次数: N/A",
            f"拟合难度: {stats.fit_diff}" if stats.fit_diff else "",
            f"平均达成率: {stats.avg:.2f}%" if stats.avg else "",
            f"平均 DX 分: {stats.avg_dx:.2f}" if stats.avg_dx else "",
            f"标准差: {stats.std_dev:.2f}" if stats.std_dev else "",
        ]

        b64: str | None = None
        counts = getattr(stats, "fc_dist", None)
        if counts and len(counts) == 5 and (total := sum(counts)) > 0:
            lines.append("达成占比（互斥）：" + " / ".join(
                f"{label} {value / total:.2%}"
                for label, value in zip(("FC", "FC+", "AP", "AP+"), counts[1:])
            ))

        if stats.dist:
            dist_data = {
                _DIST_LABELS[i]: v
                for i, v in enumerate(stats.dist)
                if i < len(_DIST_LABELS) and v > 0
            }
            if dist_data:
                b64 = await asyncio.to_thread(
                    lambda: image_to_base64(pie_chart(dist_data, title=f"{music.title} [{label}] 分布"))
                )
                lines.extend(["", "（成绩分布饼图已生成）"])

        yield plain_result(event, "\n".join(line for line in lines if line))
        if b64:
            yield image_result(event, b64)

    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        logger.exception("ginfo 查询异常")
        yield plain_result(event, f"查询失败：{e}")


async def mai_score_line_handler(
    event: AstrMessageEvent,
    data_mgr: MusicDataManager,
    cover_cache: CoverCache | None = None,
    **_: Any,
):
    """分数线计算（同时支持 `分数线` 与 `mailine`，按 maimai DX 真实加权规则计算）。"""
    try:
        text, text_only = _split_text_flag(event.get_message_str().strip().lstrip("/"))
        m = _SCORELINE_RE.match(text)
        if not m:
            if "帮助" in text:
                yield plain_result(
                    event,
                    "分数线用法：分数线 <目标%或评级> <歌曲名> [难度]\n"
                    "例如：分数线 100.5% 834 紫  或  分数线 sss+ 系ぎて 紫",
                )
                return
            yield plain_result(event, "用法：分数线 <目标%或评级> <歌曲名> [难度]")
            return

        raw_target = m.group(1).strip().lower()
        if raw_target in _MAI_SCORELINE_RANKS:
            target = _MAI_SCORELINE_RANKS[raw_target]
        else:
            try:
                target = float(raw_target)
            except ValueError:
                yield plain_result(event, "目标格式错误，请输入达成率（如 100.5%）或评级（如 SSS+ / SSS）。")
                return
        query = m.group(2).strip()
        diff_idx = parse_diff_index(m.group(3), default=3)
        assert diff_idx is not None

        music, candidates = data_mgr.resolve_music(query)
        if not music:
            music = candidates[0] if candidates else None
        if not music:
            yield plain_result(event, "未找到匹配的歌曲。")
            return

        if diff_idx >= len(music.charts):
            yield plain_result(event, "该歌曲没有此难度。")
            return

        notes = music.charts[diff_idx].notes
        try:
            calc = compute_mai_score_line(notes, target)
        except ValueError as err:
            yield plain_result(event, str(err))
            return

        label = DIFF_INDEX_TO_LABEL.get(diff_idx, str(diff_idx))
        lines = [
            f"🎵 {music.title} [{label}]（{music.level[diff_idx]} / {music.ds[diff_idx]:.1f}）",
            f"目标: {target:.4f}%（容错空间 {calc['gap']:.4f}%）",
            f"总 Note 数: {calc['total_notes']}（加权基数 {calc['base_weight']}）",
            f"允许 TAP GREAT: ≤ {calc['max_tap_great']} 个（1 个 -{calc['tap_great_loss']:.4f}%）",
            f"等效换算: HOLD GR = 2× | SLIDE GR = 3× | GOOD = 2.5× | MISS = 5×",
        ]
        if calc["brk"] > 0:
            lines.append(
                f"BREAK ({calc['brk']}个): 50落 -{calc['break_50_loss']:.4f}% (≤{calc['max_break_50']}个) | "
                f"100落 -{calc['break_100_loss']:.4f}% | 2000GR -{calc['break_2000_loss']:.4f}%"
            )
        if not text_only:
            rows = []
            for key, name, accent in (
                ("tap_great", "TAP GREAT", "great"), ("hold_great", "HOLD GREAT", "great"),
                ("slide_great", "SLIDE GREAT", "great"), ("tap_good", "TAP GOOD", "good"),
                ("tap_miss", "TAP MISS", "miss"), ("break_50", "BREAK 50落", "break"),
                ("break_100", "BREAK 100落", "break"), ("break_2000", "BREAK 2000 GR", "break"),
            ):
                loss = calc.get(key + "_loss")
                if loss:
                    count = calc.get("max_" + key, int(calc["gap"] / loss + 1e-9))
                    rows.append(ScorelineItem(name, f"≤ {count}", f"-{loss:.4f}%", accent))
            card = ScorelineCardData(
                game="maimai", music_id=int(music.id), title=music.title, chart_type=music.type,
                level_index=diff_idx, level_label=music.level[diff_idx], ds=music.ds[diff_idx],
                target_label=f"{target:.4f}%", budget_label=f"{calc['gap']:.4f}%",
                note_stats=(("TOTAL", calc["total_notes"]), ("TAP", notes.tap), ("HOLD", notes.hold),
                            ("SLIDE", notes.slide), ("TOUCH", getattr(notes, "touch", 0)), ("BREAK", calc["brk"])),
                rows=tuple(rows), tips=(lines[2], lines[4], "每行独立计算，混合判定共用容错空间。"),
            )
            cover = await optional_jacket(cover_cache, music.id)
            pic = await render_image_async(render_scoreline_card, card, cover, label="舞萌分数线卡")
            if pic:
                yield image_result(event, pic)
                return
        yield plain_result(event, "\n".join(lines))

    except Exception as e:
        logger.exception("分数线计算异常")
        yield plain_result(event, f"计算失败：{e}")


async def mai_score_calc_handler(
    event: AstrMessageEvent,
    data_mgr: MusicDataManager,
    **_: Any,
):
    """分数计算：X的Y是多少分。"""
    try:
        text = event.get_message_str().strip()
        m = _SCORE_CALC_RE.match(text)
        if not m:
            yield plain_result(event, "用法：<定数>的<达成率>是多少分")
            return
        ds = float(m.group(1))
        achievements = float(m.group(2))
        ra = data_mgr.compute_ra(ds, achievements)
        yield plain_result(event, f"定数 {ds} 达成率 {achievements}% = Ra {ra}")
    except Exception as e:
        yield plain_result(event, f"计算失败：{e}")


async def mai_ranking_handler(
    event: AstrMessageEvent,
    api: MaimaiAPI,
    **_: Any,
):
    """查看排行榜。"""
    try:
        ranking = await api.rating_ranking()
        if not ranking:
            yield plain_result(event, "排行榜数据为空。")
            return
        lines = ["🏆 Rating 排行榜 (Top 30)"]
        for i, u in enumerate(ranking[:30], 1):
            lines.append(f"{i:2d}. {u.username} — {u.ra}")
        yield plain_result(event, "\n".join(lines))
    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        logger.exception("排行榜查询异常")
        yield plain_result(event, f"查询失败：{e}")


async def mai_my_ranking_handler(
    event: AstrMessageEvent,
    api: MaimaiAPI,
    qq: int | None = None,
    token: str | None = None,
    **_: Any,
):
    """查看我的排名。"""
    try:
        if qq is None:
            qq = extract_at_qq(event)
        user_info = await api.query_user_b50(qqid=qq, token=token)
        ranking = await api.rating_ranking()

        position = next(
            (i for i, u in enumerate(ranking, 1) if u.username in (user_info.username, user_info.nickname)),
            None,
        )
        name = user_info.nickname or user_info.username
        if position:
            yield plain_result(event, f"📊 {name}\nRating: {user_info.rating}\n排名: 第 {position} 名")
        else:
            yield plain_result(event, f"📊 {name}\nRating: {user_info.rating}\n未进入排行榜")
    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        logger.exception("排名查询异常")
        yield plain_result(event, f"查询失败：{e}")


# ================================================================
# 落雪查分器 (Lxns) — maimai DX B50 / minfo
# ================================================================

async def lxns_mai_b50_handler(
    event: AstrMessageEvent,
    lxns: LxnsAPI,
    qq: int | None = None,
    music_data: MusicDataManager | None = None,
    lxns_token: str = "",
    cover_cache: CoverCache | None = None,
    ap_only: bool = False,
    user_prefs: dict[str, str] | None = None,
    **_: Any,
):
    """落雪 maimai DX B50 / AP50 查询。"""
    prefs = user_prefs or {}
    try:
        args = event.get_message_str().strip().split(maxsplit=1)
        query = args[1].strip() if len(args) > 1 else None
        fc_arg = int(query) if query and query.isdigit() else None

        ds_map: dict[tuple[int, int], float] = {}
        if music_data:
            ds_map = await music_data.get_lxns_ds_map()
        else:
            try:
                song_data = await full_song_list(lxns.mai_song_list)
                ds_map = maimai_constants(song_data)
            except Exception as e:
                logger.warning(f"落雪歌曲数据加载失败: {e}")

        player, friend_code, use_oauth = await resolve_lxns_player(
            lxns, "maimai", lxns_token=lxns_token, qq=qq, friend_code=fc_arg
        )
        if not player or not friend_code:
            yield plain_result(event, "未找到玩家。请先执行 `绑定QQ <QQ号>` 绑定，或使用 `绑定落雪` 授权。")
            return

        if ap_only:
            bests_data = (await lxns.oauth_get_ap_bests(lxns_token) if use_oauth
                          else await lxns.mai_ap_bests(friend_code))
        else:
            bests_data = (await lxns.oauth_get_bests(lxns_token, "maimai") if use_oauth
                          else await lxns.mai_bests(friend_code))

        name = player.get("name", "未知")
        standard = bests_data.get("standard") or []
        dx = bests_data.get("dx") or []

        def subtotal(key, scores):
            value = bests_data.get(key)
            return int(value) if value is not None else sum(int(s.get("dx_rating") or s.get("rating") or 0) for s in scores)

        standard_total = subtotal("standard_total", standard)
        dx_total = subtotal("dx_total", dx)
        rating = standard_total + dx_total if ap_only else player.get("rating", 0)

        def constant(s):
            sid = lxns_id_to_df(int(s["id"]), s.get("type", "dx"))
            return ds_map.get((sid, int(s.get("level_index", 3))))

        def _to_unified(s: dict):
            return from_lxns_maimai(
                s, ds=constant(s)
            )

        standard_scores = [_to_unified(s) for s in standard]
        dx_scores = [_to_unified(s) for s in dx]
        _fill_max_dx_scores(standard_scores + dx_scores, music_data)

        owns_cache = cover_cache is None and music_data is not None
        cache = cover_cache or (
            CoverCache(music_data.cover_dir, lxns=lxns, http_proxy=lxns.http_proxy)
            if music_data
            else None
        )
        try:
            covers, avatar, nameplate, frame = await asyncio.gather(
                prefetch_covers(cache, standard_scores + dx_scores),
                fetch_player_asset(cache, "maimai", "icon", prefs.get("mai_icon_id") or player.get("icon")),
                fetch_player_asset(cache, "maimai", "plate", prefs.get("mai_plate_id") or player.get("name_plate")),
                fetch_player_asset(cache, "maimai", "frame", prefs.get("mai_frame_id") or player.get("frame")),
            )
        finally:
            if owns_cache and cache is not None:
                await cache.close()

        trophy = player.get("trophy") or {}
        plate_obj = player.get("name_plate") or {}
        meta = B50PlayerMeta(
            prober="lxns", ap_only=ap_only,
            course_rank=int(player.get("course_rank") or 0),
            class_rank=int(player.get("class_rank") or 0),
            plate_text=str(plate_obj.get("name", "")) if isinstance(plate_obj, dict) else "",
            trophy_text=str(trophy.get("name", "")) if isinstance(trophy, dict) else "",
            trophy_color=str(trophy.get("color", "")) if isinstance(trophy, dict) else "",
            avatar=avatar, nameplate=nameplate, frame=frame,
            theme=prefs.get("b50_theme", "circle"),
        )

        b64 = await render_image_async(
            render_b50,
            name,
            float(rating or 0),
            [("旧版本 Best 35", standard_scores), ("新版本 Best 15", dx_scores)],
            covers,
            meta=meta,
            label="落雪 B50 图片",
        )
        if b64:
            yield image_result(event, b64)
            return

        lines = [
            f"# 🎵 {name} 的 {'AP ' if ap_only else ''}Best 50\n",
            f"**Rating: {rating}** (旧谱面: {standard_total} / 新谱面: {dx_total})\n",
        ]

        def _fmt_song(s: dict) -> str:
            stype = "DX" if s.get("type") == "dx" else "ST"
            idx = int(s.get("level_index", 3))
            diff = MAIMAI_DIFF_LABELS[idx] if 0 <= idx < 5 else "?"
            return f"【{stype}】{s.get('song_name', '?')} [{diff}]"

        def _render_table(title: str, items: list, limit: int) -> None:
            if not items:
                return
            lines.append(f"## {title}\n")
            lines.append("| # | 曲名 | 定数 | 达成率 | DX分 | 评级 | Rating | FC |")
            lines.append("|---|------|------|--------|------|------|--------|-----|")
            for i, s in enumerate(items[:limit], 1):
                lv = constant(s)
                ds_str = f"{lv:.1f}" if lv is not None else "?"
                r = float(s.get("dx_rating") or s.get("rating") or 0)
                lines.append(
                    f"| {i} | {_fmt_song(s)} | {ds_str} | "
                    f"{float(s.get('achievements') or 0):.4f}% | {s.get('dx_score', 0)} | "
                    f"{fmt_rate(s.get('rate'))} | {r:.1f} | {fmt_fc(s.get('fc'))} |"
                )
            lines.append("")

        _render_table("旧版本 Best 35", standard, 35)
        _render_table("新版本 Best 15", dx, 15)
        lines.extend([
            "",
            "——————————————",
            "由落雪咖啡屋提供数据",
            "发送「更改查分器 水鱼/落雪」以切换",
        ])
        yield markdown_result(event, "\n".join(lines))

    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        logger.exception("落雪 maimai B50 查询异常")
        yield plain_result(event, f"查询失败：{e}")


async def lxns_mai_minfo_handler(
    event: AstrMessageEvent,
    lxns: LxnsAPI,
    qq: int | None = None,
    music_data: MusicDataManager | None = None,
    lxns_token: str = "",
    cover_cache=None,
    ds_history=None,
    **_: Any,
):
    """落雪 maimai DX 单曲成绩查询。"""
    try:
        args = event.get_message_str().strip().split(maxsplit=1)
        if len(args) < 2:
            yield plain_result(event, "用法：maiminfo <歌曲名/ID/别名>")
            return

        query = args[1].strip()
        target = None
        resolved_name: str | None = None
        resolved_lxns_id: int | None = None
        resolved_type: str | None = None
        if music_data:
            m, candidates = music_data.resolve_music(query)
            target = m or (candidates[0] if candidates else None)
            if target:
                resolved_lxns_id = df_id_to_lxns(int(target.id))
                resolved_name = target.title
                resolved_type = "dx" if target.type.upper() == "DX" else "standard"

        player, fc, use_oauth = await resolve_lxns_player(
            lxns, "maimai", lxns_token=lxns_token, qq=qq
        )
        if not player or not fc:
            yield plain_result(event, "未找到玩家。请先执行 `绑定QQ <QQ号>` 绑定，或使用 `绑定落雪` 授权。")
            return

        search_id = resolved_lxns_id or (df_id_to_lxns(int(query)) if query.isdigit() else None)
        search_name = resolved_name or (None if query.isdigit() else query)
        if resolved_type is None and query.isdigit():
            resolved_type = "dx" if int(query) >= 10000 else "standard"

        scores: list[dict[str, Any]] = []
        if use_oauth:
            all_scores = await lxns.oauth_get_scores(lxns_token, "maimai")
            if search_id is not None:
                scores = [
                    s for s in all_scores
                    if s.get("id") == search_id and (not resolved_type or s.get("type") == resolved_type)
                ]
            if not scores and search_name:
                target = None
                q_lower = search_name.lower()
                scores = [s for s in all_scores if q_lower in s.get("song_name", "").lower()]
        else:
            types_to_try = [resolved_type] if resolved_type else ["dx", "standard"]
            for stype in types_to_try:
                params: dict[str, Any] = {"song_type": stype}
                if search_id is not None:
                    params["song_id"] = search_id
                else:
                    params["song_name"] = search_name or query
                try:
                    raw = await lxns.mai_bests(fc, **params)
                except MaimaiError:
                    continue
                if isinstance(raw, list):
                    scores = raw
                elif isinstance(raw, dict):
                    scores = raw.get("standard", []) + raw.get("dx", [])
                    if not scores and ("achievements" in raw or "song_name" in raw):
                        scores = [raw]
                if scores:
                    break

        if not scores:
            yield plain_result(event, f"未找到歌曲「{query}」的成绩记录。")
            return

        if target and (pic := await song_picture(event, music_data, target, "maimai", cover_cache, ds_history, scores)):
            yield pic
            return
        scores.sort(key=lambda s: int(s.get("level_index", 0)))
        first = scores[0]
        title = first.get("song_name") or resolved_name or query
        sid = first.get("id", search_id or "?")
        lines = [f"🎵 {title} (ID:{sid})"]
        for s in scores:
            idx = int(s.get("level_index", 3))
            diff_label = DIFF_INDEX_TO_LABEL.get(idx, s.get("level", "?"))
            stype_label = "DX" if s.get("type") == "dx" else "ST"
            fc_label = s.get("fc", "") or "-"
            fs_label = s.get("fs", "") or "-"
            rate = s.get("rate", "") or "-"
            lines.append(
                f"  [{stype_label} {diff_label}] {float(s.get('achievements') or 0):.4f}% | "
                f"{rate} | DX:{s.get('dx_score', 0)} | FC:{fc_label} FS:{fs_label}"
            )
        yield plain_result(event, "\n".join(lines))

    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        logger.exception("落雪 maimai minfo 异常")
        yield plain_result(event, f"查询失败：{e}")
