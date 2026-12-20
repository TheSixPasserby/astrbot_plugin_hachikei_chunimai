"""按双方实际游玩的共同谱面比较成绩，不用零分填补未游玩谱面。"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from math import isfinite
from statistics import fmean

from .unified import CHU_DIFF_LABELS, CHU_FC_LABELS, MAIMAI_DIFF_LABELS, UnifiedScore

_LEVELS = ("12", "12+", "13", "13+", "14", "14+", "15")
_EPS = 1e-9
_LAMPS = {"FCP": "FC+", "APP": "AP+", **{k.upper(): v for k, v in CHU_FC_LABELS.items()}}
_LAMP_RANK = {"FC": 1, "FC+": 2, "AP": 3, "AJ": 3, "AP+": 4, "AJC": 4}


@dataclass(frozen=True, slots=True)
class ChartDuel:
    music_id: int
    title: str
    level_index: int
    level_label: str
    chart_type: str
    ds: float | None
    left_score: float | int
    right_score: float | int
    delta: float | int
    left_lamp: str
    right_lamp: str


@dataclass(frozen=True, slots=True)
class LevelDuelSummary:
    level: str
    common_count: int
    left_wins: int
    draws: int
    right_wins: int
    mean_delta: float


@dataclass(frozen=True, slots=True)
class PlayerCompareResult:
    game: str
    left_name: str
    right_name: str
    left_rating: float
    right_rating: float
    rating_delta: float
    left_played: int
    right_played: int
    common_count: int
    left_wins: int
    draws: int
    right_wins: int
    win_rate: float
    mean_delta: float
    level_duels: tuple[LevelDuelSummary, ...]
    biggest_wins: tuple[ChartDuel, ...]
    biggest_losses: tuple[ChartDuel, ...]


def _best(rows: Iterable[UnifiedScore], chu: bool):
    """每谱保留最高实得分及该次连击灯，分数相同时优先更高的灯。"""
    best = {}
    constants = {}
    for r in rows:
        value = r.score if chu else r.achievements
        if (not 0 <= r.level_index < 5 or value is None or isinstance(value, bool)
                or not 0 <= value <= (1_010_000 if chu else 101.0)):
            continue
        if chu and int(value) != value:
            continue
        kind = "" if chu else (r.type or "SD").strip().upper()
        if not chu and kind in ("", "STD", "STANDARD"):
            kind = "SD"
        key = r.music_id, r.level_index, kind
        if r.ds is not None and isfinite(r.ds) and r.ds > 0:
            constants[key] = max(constants.get(key, 0.0), r.ds)
        lamp = (r.full_combo if chu else r.fc) or ""
        lamp = _LAMPS.get(lamp.strip().upper(), lamp.strip().upper())
        if chu and value == 1_010_000:
            lamp = "AJC"
        # 末尾元数据用于确定性破同分，不受输入顺序影响。
        entry = (int(value) if chu else value, _LAMP_RANK.get(lamp, 0),
                 lamp, r.title or "", r.level_label or "")
        if key not in best or entry > best[key]:
            best[key] = entry
    return best, constants


def _summary(label: str, charts: list[ChartDuel]) -> LevelDuelSummary:
    wins = sum(c.delta > _EPS for c in charts)
    losses = sum(c.delta < -_EPS for c in charts)
    return LevelDuelSummary(label, len(charts), wins, len(charts) - wins - losses, losses,
                            fmean(c.delta for c in charts) if charts else 0.0)


def compare_players(left_scores: Iterable[UnifiedScore], right_scores: Iterable[UnifiedScore], *,
                    game: str = "maimai", left_name: str = "", right_name: str = "",
                    left_rating: float = 0.0, right_rating: float = 0.0,
                    top_n: int = 5) -> PlayerCompareResult:
    """左胜率 = 左胜数 / 共同谱数（含平局）；所有差值均为左减右。

    比较各自去重后的交集，灯不打破平局。舞萌按百分数的十进制值判断 1e-9
    容差，避免二进制减法将边界本身错判为胜负。未知定数仍参与总成绩比较。
    分档沿用玩家画像的口径：舞萌 .6、中二 .5 起为 +，15+ 不计入 15。
    若两方提供不同定数，取较大已知值，交换玩家不改变分档。
    """
    if game not in ("maimai", "chunithm"):
        raise ValueError("game 必须是 maimai 或 chunithm")
    chu = game == "chunithm"
    left, lds = _best(left_scores, chu)
    right, rds = _best(right_scores, chu)
    grouped: dict[str, list[ChartDuel]] = {k: [] for k in _LEVELS}
    charts = []
    for key in sorted(left.keys() & right.keys()):
        song, idx, kind = key
        a, _, lamp_a, title_a, label_a = left[key]
        b, _, lamp_b, title_b, label_b = right[key]
        delta = a - b if chu else float(Decimal(str(a)) - Decimal(str(b)))
        ds = max(lds.get(key, 0.0), rds.get(key, 0.0)) or None
        duel = ChartDuel(song, title_a or title_b or f"#{song}", idx,
                         label_a or label_b or (CHU_DIFF_LABELS if chu else MAIMAI_DIFF_LABELS)[idx],
                         kind, ds, a, b, delta, lamp_a, lamp_b)
        charts.append(duel)
        if ds is not None:
            n = int(ds)
            level = str(n) + ("+" if ds >= n + (0.5 if chu else 0.6) else "")
            if level in grouped:
                grouped[level].append(duel)
    total = _summary("", charts)
    limit = max(0, min(5, top_n))
    # 相同分差维持既定的 (ID, 难度, 类型) 顺序。
    wins = sorted((d for d in charts if d.delta > _EPS), key=lambda d: -d.delta)
    losses = sorted((d for d in charts if d.delta < -_EPS), key=lambda d: d.delta)
    return PlayerCompareResult(game, left_name, right_name, left_rating, right_rating,
                               left_rating - right_rating, len(left), len(right), len(charts),
                               total.left_wins, total.draws, total.right_wins,
                               total.left_wins / len(charts) if charts else 0.0, total.mean_delta,
                               tuple(_summary(k, v) for k, v in grouped.items()),
                               tuple(wins[:limit]), tuple(losses[:limit]))


def format_player_compare(result: PlayerCompareResult) -> str:
    """无图片时可直接发送的中文战报；舞萌分差单位为百分点。"""
    r = result
    chu = r.game == "chunithm"
    names = f"{r.left_name or '左方'} vs {r.right_name or '右方'}"
    unit = "分" if chu else "个百分点"

    def delta(value):
        return (f"{value:+,.2f}" if chu else f"{value:+.4f}") + unit

    def score(value):
        return f"{value:,d}" if chu else f"{value:.4f}%"

    lines = [f"{'CHUNITHM' if chu else 'maimai DX'} PK 战报 · {names}",
             f"Rating {r.left_rating:g} vs {r.right_rating:g}（左减右 {r.rating_delta:+g}）",
             f"已玩：左 {r.left_played} / 右 {r.right_played} · 共同 {r.common_count} 谱"]
    if not r.common_count:
        return "\n".join([*lines, "暂无共同谱面，无法比较成绩。"])
    lines += [f"左胜 {r.left_wins} · 平 {r.draws} · 右胜 {r.right_wins}；"
              f"左胜率 {r.win_rate:.1%}（含平局），平均分差 {delta(r.mean_delta)}",
              "各等级交锋（共同谱 / 左胜·平·右胜 / 平均分差）："]
    for level in r.level_duels:
        lines.append(f"{level.level}：{level.common_count} / {level.left_wins}·"
                     f"{level.draws}·{level.right_wins} / " +
                     (delta(level.mean_delta) if level.common_count else "—"))
    for label, rows in (("最大优势曲", r.biggest_wins), ("复仇名单", r.biggest_losses)):
        lines.append(label + ("：" if rows else "：暂无"))
        for i, c in enumerate(rows, 1):
            meta = " ".join(filter(None, (c.chart_type, c.level_label)))
            lines.append(f"{i}. {c.title} #{c.music_id} [{meta}]：{score(c.left_score)}"
                         f" {c.left_lamp} vs {score(c.right_score)} {c.right_lamp}（{delta(c.delta)}）")
    return "\n".join(lines)
