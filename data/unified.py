"""统一成绩模型：把 DivingFish / Lxns / CHUNITHM 的成绩映射为统一结构。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..core.utils import MAIMAI_DIFF_LABELS, df_id_to_lxns, lxns_id_to_df

# CHUNITHM 难度标签（索引 0..5）
CHU_DIFF_LABELS = ["BASIC", "ADVANCED", "EXPERT", "MASTER", "ULTIMA", "WORLD'S END"]

CHU_RANK_THRESHOLDS = [
    (1009000, "SSS+"), (1007500, "SSS"), (1005000, "SS+"), (1000000, "SS"),
    (990000, "S+"), (975000, "S"), (950000, "AAA"), (925000, "AA"),
    (900000, "A"), (800000, "BBB"), (700000, "BB"), (600000, "B"),
    (500000, "C"), (0, "D"),
]

CHU_CLEAR_LABELS = {
    "catastrophy": "CATASTROPHY", "absolute": "ABSOLUTE", "brave": "BRAVE",
    "hard": "HARD", "clear": "CLEAR", "failed": "FAILED",
}

CHU_FC_LABELS = {
    "alljusticecritical": "AJC", "alljustice": "AJ", "fullcombo": "FC",
}

CHU_CHAIN_LABELS = {
    "fullchain": "铂FC", "fullchain2": "金FC",
}


def chu_rank_label(score: int) -> str:
    for threshold, label in CHU_RANK_THRESHOLDS:
        if score >= threshold:
            return label
    return "D"


def chu_rating(level_value: float, score: int) -> float:
    """计算 CHUNITHM 单曲 Rating（CHUNITHM NEW+ 现行标准，街机截断至两位小数）。"""
    if score >= 1009000:
        rating = level_value + 2.15
    elif score >= 1007500:
        rating = level_value + 2.0 + (score - 1007500) / 10000
    elif score >= 1005000:
        rating = level_value + 1.5 + (score - 1005000) / 5000
    elif score >= 1000000:
        rating = level_value + 1.0 + (score - 1000000) / 10000
    elif score >= 975000:
        rating = level_value + (score - 975000) / 25000
    elif score >= 925000:
        rating = level_value - 3.0 + (score - 925000) / 50000 * 3.0
    elif score >= 900000:
        rating = level_value - 5.0 + (score - 900000) / 25000 * 2.0
    elif score >= 800000:
        half = (level_value - 5.0) / 2
        rating = half + (score - 800000) / 100000 * half
    elif score >= 500000:
        rating = (score - 500000) / 300000 * ((level_value - 5.0) / 2)
    else:
        rating = 0.0

    # 街机游戏中 Rating 计算截断保留到小数点后两位
    return max(0.0, int(rating * 100 + 1e-9) / 100.0)


__all__ = [
    "MAIMAI_DIFF_LABELS",
    "CHU_DIFF_LABELS",
    "CHU_RANK_THRESHOLDS",
    "CHU_CLEAR_LABELS",
    "CHU_FC_LABELS",
    "CHU_CHAIN_LABELS",
    "chu_rank_label",
    "chu_rating",
    "UnifiedScore",
    "compute_dx_stars",
    "compute_mai_b40_ra",
    "bump_mai_ideal_achievement",
    "bump_chu_ideal_score",
    "lxns_id_to_df",
    "df_id_to_lxns",
    "from_divingfish_chart",
    "from_lxns_maimai",
    "from_chunithm",
]


def compute_dx_stars(dx_score: int | None, max_dx_score: int) -> int:
    """根据个人 DX 分数与理论满分（总物量 × 3）计算 0~5 颗 DX 星数。"""
    if not dx_score or dx_score <= 0 or max_dx_score <= 0:
        return 0
    ratio = dx_score / max_dx_score
    if ratio >= 0.97:
        return 5
    if ratio >= 0.95:
        return 4
    if ratio >= 0.93:
        return 3
    if ratio >= 0.90:
        return 2
    if ratio >= 0.85:
        return 1
    return 0


@dataclass
class UnifiedScore:
    """跨查分器的统一单曲成绩。"""

    music_id: int
    title: str
    level_index: int
    level_label: str = ""
    ds: float | None = None
    rating: float = 0.0
    type: str = ""  # maimai: dx / std；CHUNITHM 无意义

    # --- maimai 字段 ---
    achievements: float | None = None
    dx_score: int | None = None
    max_dx_score: int = 0
    rate: str = ""   # 评级标签（SSS+ 等）
    fc: str = ""     # FC 标签（FC / FC+ / AP / AP+ / FDX / FDX+）
    fs: str = ""     # FS 标签（FS / FS+ / SYNC）

    # --- CHUNITHM 字段 ---
    score: int | None = None
    clear: str = ""
    full_combo: str = ""
    full_chain: str = ""
    genre: str = ""
    version: str = ""
    charter: str = ""
    fit_diff: float | None = None
    is_new: bool = False
    upload_time: str = ""


def _maimai_level_label(level_index: int) -> str:
    if 0 <= level_index < len(MAIMAI_DIFF_LABELS):
        return MAIMAI_DIFF_LABELS[level_index]
    return "?"


def _chu_level_label(level_index: int) -> str:
    if 0 <= level_index < len(CHU_DIFF_LABELS):
        return CHU_DIFF_LABELS[level_index]
    return "?"


def from_divingfish_chart(c: Any, *, ds: float | None = None) -> UnifiedScore:
    """DivingFish ``ChartInfo`` → ``UnifiedScore``。"""
    return UnifiedScore(
        music_id=int(c.song_id),
        title=c.title,
        level_index=c.level_index,
        level_label=_maimai_level_label(c.level_index),
        ds=ds if ds is not None else (c.ds or None),
        rating=float(getattr(c, "ra", 0) or 0),
        type=getattr(c, "type", ""),
        achievements=float(c.achievements),
        dx_score=int(getattr(c, "dxScore", 0) or 0),
        rate=getattr(c, "rate", "") or "",
        fc=getattr(c, "fc", "") or "",
        fs=getattr(c, "fs", "") or "",
    )


def from_lxns_maimai(s: dict, *, ds: float | None = None) -> UnifiedScore:
    """Lxns maimai bests 条目（dict）→ ``UnifiedScore``。"""
    lxns_id = int(s.get("id", 0))
    song_type = s.get("type", "dx")
    df_id = lxns_id_to_df(lxns_id, song_type=song_type)
    level_index = int(s.get("level_index", 3))
    return UnifiedScore(
        music_id=df_id,
        title=s.get("song_name", ""),
        level_index=level_index,
        level_label=_maimai_level_label(level_index),
        ds=ds,
        rating=float(s.get("dx_rating") or s.get("rating") or 0),
        type=song_type,
        achievements=float(s.get("achievements", 0) or 0),
        dx_score=int(s.get("dx_score", 0) or 0),
        rate=s.get("rate", "") or "",
        fc=s.get("fc", "") or "",
        fs=s.get("fs", "") or "",
    )


def from_chunithm(s: dict, *, ds: float | None = None) -> UnifiedScore:
    """Lxns CHUNITHM bests 条目（dict）→ ``UnifiedScore``。"""
    level_index = int(s.get("level_index", 3))
    return UnifiedScore(
        music_id=int(s.get("id", 0)),
        title=s.get("song_name", ""),
        level_index=level_index,
        level_label=_chu_level_label(level_index),
        ds=ds,
        rating=float(s.get("rating", 0) or 0),
        score=int(s.get("score", 0) or 0),
        clear=s.get("clear", "") or "",
        full_combo=s.get("full_combo", "") or "",
        full_chain=s.get("full_chain", "") or "",
    )


def compute_mai_b40_ra(ds: float, achievements: float) -> int:
    coefficients = (
        (100.5, 14),
        (100, 13.5),
        (99.5, 13.2),
        (99, 13),
        (98, 12.7),
        (97, 12.5),
        (94, 10.5),
        (90, 9.5),
        (80, 8.5),
        (75, 7.5),
        (70, 7),
        (60, 6),
        (50, 5),
        (0, 0),
    )
    factor = next((f for a, f in coefficients if achievements >= a), 0)
    return int(ds * min(100.5, achievements) * factor / 100 + 1e-9)


def bump_mai_ideal_achievement(ach: float) -> float:
    return next((x for x in (80.0, 90.0, 94.0, 97.0, 98.0, 99.0, 99.5, 100.0, 100.5) if x > ach), 100.5)


def bump_chu_ideal_score(score: int) -> int:
    return next(
        (x for x in (975000, 990000, 1000000, 1005000, 1007500, 1009000, 1010000) if x > score), 1010000
    )
