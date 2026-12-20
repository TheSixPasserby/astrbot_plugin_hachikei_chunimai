"""CHUNITHM Over Power: pure chart arithmetic and catalog-scoped leaderboards."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from math import fsum, isfinite

from .unified import CHU_DIFF_LABELS, UnifiedScore, chu_rating


_SSS = 1_007_500
_AJC = 1_010_000
_LAMPS = {"fc": 1, "fullcombo": 1, "aj": 2, "alljustice": 2,
          "ajc": 3, "alljusticecritical": 3}
_LABELS = ("", "FC", "AJ", "AJC")
_BONUSES = (0.0, 0.5, 1.0, 1.25)


def _constant(value: float | None) -> float:
    try:
        ds = float(value) if value is not None and not isinstance(value, bool) else 0.0
    except (TypeError, ValueError, OverflowError):
        return 0.0
    # chu_rating multiplies by 100 before truncating.
    return ds if ds > 0 and isfinite(ds * 100) else 0.0


def _lamp_rank(label: str) -> int:
    key = "".join(c for c in (label or "").casefold() if c.isalnum())
    return _LAMPS.get(key, 0)


def _lamp(score: int, full_combo: str, clear: str) -> int:
    return 3 if score == _AJC else max(_lamp_rank(full_combo), _lamp_rank(clear))


def _valid_score(score: int | None) -> bool:
    return isinstance(score, int) and not isinstance(score, bool) and 0 <= score <= _AJC


def compute_chu_max_op(ds: float) -> float:
    """单谱面理论值：AJC = (定数 + 3) × 5；无效定数不计入。"""
    ds = _constant(ds)
    return round((ds + 3.0) * 5, 4) if ds else 0.0


def compute_chu_op(ds: float, score: int, full_combo: str = "", clear: str = "") -> float:
    """SSS 以下沿用两位截断的单曲 Rating；SSS 起每分增加 0.0015 OP。

    两个字段中的连击灯只取最高档，普通通关灯不加成；满分自动视为 AJC。
    无效定数、缺失或超出 [0, 1_010_000] 的分数返回零。
    """
    ds = _constant(ds)
    if not ds or not _valid_score(score):
        return 0.0
    base = (ds * 5 + 10.0 + (score - _SSS) * 0.0015
            if score >= _SSS else chu_rating(ds, score) * 5)
    return min(compute_chu_max_op(ds), round(base + _BONUSES[_lamp(score, full_combo, clear)], 4))


@dataclass(frozen=True)
class ChuOPEntry:
    music_id: int
    title: str
    level_index: int
    level_label: str
    ds: float
    score: int
    full_combo: str  # Normalized FC / AJ / AJC, or "".
    current_op: float
    max_op: float
    potential_gain: float  # This chart's headroom, not necessarily a net song-level gain.
    op_ratio: float  # 0..1


@dataclass(frozen=True)
class ChuOPReport:
    total_op: float
    max_total_op: float
    op_percent: float  # 0..100
    played_count: int
    catalog_count: int
    top_entries: tuple[ChuOPEntry, ...]
    potential_entries: tuple[ChuOPEntry, ...]


def _constants(rows: Iterable[UnifiedScore]) -> dict[tuple[int, int], float]:
    result: dict[tuple[int, int], float] = {}
    for row in rows:
        if 0 <= row.level_index < 5 and (ds := _constant(row.ds)):
            key = (row.music_id, row.level_index)
            result[key] = max(ds, result.get(key, 0.0))
    return result


def analyze_chu_op(
    scores: Iterable[UnifiedScore],
    catalog: Iterable[UnifiedScore] | None = None,
    *,
    per_song_best: bool = True,
    top_n: int = 10,
) -> ChuOPReport:
    """统计给定范围内的 OP；未传全曲库时，百分比只代表输入覆盖的范围。

    catalog 只提供谱面信息（其分数不计入玩家成绩），其定数优先于旧成绩。
    玩家有正分或明确 FAILED 的零分才算已玩；上游把缺失分数也映射成裸零。
    同谱多次只保留 OP 最高的一条，不拼接成绩。
    默认按曲统计：当前值取最高实得 OP，理论值独立取最高谱面上限；关闭后按谱面。
    两种计数与分母均使用所选口径。榜单截断不影响总计。

    补分榜按已玩谱面的理论缺口排序，不是难度预测。按曲时排除即使打满
    也不能提升本曲 OP 的谱面，每曲只推荐一次；缺口不等同于全局净增。
    """
    records = tuple(scores)
    constants = _constants(records)
    if catalog is not None:
        constants.update(_constants(catalog))

    def group(key: tuple[int, int]) -> int | tuple[int, int]:
        return key[0] if per_song_best else key

    ceilings: dict[int | tuple[int, int], float] = {}
    for key, ds in constants.items():
        g = group(key)
        ceilings[g] = max(ceilings.get(g, 0.0), compute_chu_max_op(ds))

    best: dict[tuple[int, int], ChuOPEntry] = {}
    for row in records:
        key = (row.music_id, row.level_index)
        ds = constants.get(key)
        score = row.score
        if ds is None or score is None or not _valid_score(score):
            continue
        if score == 0 and (row.clear or "").strip().casefold() != "failed":
            continue
        op = compute_chu_op(ds, score, row.full_combo, row.clear)
        cap = compute_chu_max_op(ds)
        entry = ChuOPEntry(row.music_id, row.title, row.level_index,
                           row.level_label or CHU_DIFF_LABELS[row.level_index],
                           ds, score, _LABELS[_lamp(score, row.full_combo, row.clear)],
                           op, cap, round(cap - op, 4), op / cap)
        old = best.get(key)
        # Stable even if providers deliver tied records in a different order.
        if old is None or (op, score, entry.full_combo, entry.title, entry.level_label) > (
                old.current_op, old.score, old.full_combo, old.title, old.level_label):
            best[key] = entry

    by_op = sorted(best.values(), key=lambda e: (-e.current_op, -e.score, e.music_id, e.level_index))
    winners: dict[int | tuple[int, int], ChuOPEntry] = {}
    for entry in by_op:
        winners.setdefault(group((entry.music_id, entry.level_index)), entry)

    n = max(0, top_n)
    potential: list[ChuOPEntry] = []
    seen: set[int | tuple[int, int]] = set()
    for entry in sorted(best.values(), key=lambda e: (-e.potential_gain, -e.max_op, e.music_id, e.level_index)):
        if len(potential) >= n:
            break
        g = group((entry.music_id, entry.level_index))
        if g not in seen and entry.max_op > winners[g].current_op:
            potential.append(entry)
            seen.add(g)

    total = round(fsum(e.current_op for e in winners.values()), 4)
    maximum = round(fsum(ceilings.values()), 4)
    return ChuOPReport(total, maximum, round(total / maximum * 100, 4) if maximum else 0.0,
                       len(winners), len(ceilings), tuple(winners.values())[:n], tuple(potential))


def format_chu_op_summary(report: ChuOPReport, player_name: str = "") -> str:
    """面向聊天或命令行的中文摘要。"""
    def number(value: float) -> str:
        return f"{value:.4f}".rstrip("0").rstrip(".")

    def chart(entry: ChuOPEntry) -> str:
        return f"{entry.title or ('ID ' + str(entry.music_id))} [{entry.level_label}]"

    heading = f"{player_name} 的 " if player_name else ""
    lines = [f"{heading}CHUNITHM Over Power",
             f"总 OP：{number(report.total_op)} / {number(report.max_total_op)}"
             f"（{report.op_percent:.2f}%）",
             f"已玩 / 收录：{report.played_count} / {report.catalog_count}"]
    if report.top_entries:
        lines.append("最高 OP：")
        lines.extend(f"{i}. {chart(e)}　{number(e.current_op)} OP"
                     for i, e in enumerate(report.top_entries, 1))
    if report.potential_entries:
        lines.append("已玩补分榜（谱面距满 OP，非全局净增）：")
        lines.extend(f"{i}. {chart(e)}　+{number(e.potential_gain)} OP"
                     for i, e in enumerate(report.potential_entries, 1))
    if not report.played_count:
        lines.append("暂无有效游玩成绩。")
    return "\n".join(lines)
