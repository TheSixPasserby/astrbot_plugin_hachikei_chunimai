"""双游戏推分规划。候选项使用只带谱面元数据的 UnifiedScore，无 I/O。

先最小化达标所需的谱面数，再最小化其中最难一步的估计成本（升档、拟合/官方
定数、离目标的分差，依次比较）。这是对「省力」的定义，不预测玩家成功率。
无法达标时返回给定曲库、档位和步数内真实可取得的最高总分。
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal, ROUND_CEILING
from heapq import nlargest
from math import floor, isfinite

from .unified import CHU_DIFF_LABELS, MAIMAI_DIFF_LABELS, UnifiedScore, chu_rank_label, chu_rating


@dataclass(frozen=True)
class PlanStep:
    """一次最终目标成绩；net_gain 是总 Rating 增量，而非单谱面增量。"""

    pool: str
    music_id: int
    title: str
    level_index: int
    level_label: str
    chart_type: str
    ds: float
    fit_diff: float | None
    current_score: int | float | None  # 舞萌为达成率，中二为分数；无成绩为 None
    target_score: int | float
    target_grade: str
    net_gain: int | float
    rating_after: int | float


@dataclass(frozen=True)
class RatingPlanResult:
    game: str
    mode: str
    current_rating: int | float
    target_rating: int | float
    final_rating: int | float
    reached: bool
    initial_floors: dict[str, int | float]
    final_floors: dict[str, int | float]
    steps: tuple[PlanStep, ...]

    @property
    def gap(self) -> int | float:
        """目标减当前总分；超过目标时为负。"""
        return self.target_rating - self.current_rating

    @property
    def remaining_gap(self) -> int | float:
        return max(0, self.target_rating - self.final_rating)


# MusicDataManager.compute_ra 的纯公式；避免导入曲库管理器及其客户端依赖。
# 回归测试直接与原函数比对。注意接近段位边界的特殊系数和 AP 的额外 1 Ra。
_MAI_FACTORS = (
    (100.5, 22.4), (100.4999, 22.2), (100, 21.6), (99.9999, 21.4),
    (99.5, 21.1), (99, 20.8), (98.9999, 20.6), (98, 20.3),
    (97, 20), (96.9999, 17.6), (94, 16.8), (90, 15.2),
    (80, 13.6), (79.9999, 12.8), (75, 12), (70, 11.2),
    (60, 9.6), (50, 8), (40, 6.4), (30, 4.8), (20, 3.2), (10, 1.6),
)
_CHU_TARGETS = (990000, 1000000, 1005000, 1007500, 1009000)
_Key = tuple[int, int, str]
_Effort = tuple[int, float, float]


def _mai_ra(ds: float, ach: float, ap: bool) -> int:
    for threshold, factor in _MAI_FACTORS:
        if ach >= threshold:
            return floor(ds * (min(ach, 100.5) / 100) * factor + 1e-9) + int(ap)
    return 0


def _positive(x: float | None) -> bool:
    return x is not None and isfinite(x) and x > 0


def _chart_key(r: UnifiedScore, mai: bool) -> _Key:
    t = (r.type or ("dx" if r.music_id >= 10000 else "std")).lower() if mai else ""
    return r.music_id, r.level_index, "std" if t in {"sd", "standard"} else t


@dataclass(frozen=True)
class _Move:
    score: float | int
    grade: str
    units: int
    effort: _Effort


@dataclass(frozen=True)
class _Chart:
    key: _Key
    pool: str
    row: UnifiedScore
    before: float | int | None
    base: int
    moves: tuple[_Move, ...]


def _make_chart(row: UnifiedScore, key: _Key, pool: str, played: bool, mai: bool,
                use_fit: bool) -> _Chart:
    ds = row.ds if _positive(row.ds) else 0.0
    before = (row.achievements if mai else row.score) if played else None
    if before is not None and (not isfinite(before) or before < 0):
        before = None
    ap = played and (row.fc or "").lower() in {"ap", "ap+", "app", "allperfect", "allperfectplus"}
    if played and _positive(row.rating):
        # 已有正数 Rating 来自查分器，按其结算结果保留。
        base = int(row.rating) if mai else floor(row.rating * 100 + 1e-9)
    elif ds and before is not None:
        base = _mai_ra(ds, before, ap) if mai else round(chu_rating(ds, int(before)) * 100)
    else:
        base = 0
    moves = []
    if ds:
        effective = row.fit_diff if mai and use_fit and _positive(row.fit_diff) else ds
        if mai:
            for rank, (goal, grade) in enumerate(((100., "SSS"), (100.5, "SSS+"), (100.5, "AP"))):
                badge_only = grade == "AP" and not ap
                if before is not None and before >= goal and not badge_only:
                    continue
                score = max(goal, before or 0)
                units = _mai_ra(ds, score, ap or badge_only)
                if units > base:
                    moves.append(_Move(score, grade, units, (rank, effective, score - (before or 0))))
        else:
            for rank, goal in enumerate(_CHU_TARGETS):
                if before is not None and before >= goal:
                    continue
                units = round(chu_rating(ds, goal) * 100)
                if units > base:
                    moves.append(_Move(goal, chu_rank_label(goal), units,
                                       (rank, effective, goal - (before or 0))))
    return _Chart(key, pool, row, before, base, tuple(moves))


def _charts(played: Iterable[tuple[str, UnifiedScore]], candidates: Iterable[UnifiedScore],
            mai: bool, mode: str, use_fit: bool) -> list[_Chart]:
    # 同一 key 的曲库数据仅作元数据；即使输入误带满分，也不能变成玩家成绩。
    catalog = {_chart_key(r, mai): r for r in candidates if 0 <= r.level_index < 5}
    charts: dict[_Key, _Chart] = {}

    def pool_for(is_new: bool) -> str:
        if mai:
            return "B15" if is_new else "B35"
        return "O30" if mode == "o30" else ("N20" if is_new else "B30")

    for pool, r in played:
        if not 0 <= r.level_index < 5:  # WORLD'S END 不计入 Rating
            continue
        key = _chart_key(r, mai)
        cat = catalog.get(key)
        if cat is not None:
            r = replace(r, title=r.title or cat.title,
                        ds=cat.ds if _positive(cat.ds) else r.ds,
                        fit_diff=cat.fit_diff if _positive(cat.fit_diff) else r.fit_diff)
        pool = pool or pool_for(r.is_new or bool(cat and cat.is_new))
        item = _make_chart(r, key, pool, True, mai, use_fit)
        prior = charts.get(key)
        if prior is not None and prior.pool != pool:
            raise ValueError(f"谱面 {key} 同时出现在新旧两个池")
        if prior is None or (item.base, item.before or 0, -len(item.moves)) > (
                prior.base, prior.before or 0, -len(prior.moves)):
            charts[key] = item
    for key, r in catalog.items():
        if key not in charts:
            charts[key] = _make_chart(r, key, pool_for(r.is_new), False, mai, use_fit)
    return sorted(charts.values(), key=lambda c: c.key)


class _Pool:
    def __init__(self, charts: list[_Chart], size: int):
        self.size = size
        self.charts = charts
        self.best = nlargest(size, (c for c in charts if c.base), key=lambda c: c.base)
        self.start = {c.key: c.base for c in self.best}
        self.floor = min(self.start.values()) if len(self.start) == size else 0

    def options(self, budget: int, ceiling: _Effort) -> list[tuple[int, tuple[tuple[_Chart, _Move], ...]]]:
        # 未升级时只需原榜单。最多升级 k 首时，榜外只需考虑最高的 k 个可达 Rating：
        # 若方案用了更低的一首，必有一个未用的更高候选可替换它。
        moves = {}
        for chart in self.charts:
            move = next((m for m in reversed(chart.moves) if m.effort <= ceiling), None)
            if move is not None and move.units > self.floor:
                moves[chart.key] = move
        outsiders = nlargest(min(self.size, budget),
                             (c for c in self.charts if c.key not in self.start and c.key in moves),
                             key=lambda c: moves[c.key].units)
        rows = self.best + outsiders
        # dp[s][k] = 最多占 s 个位、最多提升 k 首时的最大分，以及被提升谱面的位掩码。
        dp = [[(0, 0)] * (budget + 1) for _ in range(self.size + 1)]
        for i, c in enumerate(rows):
            move = moves.get(c.key)
            for s in range(min(i + 1, self.size), 0, -1):
                prev, cur = dp[s - 1], dp[s]
                for k in range(budget + 1):
                    value, mask = prev[k]
                    if c.base + value > cur[k][0]:
                        cur[k] = (c.base + value, mask)
                    if move is not None and k:
                        value, mask = prev[k - 1]
                        if move.units + value > cur[k][0]:
                            cur[k] = (move.units + value, mask | (1 << i))
        # 若 rows 不满 size，则最后一层实际使用 len(rows) 个槽位。
        return [(v, tuple((c, moves[c.key]) for i, c in enumerate(rows) if mask & (1 << i)))
                for v, mask in dp[min(self.size, len(rows))]]


def _solve(pools: dict[str, _Pool], budget: int, ceiling: _Effort):
    # 至多两个池，枚举分给各池的步数，共用同一预算。
    choices = [p.options(budget, ceiling) for p in pools.values()]
    if len(choices) == 1:
        return choices[0]
    a, b = choices
    result = []
    for k in range(budget + 1):
        i = max(range(k + 1), key=lambda i: a[i][0] + b[k - i][0])
        result.append((a[i][0] + b[k - i][0], a[i][1] + b[k - i][1]))
    return result


def _plan(charts: list[_Chart], sizes: dict[str, int], mode: str, target: float | int,
          max_steps: int, mai: bool) -> RatingPlanResult:
    if not isfinite(target) or target < 0:
        raise ValueError("目标 Rating 必须为非负有限数")
    if type(max_steps) is not int or max_steps < 0:
        raise ValueError("max_steps 必须为非负整数")
    pools = {p: _Pool([c for c in charts if c.pool == p], size) for p, size in sizes.items()}
    scale = 1 if mai else 100 * sum(sizes.values())

    def value(units: int) -> int | float:
        return units if mai else units / scale

    def floors(state):
        result = {}
        for p, counts in state.items():
            top = nlargest(sizes[p], counts.values())
            f = top[-1] if len(top) == sizes[p] else 0
            result[p] = f if mai else f / 100
        return result

    state = {p: pool.start.copy() for p, pool in pools.items()}
    initial = floors(state)
    start = sum(sum(v.values()) for v in state.values())
    goal = int((Decimal(str(target)) * scale).to_integral_value(rounding=ROUND_CEILING))
    # 若目标直接来自先前的浮点输出，最短十进制可能略高于精确分数（如 17.15/30）。
    # 只承认相同可表示值，不使用容差把再高一个 ULP 的目标也误判为达标。
    if not mai and value(goal - 1) == target:
        goal -= 1
    budget = min(max_steps, sum(sizes.values()), sum(bool(c.moves) for c in charts))
    efforts = sorted({m.effort for c in charts for m in c.moves})
    chosen: dict[_Key, tuple[_Chart, _Move]] = {}

    def total():
        return sum(sum(nlargest(sizes[p], ratings.values())) for p, ratings in state.items())

    if start < goal and budget and efforts:
        unrestricted = _solve(pools, budget, efforts[-1])
        attainable = min(goal, unrestricted[-1][0])
        k = next(i for i, (v, _) in enumerate(unrestricted) if v >= attainable)
        if k:
            # 找到保证 k 首能完成 attainable 的最小成本上限（可行性单调）。
            lo, hi = 0, len(efforts) - 1
            while lo < hi:
                mid = (lo + hi) // 2
                if _solve(pools, k, efforts[mid])[k][0] >= attainable:
                    hi = mid
                else:
                    lo = mid + 1
            _, picks = _solve(pools, k, efforts[lo])[k]
            chosen = {c.key: (c, m) for c, m in picks}
            # 达标不等于需要每首都打满；从较难一步开始尝试退档。
            for c, m in picks:
                state[c.pool][c.key] = m.units
            for c, m in sorted(picks, key=lambda x: x[1].effort, reverse=True):
                for easier in c.moves:
                    if easier == m:
                        break
                    state[c.pool][c.key] = easier.units
                    if total() >= attainable:
                        chosen[c.key] = (c, easier)
                        break
                state[c.pool][c.key] = chosen[c.key][1].units
            state = {p: pool.start.copy() for p, pool in pools.items()}

    steps = []
    current = start
    for c, m in sorted(chosen.values(), key=lambda x: (x[1].effort, x[0].key)):
        state[c.pool][c.key] = m.units
        after = total()
        r = c.row
        labels = MAIMAI_DIFF_LABELS if mai else CHU_DIFF_LABELS
        steps.append(PlanStep(c.pool, r.music_id, r.title, r.level_index,
                              r.level_label or labels[r.level_index], c.key[2], r.ds, r.fit_diff,
                              c.before, m.score, m.grade, value(after - current), value(after)))
        current = after
    return RatingPlanResult("maimai" if mai else "chunithm", mode, value(start), target,
                            value(current), current >= goal, initial, floors(state), tuple(steps))


def plan_mai_rating(b35_scores: Sequence[UnifiedScore], b15_scores: Sequence[UnifiedScore],
                    target_rating: int, candidates: Sequence[UnifiedScore] | None = None,
                    max_steps: int = 10, use_fit_diff: bool = True) -> RatingPlanResult:
    """按旧 B35 / 新 B15 规划。现有成绩按输入池归类；候选按 is_new，不按 SD/DX。"""
    if type(target_rating) is not int:
        raise ValueError("舞萌目标 Rating 必须是整数")
    played = ((p, r) for p, rows in (("B35", b35_scores), ("B15", b15_scores)) for r in rows)
    charts = _charts(played, candidates or (), True, "b50", use_fit_diff)
    return _plan(charts, {"B35": 35, "B15": 15}, "b50", target_rating, max_steps, True)


def plan_chu_rating(scores: Sequence[UnifiedScore], target_rating: float, mode: str = "o30",
                    candidates: Sequence[UnifiedScore] | None = None,
                    max_steps: int = 10) -> RatingPlanResult:
    """O30 为跨版本前 30；B50 为旧 30、新 20。空位计零，按未四舍五入的均值达标。

    新旧标记由调用方提供。传入可计分、可游玩的谱面；缺少有效定数时可保留已有
    Rating，但不推测升级收益。两个模式均忽略 WORLD'S END。
    """
    if mode not in {"o30", "b50"}:
        raise ValueError("mode 必须为 'o30' 或 'b50'")
    charts = _charts((("", r) for r in scores), candidates or (), False, mode, False)
    sizes = {"O30": 30} if mode == "o30" else {"B30": 30, "N20": 20}
    return _plan(charts, sizes, mode, target_rating, max_steps, False)


def format_rating_plan(plan: RatingPlanResult) -> str:
    """生成无需上层依赖的纯文本摘要。"""
    mai = plan.game == "maimai"

    def num(x):
        return str(x) if mai else f"{x:.6f}".rstrip("0").rstrip(".")

    def score(x):
        if x is None:
            return "未打"
        return f"{x:.4f}".rstrip("0").rstrip(".") + "%" if mai else str(x)

    status = "已达标" if not plan.steps and plan.reached else (
        "按路线可达标" if plan.reached else "给定谱面、档位和步数内不可达")
    lines = [f"{plan.game} {plan.mode.upper()}：{status}",
             f"当前 {num(plan.current_rating)} → 模拟 {num(plan.final_rating)} / 目标 {num(plan.target_rating)}"]
    for i, s in enumerate(plan.steps, 1):
        fit = "" if s.fit_diff is None else f"（拟合 {s.fit_diff:g}）"
        lines.append(f"{i}. [{s.pool}] {s.title} #{s.music_id} {s.chart_type.upper()} {s.level_label} "
                     f"定数 {s.ds:g}{fit}：{score(s.current_score)} → {score(s.target_score)} "
                     f"{s.target_grade}，净增 +{num(s.net_gain)}，总 {num(s.rating_after)}")
    if not plan.reached:
        lines.append(f"仍差 {num(plan.remaining_gap)}")
    return "\n".join(lines)
