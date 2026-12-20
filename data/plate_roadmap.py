"""按调用方提供的目标谱面集合规划双游戏清牌路线，不查询曲库或玩家账号。"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import inf, isfinite

from .unified import CHU_DIFF_LABELS, MAIMAI_DIFF_LABELS, UnifiedScore

_TIERS = ("临门一脚", "稳健推进", "高难攻坚")
# 分数类目标：(达成线, 临门一脚容许差距)。舞萌用百分比，中二用原始分。
_NUMERIC = {
    "maimai": {"clear": (80.0, 1.0), "sss": (100.0, 0.5), "sss+": (100.5, 0.35)},
    "chunithm": {"clear": (500_000, 5_000), "ss": (1_000_000, 3_000),
                 "ss+": (1_005_000, 2_500), "sss": (1_007_500, 2_500),
                 "sss+": (1_009_000, 1_500)},
}
_MAI_FC = ("", "FC", "FC+", "AP", "AP+")
_MAI_FS = ("", "SYNC", "FS", "FS+", "FDX", "FDX+")
_CHU_FC = ("", "FC", "AJ", "AJC")
_CHU_CLEAR = ("", "FAILED", "CLEAR", "HARD", "BRAVE", "ABSOLUTE", "CATASTROPHY")
_LAMPS = {
    "maimai": {"fc": _MAI_FC[1:], "ap": _MAI_FC[3:], "fdx": _MAI_FS[4:]},
    "chunithm": {"fc": _CHU_FC[1:], "aj": _CHU_FC[2:], "ajc": _CHU_FC[3:]},
}
_ALIASES = {"FCP": "FC+", "APP": "AP+", "FSP": "FS+", "FSD": "FDX",
            "FSDP": "FDX+", "FSD+": "FDX+", "FDXP": "FDX+",
            "FULLCOMBO": "FC", "ALLJUSTICE": "AJ", "ALLJUSTICECRITICAL": "AJC",
            "CATASTROPHE": "CATASTROPHY"}


@dataclass(frozen=True, slots=True)
class PlateRoadmapItem:
    music_id: int
    title: str
    level_index: int
    level_label: str
    chart_type: str
    ds: float
    fit_diff: float | None
    current_score: float | int | None
    current_lamp: str
    gap_text: str
    tier: str
    effort_score: float


@dataclass(frozen=True, slots=True)
class PlateRoadmapResult:
    game: str
    plate_name: str
    goal: str
    total_charts: int
    completed_charts: int
    remaining_charts: int
    completion_rate: float
    quick_wins: tuple[PlateRoadmapItem, ...]
    steady_picks: tuple[PlateRoadmapItem, ...]
    boss_charts: tuple[PlateRoadmapItem, ...]
    all_remaining: tuple[PlateRoadmapItem, ...]


def _key(row: UnifiedScore, chu: bool) -> tuple[int, int, str]:
    kind = "" if chu else ("DX" if (row.type or "").strip().upper() == "DX" else "SD")
    return row.music_id, row.level_index, kind


def _lamp(value: str) -> str:
    key = (value or "").upper().replace("_", "").replace(" ", "").replace("-", "")
    return _ALIASES.get(key, key)


def _highest(order: tuple[str, ...], *values: str) -> str:
    return next((v for v in reversed(order) if v in values), "")


@dataclass(slots=True)
class _Best:
    score: int | float | None = None
    combo: str = ""
    sync: str = ""
    clear: str = ""

    def update(self, row: UnifiedScore, chu: bool) -> None:
        score = row.score if chu else row.achievements
        if (isinstance(score, (int, float)) and not isinstance(score, bool)
                and 0 <= score <= (1_010_000 if chu else 101.0)
                and (not chu or isinstance(score, int))):
            if self.score is None or score > self.score:
                self.score = score
        if chu:
            self.clear = _highest(_CHU_CLEAR, self.clear, _lamp(row.clear))
            self.combo = _highest(_CHU_FC, self.combo, _lamp(row.full_combo),
                                  "AJC" if self.score == 1_010_000 else "")
        else:
            self.combo = _highest(_MAI_FC, self.combo, _lamp(row.fc))
            self.sync = _highest(_MAI_FS, self.sync, _lamp(row.fs))


def _gap(best: _Best, game: str, goal: str) -> tuple[str, str, float | None] | None:
    """达标返回 None，否则给出灯、差距说明与可选的临门一脚优先分。"""
    chu = game == "chunithm"
    score = best.score
    lamp = best.sync if goal == "fdx" else best.combo or best.clear or best.sync
    unplayed = score is None and not (best.combo or best.sync or best.clear)

    if goal in _NUMERIC[game]:
        target, margin = _NUMERIC[game][goal]
        if chu and goal == "clear" and best.clear in _CHU_CLEAR[2:]:
            return None
        if score is None:
            return lamp, "未游玩" if unplayed else "缺少分数记录", None
        if score >= target:
            return None
        gap = target - score
        text = f"差 {gap} 分" if chu else f"差 {gap:.4f}%"
        # 与达成率直接比下界，避免 100.5 - 100.15 的二进制减法边界误判。
        return lamp, text, gap / (1 + margin) if score >= target - margin else None

    relevant = best.sync if goal == "fdx" else best.combo
    if relevant in _LAMPS[game][goal]:
        return None
    text = f"已 {relevant} 待 {goal.upper()}" if relevant else f"待 {goal.upper()}"
    if unplayed:
        return lamp, "未游玩", None
    # 快攻只是经验指标，不把高分误当作连击/同步灯。
    quick = None
    if goal == "fdx" and best.sync == "FS+":
        quick = 0.0
    elif score is not None:
        if not chu and (goal == "fc" and score >= 99.5 or
                        goal == "ap" and best.combo == "FC+" and score >= 100.3):
            quick = (101.0 - score) / 2
        elif chu and (goal == "fc" and score >= 1_005_000 or
                      goal == "aj" and best.combo == "FC" and score >= 1_007_000 or
                      goal == "ajc" and best.combo == "AJ" and score >= 1_009_000):
            quick = (1_010_000 - score) / 6_000
    return lamp, text, quick


def _known(value: float | None) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 and isfinite(value)


def plan_plate_roadmap(
    required_charts: Sequence[UnifiedScore], player_scores: Sequence[UnifiedScore], *,
    game: str = "maimai", plate_name: str = "", goal: str = "sss",
    use_fit_diff: bool = True, tier_limit: int = 8,
) -> PlateRoadmapResult:
    """只统计目标集合内的普通谱面，各次游玩的最高分、连击灯、同步灯独立合并。

    优先接近目标的已玩谱面，再按有效定数从低到高清表。非快攻谱面在 14.0
    起视为攻坚；若剩余已知定数全部低于 14 且跨度至少 1.0，最高 0.3 档为
    相对攻坚。未知定数留在稳健档末尾。难度是启发式，不代表达成概率。
    舞萌 FC 需达成率 ≥99.5、AP 需 FC+ 且 ≥100.3、FDX 需 FS+ 才标为快攻；
    中二 FC 需 ≥1,005,000、AJ 需 FC 且 ≥1,007,000、AJC 需 AJ 且 ≥1,009,000。
    分数目标的快攻窗口见 _NUMERIC。缺分不等于 0，已有的灯仍可达标。
    空目标集合的完成率为 0%，不视为清牌。tier_limit 只限制各梯队推荐。
    """
    if game not in _NUMERIC or (goal not in _NUMERIC[game] and goal not in _LAMPS[game]):
        raise ValueError(f"不支持的游戏或目标：{game}/{goal}")
    chu = game == "chunithm"
    catalog = defaultdict(list)
    for row in required_charts:
        if 0 <= row.level_index < 5:
            catalog[_key(row, chu)].append(row)
    best = defaultdict(_Best)
    for row in player_scores:
        key = _key(row, chu)
        if key in catalog:
            best[key].update(row, chu)

    pending = []
    labels = CHU_DIFF_LABELS if chu else MAIMAI_DIFF_LABELS
    for (mid, idx, kind), rows in catalog.items():
        progress = best[(mid, idx, kind)]
        gap = _gap(progress, game, goal)
        if gap is None:
            continue
        lamp, text, quick = gap
        # Duplicate metadata may be incomplete: merge known values deterministically.
        ds = max((r.ds for r in rows if _known(r.ds)), default=0.0)
        fit = max((r.fit_diff for r in rows if _known(r.fit_diff)), default=None)
        effective = fit if use_fit_diff and fit is not None else ds
        item = PlateRoadmapItem(mid, min((r.title for r in rows if r.title), default=f"#{mid}"),
                                idx, min((r.level_label for r in rows if r.level_label), default=labels[idx]),
                                kind, ds, fit, progress.score, lamp, text, "", 0.0)
        pending.append((item, effective, quick))

    constants = [v for _, v, _ in pending if v > 0]
    cutoff = 14.0
    if constants and max(constants) < cutoff and max(constants) - min(constants) >= 1.0:
        cutoff = max(constants) - 0.3
    ordered = []
    for item, effective, quick in pending:
        tier = 0 if quick is not None else (2 if effective >= cutoff else 1)
        # Bands [0,1), [1,2], [2,3) keep effort comparable across all three tiers.
        effort = quick if quick is not None else tier + (effective / (1 + effective) if effective else 1.0)
        ordered.append((replace(item, tier=_TIERS[tier], effort_score=effort), effective or inf))
    ordered.sort(key=lambda p: (p[0].effort_score, p[1], p[0].music_id,
                                p[0].level_index, p[0].chart_type))
    remaining = tuple(item for item, _ in ordered)
    total = len(catalog)
    done = total - len(remaining)
    limit = max(0, tier_limit)
    picks = [tuple(item for item in remaining if item.tier == tier)[:limit] for tier in _TIERS]
    return PlateRoadmapResult(game, plate_name, goal, total, done, len(remaining),
                              100.0 * done / total if total else 0.0, *picks, remaining)


def format_plate_roadmap(result: PlateRoadmapResult, *, per_tier: int = 6) -> str:
    """中文清牌路线；显示条数不改变梯队总数。"""
    game = "CHUNITHM" if result.game == "chunithm" else "舞萌 DX"
    lines = [f"{game} · {result.plate_name or '清牌路线'} · 目标 {result.goal.upper()}",
             f"完成 {result.completed_charts}/{result.total_charts}（{result.completion_rate:.2f}%），"
             f"剩余 {result.remaining_charts} 张谱面。"]
    if not result.total_charts:
        return "\n".join([*lines, "目标谱面集合为空。"])
    if not result.remaining_charts:
        return "\n".join([*lines, "恭喜，目标谱面已全部达成！"])
    for tier, picks in zip(_TIERS, (result.quick_wins, result.steady_picks, result.boss_charts)):
        count = sum(i.tier == tier for i in result.all_remaining)
        lines.append(f"{tier}（{count} 张）")
        shown = picks[:max(0, per_tier)]
        for item in shown:
            chart = " ".join(filter(None, (item.chart_type, item.level_label)))
            lines.append(f"  #{item.music_id} {item.title} [{chart}]：{item.gap_text}")
        if len(shown) < count:
            lines.append(f"  另有 {count - len(shown)} 张未列出")
    return "\n".join(lines)
