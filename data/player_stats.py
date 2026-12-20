"""从已提供的个人最佳成绩统计玩家画像；不查曲库，不把缺失字段当作达成。"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite
from statistics import fmean

from .unified import UnifiedScore, compute_dx_stars

LEVELS = ("12", "12+", "13", "13+", "14", "14+", "15")
_MAI_FC = ("FC", "FC+", "AP", "AP+")
_MAI_FS = ("FS", "FS+", "FDX", "FDX+")
_CHU_FC = ("FC", "AJ", "AJC")
_CHU_GRADES = ("SS+", "SSS", "SSS+")
_ALIAS = {
    "FCP": "FC+", "APP": "AP+", "FSP": "FS+", "FSD": "FDX",
    "FSDP": "FDX+", "FSD+": "FDX+", "FDXP": "FDX+",
    "FULLCOMBO": "FC", "ALLJUSTICE": "AJ", "ALLJUSTICECRITICAL": "AJC",
}


@dataclass(frozen=True, slots=True)
class LevelStats:
    level: str
    played: int
    mean_score: float | None
    sss: int  # ≥SSS；以下 FC、AP/AJ 也包含上位徽章
    sss_plus: int
    fc: int
    perfect: int


@dataclass(frozen=True, slots=True)
class GenreStats:
    genre: str
    played: int
    mean_rating: float
    sss_plus_rate: float  # 0..1


@dataclass(frozen=True, slots=True)
class PlayerStatsSummary:
    game: str
    player_name: str
    rating: float
    played_count: int
    levels: tuple[LevelStats, ...]
    genres: tuple[GenreStats, ...]
    dx_stars: dict[int, int]
    combo_counts: dict[str, int]
    sync_counts: dict[str, int]
    rank_counts: dict[str, int]
    tags: tuple[str, ...]


def _lamp(raw: str) -> str:
    value = (raw or "").strip().upper()
    return _ALIAS.get(value, value)


def _best_lamp(values, order):
    lamps = {_lamp(value) for value in values}
    return next((key for key in reversed(order) if key in lamps), "")


def _level(ds: float, chu: bool) -> str:
    # 按显示等级而非难度（如 MASTER）分组。15+、16 不并入 15。
    base = int(ds)
    plus = ds >= base + (0.5 if chu else 0.6)
    return f"{base}{'+' if plus else ''}"


def _tags(n, top, fc, perfect, theoretical, hard, styles):
    if not n:
        return ()
    hits = []
    for label, yes in (
        ("理论猎手", theoretical / n >= 0.40),
        ("鸟加机器", top / n >= 0.60),
        ("高难攻坚", hard / n >= 0.35),
        ("全连达人", fc / n >= 0.65),
        ("准度大师", perfect / n >= 0.40),
        ("多面手", styles >= 4),
    ):
        if yes:
            hits.append(label)
    if len(hits) < 2:
        hits.append("均衡成长" if styles >= 2 else "专注打磨")
    if len(hits) < 2:
        hits.append("初露锋芒" if n < 10 else "稳步积累")
    return tuple(hits[:4])


def compute_player_stats(
    scores: Sequence[UnifiedScore], *, game: str = "maimai",
    player_name: str = "", rating: float = 0.0,
) -> PlayerStatsSummary:
    """仅统计带对应游戏成绩的普通谱面；同谱面多次上报合并各项最佳纪录。

    七档均值的分母为本档已玩谱面数；精细徽章则按最高档互斥。
    星级只统计有 DX 分和理论满分的记录（缺数据不等于零星）。
    分类按输入单谱 Rating 均值降序，再按 SSS+ 率、样本数、名称破同分。
    未提供 genre/ds 不影响其他可计算项，个人 Rating 由调用方传入。
    """
    if game not in ("maimai", "chunithm"):
        raise ValueError("game 必须是 maimai 或 chunithm")
    chu = game == "chunithm"
    sss_cut, top_cut = (1007500, 1009000) if chu else (100., 100.5)
    groups = defaultdict(list)
    for row in scores:
        value = row.score if chu else row.achievements
        if (not 0 <= row.level_index <= 4 or value is None or not isfinite(value)
                or not 0 <= value <= (1010000 if chu else 101.0)):
            continue
        # DivingFish 和 Lxns 的 SD/standard 同义。ID 和难度相同的 DX/SD 是不同谱。
        kind = "DX" if not chu and (row.type or "").upper() == "DX" else ""
        groups[row.music_id, row.level_index, kind].append((value, row))

    levels = defaultdict(list)
    genres = defaultdict(list)
    stars = dict.fromkeys(range(6), 0) if not chu else {}
    combos = dict.fromkeys(_CHU_FC if chu else _MAI_FC, 0)
    syncs = {} if chu else dict.fromkeys(_MAI_FS, 0)
    grades = dict.fromkeys(_CHU_GRADES, 0) if chu else {}
    totals = Counter()
    for rows in groups.values():
        # 优先使用最高成绩对应的元数据，允许其他记录补充缺失定数/分类。
        rows = sorted(rows, key=lambda vr: vr[0], reverse=True)
        value = rows[0][0]
        entries = [row for _, row in rows]
        ds = next((r.ds for r in entries if r.ds is not None and isfinite(r.ds) and r.ds > 0), 0.)
        genre = next((r.genre.strip() for r in entries if (r.genre or "").strip()), "")
        lamp = _best_lamp((r.full_combo if chu else r.fc for r in entries), combos)
        if chu and value == 1010000:
            lamp = "AJC"
        if lamp:
            combos[lamp] += 1
        theoretical = lamp == "AJC" if chu else value == 101.0 or any(
            r.max_dx_score > 0 and r.dx_score == r.max_dx_score for r in entries
        )
        if chu:
            grade = "SSS+" if value >= top_cut else "SSS" if value >= sss_cut else "SS+" if value >= 1005000 else ""
            if grade:
                grades[grade] += 1
        else:
            sync = _best_lamp((r.fs for r in entries), syncs)
            if sync:
                syncs[sync] += 1
            measured = [compute_dx_stars(r.dx_score, r.max_dx_score) for r in entries
                        if r.dx_score is not None and r.max_dx_score > 0 and 0 <= r.dx_score <= r.max_dx_score]
            if measured:
                stars[max(measured)] += 1
        top = value >= top_cut
        perfect = lamp in ("AP", "AP+", "AJ", "AJC")
        level = _level(ds, chu)
        if level in LEVELS:
            levels[level].append((value, value >= sss_cut, top, bool(lamp), perfect))
        if genre:
            genres[genre].append((max((r.rating for r in entries if isfinite(r.rating)), default=0.), top))
        totals.update(top=int(top), fc=int(bool(lamp)), perfect=int(perfect),
                      theoretical=int(theoretical), hard=int(ds >= 14))

    by_level = tuple(
        LevelStats(k, len(rows), fmean(row[0] for row in rows) if rows else None,
                   *(sum(row[i] for row in rows) for i in range(1, 5)))
        for k in LEVELS for rows in [levels[k]]
    )
    by_genre = [GenreStats(k, len(rows), fmean(r[0] for r in rows), fmean(r[1] for r in rows))
                for k, rows in genres.items()]
    by_genre.sort(key=lambda g: (-g.mean_rating, -g.sss_plus_rate, -g.played, g.genre))
    return PlayerStatsSummary(game, player_name, rating, len(groups), by_level, tuple(by_genre[:6]),
                              stars, combos, syncs, grades, _tags(len(groups), totals["top"],
                              totals["fc"], totals["perfect"], totals["theoretical"], totals["hard"], len(genres)))


def format_player_stats(summary: PlayerStatsSummary) -> str:
    """命令、终端可直接使用的纯文本回退。"""
    chu = summary.game == "chunithm"
    name = "CHUNITHM" if chu else "maimai DX"
    rating = f"{summary.rating:.2f}" if chu else f"{summary.rating:g}"
    lines = [f"{summary.player_name or '玩家'} · {name} 玩家画像",
             f"Rating {rating} · 已玩 {summary.played_count} 张谱面"]
    if not summary.played_count:
        return "\n".join([*lines, "暂无游玩成绩"])
    lines += ["风格：" + " / ".join(summary.tags), "高难熟练度（SSS、FC 含上位）"]
    for r in summary.levels:
        if r.played:
            avg = f"{r.mean_score:,.0f}" if chu else f"{r.mean_score:.4f}%"
            lines.append(f"{r.level}：{r.played} 谱 · 均值 {avg} · SSS {r.sss} / SSS+ {r.sss_plus}"
                         f" / FC {r.fc} / {'AJ' if chu else 'AP'} {r.perfect}")
    if summary.genres:
        lines.append("分类擅长度（平均 Rating · 鸟加率）")
        lines.extend(f"{r.genre}：{r.mean_rating:.2f} · {r.sss_plus_rate:.1%}（{r.played} 谱）"
                     for r in summary.genres)
    for label, dist in (("全连", summary.combo_counts), ("同步", summary.sync_counts),
                        ("评级", summary.rank_counts), ("DX 星级（已知）", summary.dx_stars)):
        if dist:
            lines.append(label + "：" + " / ".join(f"{k}{'★' if isinstance(k, int) else ''} {v}"
                                                  for k, v in dist.items()))
    return "\n".join(lines)
