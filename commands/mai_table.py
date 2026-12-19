"""牌桌命令：定数表、推分建议、版牌进度、等级进度。"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from ..core.errors import MaimaiError, describe_error
from ..core.event import image_result, markdown_result, plain_result
from ..core.logging import get_logger
from ..core.utils import DIFF_INDEX_TO_LABEL, MAIMAI_DIFF_LABELS
from ..data.mai_data import LEVEL_LIST, MusicDataManager, achievements_label, music_by_plan
from ..data.unified import from_lxns_maimai
from ..data.filters import VERSION_MAP as _VERSION_MAP
from ..data.plates import resolve_mai_plate_id
from ..render.plate_preview import render_plate_progress_card
from .score_common import fetch_player_asset, render_image_async, resolve_lxns_player

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent
    from ..clients.divingfish import MaimaiAPI
    from ..clients.lxns import LxnsAPI

logger = get_logger(__name__)

_TABLE_CN_RE = re.compile(r"^(?!更新)(.+?)定数表$")
_TABLE_EN_RE = re.compile(r"^maitable(?:\s+(.+))?$", re.I)
_RISE_CN_RE = re.compile(r"^我要在?([0-9]+\+?)?[上加\+]([0-9]+)?分\s?(.+)?$")
_RISE_EN_RE = re.compile(r"^mairise(?:\s+([0-9]+\+?))?(?:\s+([0-9]+))?(?:\s+(.+))?$", re.I)
_PLATE_RE = re.compile(
    r"^([真超檄橙暁晓桃櫻樱紫菫堇白雪輝辉舞霸熊華华爽煌星宙祭祝双宴彩镜丸环圆魔])"
    r"(舞舞|舞者|霸者|[極极将神舞者])进度\s?(.+)?$"
)
_LEVEL_PROG_RE = re.compile(
    r"^([0-9]+\+?)\s?([abcdsfxp\+]+)\s?([一-龥]+)?进度\s?([0-9]+)?\s?(.+)?$",
    re.I,
)

_RANK_THRESHOLDS = {
    "sss+": 100.5, "sss": 100.0, "ss+": 99.5, "ss": 99.0,
    "s+": 98.0, "s": 97.0, "aaa": 94.0, "aa": 90.0, "a": 80.0,
    "bbb": 75.0, "bb": 70.0, "b": 60.0, "c": 50.0, "d": 0.0,
}

_RANK_MAP = {
    "極": "極", "极": "極",
    "将": "将",
    "神": "神",
    "舞": "舞舞", "舞舞": "舞舞",
    "者": "者", "霸者": "者", "舞者": "者",
}


def _rank_threshold(rank_str: str) -> float | None:
    """把评价字符串映射到「达到该评价所需最低达成率」，未知评价返回 ``None``。"""
    return _RANK_THRESHOLDS.get(rank_str.strip().lower())


def _rise_suggestion(chart: Any, music: Any, level: str | None = None) -> tuple | None:
    """计算单首成绩的推分建议（纯函数，严格锁定 song_id + level_index）。

    兼容 DivingFish ``ChartInfo``（``ra`` / ``song_id``）与 ``UnifiedScore``（``rating`` / ``music_id``）。
    返回 ``(gain, title, level_label, old_ra, new_ra)`` 或 ``None``。
    """
    idx = chart.level_index
    if idx is None or idx < 0 or idx >= len(music.ds):
        return None
    if level and music.level[idx] != level:
        return None
    ach = getattr(chart, "achievements", None)
    if ach is None:
        return None
    ra_raw = getattr(chart, "ra", None)
    old_ra = int(ra_raw) if ra_raw is not None else int(getattr(chart, "rating", 0) or 0)
    ds = music.ds[idx]
    target_ach = min(float(ach) + 1.0, 100.5)
    is_ap = (getattr(chart, "fc", "") or "").lower() in ("ap", "app")
    new_ra = MusicDataManager.compute_ra(ds, target_ach, is_ap=is_ap)
    if new_ra <= old_ra:
        return None
    return (new_ra - old_ra, chart.title, music.level[idx], old_ra, new_ra)


def _check_plate_rank(record: Any, rank: str) -> bool:
    """按 maimai DX 真实版牌规则判定是否达成。"""
    ach = float(getattr(record, "achievements", 0) or 0)
    fc = (getattr(record, "fc", "") or "").lower()
    fs = (getattr(record, "fs", "") or "").lower()
    if rank == "極":
        return fc in ("fc", "fcp", "ap", "app")
    if rank == "将":
        return ach >= 100.0
    if rank == "神":
        return fc in ("ap", "app")
    if rank == "舞舞":
        return fs in ("fsd", "fsdp")
    if rank == "者":
        return ach >= 80.0
    return False


async def mai_rating_table_handler(
    event: AstrMessageEvent,
    data_mgr: MusicDataManager,
    cover_cache=None,
    *,
    arg: str | None = None,
    **_: Any,
):
    """X定数表 / maitable <等级>。"""
    text = event.get_message_str().strip()
    text = text.lstrip("/").replace("舞萌定数表", "maitable", 1)
    level = arg
    if level is None:
        m = _TABLE_EN_RE.match(text) or _TABLE_CN_RE.match(text)
        if not m:
            return
        level = (m.group(1) or "").strip()
    if not level:
        yield plain_result(event, f"用法：maitable <等级> 或 <等级>定数表\n可用：{', '.join(LEVEL_LIST)}")
        return
    if (cover_cache and not _.get("markdown")) or level not in LEVEL_LIST:
        from .prober_ext import table_result, QueryError

        try:
            yield await table_result(
                event, data_mgr, None if _.get("markdown") else cover_cache, "maimai", level, rt=_.get("rt")
            )
        except QueryError as exc:
            yield plain_result(event, str(exc))
        except Exception as exc:
            logger.warning(f"舞萌定数表查询失败 ({type(exc).__name__})")
            yield plain_result(event, "查询失败，请检查曲库和账号授权。")
        return
    plan = music_by_plan(data_mgr.music_list, level)
    if not plan:
        yield plain_result(event, f"没有 {level} 等级的歌曲。")
        return

    lines = [f"# 📋 {level} 定数表\n"]
    by_ds: dict[float, list[str]] = {}
    for info in plan.values():
        entries = info.values() if isinstance(info, dict) else [info]
        for rm in entries:
            music = data_mgr.music_list.by_id(rm.id)
            title = music.title if music else str(rm.id)
            idx = int(rm.lv) if str(rm.lv).isdigit() else -1
            diff = MAIMAI_DIFF_LABELS[idx] if 0 <= idx < len(MAIMAI_DIFF_LABELS) else "?"
            by_ds.setdefault(rm.ds, []).append(f"| {rm.id} | {title} | {diff} |")

    for ds in sorted(by_ds):
        songs = by_ds[ds]
        lines.append(f"## {ds}（{len(songs)}首）\n")
        lines.append("| ID | 曲名 | 难度 |")
        lines.append("|-----|------|------|")
        lines.extend(songs)
        lines.append("")

    yield markdown_result(event, "\n".join(lines))


async def mai_rise_score_handler(
    event: AstrMessageEvent,
    api: MaimaiAPI,
    data_mgr: MusicDataManager,
    prober: str = "divingfish",
    lxns: LxnsAPI | None = None,
    lxns_token: str = "",
    qq: int | None = None,
    token: str | None = None,
    **_: Any,
):
    """推分建议（支持 `我要在...` 与 `mairise`，以及水鱼/落雪双查分器）。"""
    try:
        text = event.get_message_str().strip()
        m = _RISE_EN_RE.match(text) or _RISE_CN_RE.match(text)
        if not m:
            yield plain_result(event, "用法：我要在<等级>上<N>分 或 mairise [等级] [目标分]")
            return

        level = m.group(1)
        target_gain = int(m.group(2)) if m.group(2) else 1
        username = m.group(3)

        all_charts: list[tuple[str, Any]] = []  # (df_song_id, chart_obj)
        if prober == "lxns" and lxns is not None:
            player, fc, use_oauth = await resolve_lxns_player(
                lxns, "maimai", lxns_token=lxns_token, qq=qq
            )
            if not player or not fc:
                yield plain_result(event, "未找到落雪玩家记录，请先绑定 QQ 或授权落雪。")
                return
            bests = (
                await lxns.oauth_get_bests(lxns_token, "maimai")
                if use_oauth
                else await lxns.mai_bests(fc)
            )
            for s in bests.get("standard", []) + bests.get("dx", []):
                u = from_lxns_maimai(s)
                all_charts.append((str(u.music_id), u))
        else:
            user_info = (await api.query_user_b50(username=username) if username
                         else await api.query_user_b50(qqid=qq, token=token))
            if not user_info.charts:
                yield plain_result(event, "未找到游玩记录。请先绑定查分器。")
                return
            for c in (user_info.charts.sd or []) + (user_info.charts.dx or []):
                all_charts.append((str(c.song_id), c))

        all_charts.sort(key=lambda item: float(getattr(item[1], "ra", None) if getattr(item[1], "ra", None) is not None else getattr(item[1], "rating", 0)))
        suggestions = []
        for song_id, chart in all_charts[:50]:
            music = data_mgr.music_list.by_id(song_id)
            if not music:
                continue
            sug = _rise_suggestion(chart, music, level=level)
            if sug is not None:
                suggestions.append(sug)

        suggestions.sort(key=lambda x: -x[0])
        if not suggestions:
            yield plain_result(event, "未找到可提升的歌曲。")
            return

        lines = [f"📈 推分建议（目标 +{target_gain}）"]
        total_gain = 0
        for gain, title, lv, old_ra, new_ra in suggestions[:20]:
            if total_gain >= target_gain:
                break
            lines.append(f"  [{lv}] {title}: {old_ra} → {new_ra} (+{gain})")
            total_gain += gain
        yield plain_result(event, "\n".join(lines))

    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        logger.exception("推分建议异常")
        yield plain_result(event, f"查询失败：{e}")


async def mai_plate_progress_handler(
    event: AstrMessageEvent,
    api: MaimaiAPI,
    data_mgr: MusicDataManager,
    qq: int | None = None,
    token: str | None = None,
    cover_cache=None,
    prober: str = "divingfish",
    lxns: LxnsAPI | None = None,
    lxns_token: str = "",
    **_: Any,
):
    """版牌进度（支持水鱼与落雪双查分器，有封面缓存时渲染带官方牌子实图的进度卡）。"""
    try:
        text = event.get_message_str().strip()
        m = _PLATE_RE.match(text)
        if not m:
            return

        version_char = m.group(1)
        rank_char = m.group(2)
        username = m.group(3)

        versions = _VERSION_MAP.get(version_char)
        rank = _RANK_MAP.get(rank_char, rank_char)
        if not versions:
            yield plain_result(event, "未识别的版本。")
            return

        player_label = username or ""
        if prober == "lxns" and lxns is not None and not username:
            player, fc, use_oauth = await resolve_lxns_player(
                lxns, "maimai", lxns_token=lxns_token, qq=qq
            )
            if not player or not fc:
                yield plain_result(event, "未找到落雪玩家记录，请先绑定 QQ 或授权落雪。")
                return
            player_label = str(player.get("name") or "")
            raw_scores = (
                await lxns.oauth_get_scores(lxns_token, "maimai")
                if use_oauth
                else await lxns.mai_scores(fc)
            )
            score_map = {}
            for s in raw_scores or []:
                u = from_lxns_maimai(s)
                score_map[(int(u.music_id), int(u.level_index))] = u
            include_remaster = version_char in ("舞", "霸")
            ver_set = set(versions)
            records = []
            for music in data_mgr.music_list:
                mid = int(music.id)
                if mid >= 100000:
                    continue
                if music.basic_info.version not in ver_set:
                    continue
                max_diff = len(music.level) if include_remaster else min(4, len(music.level))
                for idx in range(max_diff):
                    hit = score_map.get((mid, idx))
                    if hit is not None:
                        records.append(type("_Rec", (), {
                            "song_id": mid,
                            "title": music.title,
                            "level_index": idx,
                            "achievements": hit.achievements or 0.0,
                            "fc": hit.fc or "",
                            "fs": hit.fs or "",
                        })())
                    else:
                        records.append(type("_Rec", (), {
                            "song_id": mid,
                            "title": music.title,
                            "level_index": idx,
                            "achievements": 0.0,
                            "fc": "",
                            "fs": "",
                        })())
        elif token and not username:
            plate_name = ("丸" if version_char in ("环", "圆") else version_char) + rank_char
            records = await api.query_player_records(import_token=token, plate=plate_name)
        else:
            records = await api.query_user_plate(qqid=None if username else qq, username=username, version=versions)
        total = len(records)
        completed = sum(1 for r in records if _check_plate_rank(r, rank))
        pct = (completed / total * 100) if total > 0 else 0
        if cover_cache is not None:
            try:
                name = version_char + rank_char
                pid, _ = resolve_mai_plate_id(name, versions=versions, plate_goal=rank)
                plate = await fetch_player_asset(cover_cache, "maimai", "plate", pid) if pid else None
                labels = ("BAS", "ADV", "EXP", "MAS", "Re:MAS")
                counts = [0] * 5
                done = [0] * 5
                remaining = []
                songs = set()
                for record in records:
                    idx = record.level_index
                    songs.add(record.song_id)
                    counts[idx] += 1
                    if _check_plate_rank(record, rank):
                        done[idx] += 1
                    elif len(remaining) < 5:
                        remaining.append(f"[{labels[idx]}] {record.title}")
                stats = list(zip(labels, done, counts))
                pic = await render_image_async(
                    render_plate_progress_card, name, pid, plate, total_songs=len(songs),
                    diff_stats=stats if counts[4] else stats[:4], remaining_examples=remaining,
                    player_name=player_label, label="版牌进度",
                )
                if pic:
                    yield image_result(event, pic)
                    return
            except Exception:
                logger.exception("版牌进度图生成失败，回退文字")
        yield plain_result(
            event,
            f"📋 {version_char}{rank_char}进度\n"
            f"已完成: {completed}/{total} ({pct:.1f}%)\n"
            f"未完成: {total - completed}\n"
            f"发送 {version_char}{rank_char}完成表 查看带官方牌子实图的完成表。",
        )

    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        logger.exception("版牌进度异常")
        yield plain_result(event, f"查询失败：{e}")


async def mai_level_progress_handler(
    event: AstrMessageEvent,
    api: MaimaiAPI,
    data_mgr: MusicDataManager,
    qq: int | None = None,
    token: str | None = None,
    prober: str = "divingfish",
    lxns: LxnsAPI | None = None,
    lxns_token: str = "",
    **_: Any,
):
    """等级进度（支持水鱼与落雪双查分器）。"""
    try:
        text = event.get_message_str().strip()
        m = _LEVEL_PROG_RE.match(text)
        if not m:
            return

        level = m.group(1)
        rank_str = m.group(2).lower()
        filter_status = (m.group(3) or "").strip()
        page = int(m.group(4)) if m.group(4) else 1
        username = m.group(5)

        threshold = _rank_threshold(rank_str) if rank_str else None
        if prober == "lxns" and lxns is not None and not username:
            player, fc, use_oauth = await resolve_lxns_player(
                lxns, "maimai", lxns_token=lxns_token, qq=qq
            )
            if not player or not fc:
                yield plain_result(event, "未找到落雪玩家记录，请先绑定 QQ 或授权落雪。")
                return
            raw_scores = (
                await lxns.oauth_get_scores(lxns_token, "maimai")
                if use_oauth
                else await lxns.mai_scores(fc)
            )
            all_charts = [
                type("_Chart", (), {
                    "song_id": int(u.music_id),
                    "level_index": int(u.level_index),
                    "achievements": float(u.achievements or 0.0),
                })()
                for s in (raw_scores or [])
                for u in (from_lxns_maimai(s),)
            ]
        elif token and not username:
            all_charts = await api.query_player_records(import_token=token)
        elif username:
            user_info = await api.query_user_b50(username=username)
            all_charts = (
                (user_info.charts.sd or []) + (user_info.charts.dx or [])
                if user_info.charts
                else []
            )
        else:
            user_info = await api.query_user_b50(qqid=qq, token=token)
            all_charts = (
                (user_info.charts.sd or []) + (user_info.charts.dx or [])
                if user_info.charts
                else []
            )

        if not all_charts:
            yield plain_result(event, "未找到游玩记录。")
            return

        level_songs = [
            (music, i)
            for music in data_mgr.music_list
            if int(music.id) < 100000
            for i, lv in enumerate(music.level)
            if lv == level
        ]

        chart_map = {(c.song_id, c.level_index): c for c in all_charts}

        reached = []
        not_reached = []
        for music, idx in level_songs:
            chart = chart_map.get((int(music.id), idx))
            ach = chart.achievements if chart else 0
            if threshold is None or ach >= threshold:
                reached.append((music, idx, ach))
            else:
                not_reached.append((music, idx, ach))

        reached.sort(key=lambda x: -x[2])
        not_reached.sort(key=lambda x: -x[2])

        if threshold is None:
            results = reached
            lines = [f"📊 {level} 进度 (第{page}页)"]
        else:
            label = rank_str.upper()
            lines = [
                f"📊 {level} {label} 进度 (第{page}页)",
                f"已达到 {label}: {len(reached)} 首 | 未达到: {len(not_reached)} 首",
            ]
            if filter_status in ("未完成", "未达成", "未"):
                results = not_reached
            elif filter_status in ("已完成", "已达成", "已"):
                results = reached
            else:
                results = reached + not_reached

        start = (max(1, page) - 1) * 30
        page_items = results[start:start + 30]
        for music, idx, ach in page_items:
            diff_label = DIFF_INDEX_TO_LABEL.get(idx, str(idx))
            if ach > 0:
                status = achievements_label(ach)
                mark = "✅" if (threshold is not None and ach >= threshold) else ""
                lines.append(f"  {mark}[{diff_label}] {music.title}: {ach:.4f}% ({status})")
            else:
                mark = "❌" if threshold is not None else ""
                lines.append(f"  {mark}[{diff_label}] {music.title}: 未游玩")

        if not page_items:
            lines.append("  （无数据）")
        yield plain_result(event, "\n".join(lines))

    except MaimaiError as e:
        yield plain_result(event, describe_error(e))
    except Exception as e:
        logger.exception("等级进度异常")
        yield plain_result(event, f"查询失败：{e}")
