"""Best 分池诊断；仅分析输入成绩，不联网、不预测替换后实际增益。"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import isfinite
from statistics import fmean

from .unified import CHU_DIFF_LABELS, MAIMAI_DIFF_LABELS, UnifiedScore, chu_rating

_POOLS = {"b50": (("B35", 35), ("B15", 15)), "o30": (("O30", 30),),
          "chub50": (("B30", 30), ("N20", 20))}


@dataclass(frozen=True, slots=True)
class PoolMetrics:
    name: str
    count: int
    total_rating: float
    mean_rating: float
    min_rating: float
    max_rating: float
    spread: float
    mean_ds: float
    mean_fit_ds: float | None
    sss_plus_count: int
    ap_count: int


@dataclass(frozen=True, slots=True)
class AnalyzedChart:
    pool: str
    music_id: int
    title: str
    level_index: int
    level_label: str
    chart_type: str
    ds: float
    fit_diff: float | None
    fit_delta: float
    score: float | int | None
    rating: float


@dataclass(frozen=True, slots=True)
class BestAnalysisResult:
    game: str
    mode: str
    player_name: str
    total_rating: float
    pools: tuple[PoolMetrics, ...]
    diff_distribution: dict[str, int]
    mean_fit_delta: float | None
    easiest_boosters: tuple[AnalyzedChart, ...]
    hardest_flexes: tuple[AnalyzedChart, ...]
    drop_candidates: tuple[AnalyzedChart, ...]
    tags: tuple[str, ...]
    summary_comment: str


def _positive(value: float | None) -> float:
    return float(value) if value is not None and isfinite(value) and value > 0 else 0.0


def _select(rows: Sequence[UnifiedScore], pool: str, limit: int, chu: bool):
    labels = CHU_DIFF_LABELS if chu else MAIMAI_DIFF_LABELS
    found: dict[tuple[int, int, str], tuple[AnalyzedChart, bool, bool]] = {}
    for row in rows:
        if not (0 <= row.level_index < 5):
            continue
        ds = _positive(row.ds)
        fit = _positive(row.fit_diff) or None
        score = row.score if chu else row.achievements
        ceiling = 1010000 if chu else 101.0
        if score is not None and (not isfinite(score) or not 0 <= score <= ceiling):
            score = None
        rating = _positive(row.rating)
        if chu and not rating and ds and score is not None:
            rating = chu_rating(ds, int(score))
        raw_type = (row.type or "").strip().upper()
        kind = "" if chu or not raw_type else "SD" if raw_type in {"STANDARD", "STD", "SD"} else raw_type
        rank = (row.rate or "").strip().upper()
        lamp = ((row.full_combo if chu else row.fc) or "").strip().upper()
        sss_plus = (
            score >= (1009000 if chu else 100.5) if score is not None
            else not chu and rank in {"SSSP", "SSS+"}
        )
        ap = (lamp in {"AJ", "AJC", "ALLJUSTICE", "ALLJUSTICECRITICAL"} or score == 1010000
              if chu else lamp in {"AP", "AP+", "APP"})
        chart = AnalyzedChart(
            pool, row.music_id, row.title, row.level_index, row.level_label or labels[row.level_index],
            kind, ds, fit, round(ds - fit, 10) if fit is not None and ds else 0., score, rating,
        )
        key = (chart.music_id, chart.level_index, kind)
        old = found.get(key)
        if old is None:
            found[key] = chart, sss_plus, ap
        else:
            best = max((old[0], chart), key=lambda c: (c.rating, c.score if c.score is not None else -1,
                                                        bool(c.ds), c.fit_diff is not None, c.title))
            found[key] = best, (sss_plus if best is chart else old[1]), ap or old[2]
    return sorted(found.values(), key=lambda t: (-t[0].rating,
                  -(t[0].score if t[0].score is not None else -1), _key(t[0])))[:limit]


def _key(c: AnalyzedChart):
    return c.pool, c.music_id, c.level_index, c.chart_type


def _fit_pairs(charts):
    return [c for c in charts if c.ds > 0 and c.fit_diff is not None]


def _metrics(name, rows):
    charts = [row[0] for row in rows]
    ratings = [c.rating for c in charts]
    low, high = min(ratings, default=0.), max(ratings, default=0.)
    constants = [c.ds for c in charts if c.ds > 0]
    fitted = [c.fit_diff for c in charts if c.fit_diff is not None]
    return PoolMetrics(name, len(charts), sum(ratings, 0.), fmean(ratings) if ratings else 0.,
                       low, high, round(high - low, 10), fmean(constants) if constants else 0.,
                       fmean(fitted) if fitted else None,
                       sum(row[1] for row in rows), sum(row[2] for row in rows))


def _pool_diagnosis(metrics: Sequence[PoolMetrics], limits: Sequence[tuple[str, int]]) -> tuple[str, str]:
    """先看槽位覆盖，再对有足够样本的池比较单曲均值；不同池不比较合计。"""
    if len(metrics) != 2:
        return "", ""
    old, new = metrics
    coverage = [p.count / cap for p, (_, cap) in zip(metrics, limits)]
    if max(coverage) >= .50 and abs(coverage[0] - coverage[1]) >= .30:
        which, low = ("旧", old) if coverage[0] < coverage[1] else ("新", new)
        return f"{which}池待补位", f"{low.name} 已占槽位明显较少，可优先补齐。"
    if min(old.count, new.count) < 5 or min(coverage) < .40:
        return "", ""
    scale = max(old.mean_rating, new.mean_rating)
    if not scale:
        return "", ""
    diff = new.mean_rating - old.mean_rating
    if abs(diff) / scale < .05:
        return "新旧池均衡", f"{old.name} 与 {new.name} 的单曲均值相近。"
    direction = "高" if diff > 0 else "低"
    return ("新池拉分" if diff > 0 else "新池待加强",
            f"{new.name} 单曲均值比 {old.name} {direction} {abs(diff):.2f}。")


def analyze_best_pool(
    pools: Mapping[str, Sequence[UnifiedScore]], *, game: str = "maimai",
    mode: str = "b50", player_name: str = "", total_rating: float | None = None,
) -> BestAnalysisResult:
    """分池按成绩择优、谱面去重、限制名额；地板为已入池最低单曲 Rating。

    MAI 合计入池 Rating，CHU 以固定 30/50 名额求平均（空位计零）。
    定数和拟合均值跳过缺值；拟合差只来自同一谱面的成对数值。
    推荐是按已入池成绩排序的线索，不代表存在可替换谱面或实际推分难度。
    """
    if game not in ("maimai", "chunithm"):
        raise ValueError("game 必须是 maimai 或 chunithm")
    mode = mode.strip().lower()
    chu = game == "chunithm"
    if chu and mode == "b50":
        mode = "chub50"
    if mode not in (("o30", "chub50") if chu else ("b50",)):
        raise ValueError("该游戏不支持此分析模式")
    incoming = {name.strip().upper(): rows for name, rows in pools.items()}
    metrics, charts = [], []
    for name, limit in _POOLS[mode]:
        selected = _select(incoming.get(name, ()), name, limit, chu)
        metrics.append(_metrics(name, selected))
        charts.extend(row[0] for row in selected)
    aggregate = sum((p.total_rating for p in metrics), 0.)
    if total_rating is None:
        total_rating = (round(aggregate / sum(limit for _, limit in _POOLS[mode]), 2)
                        if chu else aggregate)
    elif not isfinite(total_rating):
        raise ValueError("total_rating 必须是有限数值")
    labels = CHU_DIFF_LABELS if chu else MAIMAI_DIFF_LABELS
    distribution = dict(Counter(labels[c.level_index] for c in charts))
    distribution = {name: distribution[name] for name in labels if name in distribution}
    paired = _fit_pairs(charts)
    mean_fit = fmean(c.fit_delta for c in paired) if paired else None
    water = tuple(sorted((c for c in paired if c.fit_delta > 0), key=lambda c: (-c.fit_delta, -c.rating, _key(c)))[:5])
    flex = tuple(sorted((c for c in paired if c.fit_delta < 0), key=lambda c: (c.fit_delta, -c.rating, _key(c)))[:5])
    if chu and mean_fit is None:
        flex = tuple(sorted((c for c in charts if c.ds > 0), key=lambda c: (-c.ds, -c.rating, _key(c)))[:5])
    drops = tuple(sorted(charts, key=lambda c: (c.rating, _key(c)))[:5])

    tags = []
    if charts:
        n = len(charts)
        diagnosis_tag, diagnosis = _pool_diagnosis(metrics, _POOLS[mode])
        if diagnosis_tag:
            tags.append(diagnosis_tag)
        if len(paired) >= 3:
            if sum(c.fit_delta <= -.1 for c in paired) * 2 > len(paired):
                tags.append("偏难谱偏多")
            elif sum(c.fit_delta >= .1 for c in paired) * 2 > len(paired):
                tags.append("拟合兑现")
        if sum(p.sss_plus_count for p in metrics) / n >= .65:
            tags.append("鸟加稳定")
        if sum(p.ap_count for p in metrics) / n >= .35:
            tags.append("准度见长")
        if sum(c.ds >= 14 for c in charts) / n >= .40:
            tags.append("高难主力")
        if len(tags) < 2:
            tags.append("分池样本不足" if any(p.count < cap for p, (_, cap) in zip(metrics, _POOLS[mode])) else "分池已满")
        if len(tags) < 2:
            tags.append("单池观察" if len(metrics) == 1 else "双池可比较")
        focus = (f"优先检查 {drops[0].pool} 的最低分 {drops[0].rating:g}" if not diagnosis
                 else diagnosis.rstrip("。"))
        comment = f"已分析 {n} 张入池谱面，{focus}。"
        if paired:
            comment += f"有 {len(paired)} 张可比较定数与拟合；仅据拟合差排序。"
        else:
            comment += "无可用拟合数据，不判断谱面偏水或偏难。"
    else:
        comment = "暂无入池成绩，无法判断分池强弱。"

    return BestAnalysisResult(game, mode, player_name, total_rating, tuple(metrics), distribution,
                              mean_fit, water, flex, drops, tuple(tags[:4]), comment)


def format_best_analysis(result: BestAnalysisResult) -> str:
    """供命令直接使用的中文文本诊断。"""
    chu = result.game == "chunithm"
    fmt = ".2f" if chu else "g"
    mode = "B50 · B30 + N20" if result.mode == "chub50" else result.mode.upper()
    lines = [f"{result.player_name or '玩家'} · {mode} 分池诊断",
             f"Rating {result.total_rating:{fmt}} · {result.summary_comment}"]
    if result.tags:
        lines.append(" / ".join(result.tags))
    if result.diff_distribution:
        lines.append("难度分布：" + " / ".join(f"{k} {v}" for k, v in result.diff_distribution.items()))
    for p in result.pools:
        if not p.count:
            lines.append(f"{p.name}：暂无成绩")
            continue
        fit = f"{p.mean_fit_ds:.2f}" if p.mean_fit_ds is not None else "无"
        ds = f"{p.mean_ds:.2f}" if p.mean_ds > 0 else "无"
        lines.append(f"{p.name}：{p.count} 谱 · 合计 {p.total_rating:{fmt}} · "
                     f"地板 {p.min_rating:{fmt}} / 均值 {p.mean_rating:.2f} / 最高 {p.max_rating:{fmt}}"
                     f" · 分差 {p.spread:{fmt}} · 定数 {ds} / 拟合 {fit}"
                     f" · SSS+ {p.sss_plus_count} / {'AJ' if chu else 'AP'} {p.ap_count}")
    if result.mean_fit_delta is not None:
        lines.append(f"平均拟合差（定数 - 拟合）{result.mean_fit_delta:+.2f}")
    hard_title = "高难主力" if chu and result.mean_fit_delta is None else "偏难代表"
    for title, charts in ((hard_title, result.hardest_flexes), ("偏水谱面", result.easiest_boosters),
                          ("替换候选", result.drop_candidates)):
        if charts:
            lines.append(title + "：" + " / ".join(
                f"{c.title}（{c.pool} · {c.rating:{fmt}}"
                + (f" · 拟合差 {c.fit_delta:+.2f}" if c.fit_diff is not None and c.ds else "")
                + "）" for c in charts))
    return "\n".join(lines)
