"""纯数据路线的规则测试；独立重算排行榜和小规模穷举用作对照。"""

import ast
from copy import deepcopy
from itertools import combinations, product
from math import inf, nextafter
from pathlib import Path
from random import Random

import pytest

from astrbot_plugin_hachikei_chunimai.data import rating_planner as planner
from astrbot_plugin_hachikei_chunimai.data.mai_data import MusicDataManager
from astrbot_plugin_hachikei_chunimai.data.rating_planner import (
    format_rating_plan, plan_chu_rating, plan_mai_rating,
)
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore, chu_rating


def row(i, ds=None, **kw):
    return UnifiedScore(i, f"Song{i}", kw.pop("level_index", 3), ds=ds, **kw)


def scores(n, rating, offset=1000, **kw):
    return [row(offset + i, rating=rating, **kw) for i in range(n)]


def test_layering():
    source = Path(planner.__file__).read_text(encoding="utf-8")
    assert "developer" + "_token" not in source
    imports = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.ImportFrom)]
    assert {n.module for n in imports if n.level} == {"unified"}


def test_mai_formula_parity_with_project():
    # 拟合不能进入计分公式；补算缺失 Ra 时也必须涵盖所有中间档位。
    for ds, ach, ap in product([1, 12.7, 15.3], [0, 9.99, 10, 55, 79.9998, 79.9999, 80,
            96.9999, 97, 98.9999, 99, 99.5, 99.9999, 100, 100.4999, 100.5, 101], [False, True]):
        expected = MusicDataManager.compute_ra(ds, ach, is_ap=ap)
        p = plan_mai_rating([row(1, ds, achievements=ach, fc="app" if ap else "")], [], 0)
        assert p.current_rating == expected


@pytest.mark.parametrize("target,delta", [(216, 0), (200, -16)])
def test_mai_already_at_or_above_target(target, delta):
    plan = plan_mai_rating([row(1, 10, achievements=100.)], [], target)
    assert plan.reached and not plan.steps and plan.current_rating == plan.final_rating == 216
    assert plan.gap == delta and plan.remaining_gap == 0
    assert "已达标" in format_rating_plan(plan)


def test_mai_full_pools_displacement_and_real_step_gains():
    old = scores(33, 300) + [row(80, rating=100), row(81, rating=110)]
    new = scores(14, 250, offset=2000) + [row(82, rating=210)]
    catalog = [row(1, 10, type="DX"), row(2, 10, type="DX"), row(3, 10, is_new=True)]
    now = 33 * 300 + 210 + 14 * 250 + 210
    # 目标远高于预算内最高分，三首都需 AP；地板需按各池分别更新。
    p = plan_mai_rating(old, new, now + 500, catalog, max_steps=3)
    assert not p.reached
    assert p.initial_floors == {"B35": 100, "B15": 210}
    assert p.final_floors == {"B35": 226, "B15": 226}
    evictions = {"B35": [100, 110], "B15": [210]}
    running = now
    for s in p.steps:
        assert s.current_score is None and s.target_grade == "AP"
        assert s.net_gain == 226 - evictions[s.pool].pop(0)
        running += s.net_gain
        assert s.rating_after == running
    assert p.final_rating == running == now + 126 + 116 + 16
    assert p.remaining_gap == 500 - 258


@pytest.mark.parametrize("use_fit, expected_id", [(True, 20), (False, 10)])
def test_fit_prefers_easier_first_play_without_changing_ra(use_fit, expected_id):
    candidates = [row(10, 10, fit_diff=10.4), row(20, 10.1, fit_diff=9.5)]
    p = plan_mai_rating([], [], 215, candidates, 1, use_fit)
    s, = p.steps
    assert (s.music_id, s.target_grade) == (expected_id, "SSS")
    assert s.net_gain == MusicDataManager.compute_ra(s.ds, 100.0)


def test_enrichment_preserves_input_pool_and_ap_does_not_lower_achievement():
    existing = row(40, rating=225, achievements=100.7, type="SD", is_new=False)
    candidate = row(40, 10, type="standard", fit_diff=9.8, achievements=101, fc="app")
    b15 = [existing, deepcopy(existing)]
    before = deepcopy([b15, candidate])
    p = plan_mai_rating([], b15, 226, [candidate], max_steps=1)
    s, = p.steps
    assert p.current_rating == 225 and s.pool == "B15"
    assert (s.current_score, s.target_score, s.target_grade, s.fit_diff) == (100.7, 100.7, "AP", 9.8)
    assert s.net_gain == 1 and p.reached and [b15, candidate] == before


def test_invalid_reported_achievement_does_not_poison_effort_and_formatter_keeps_precision():
    p = plan_mai_rating([row(1, 10, achievements=float("nan"), rating=215)], [], 216)
    assert p.reached and p.steps[0].current_score is None
    p = plan_mai_rating([row(1, 10, achievements=100.4999)], [], 225)
    assert "100.4999%" in format_rating_plan(p)


def test_existing_ap_is_not_awarded_twice_and_rank_is_not_downgraded():
    assert not plan_mai_rating([row(1, 10, achievements=100.5, fc="ap+")], [], 999).steps
    p = plan_mai_rating([row(1, 10, achievements=100.1)], [], 225)
    s, = p.steps
    assert s.target_score == 100.5 and s.target_grade == "SSS+"


def test_same_song_distinct_types_and_difficulties_not_duplicates():
    charts = [row(1, 10, type="SD"), row(1, 10, type="DX"), row(1, 10, level_index=2)]
    p = plan_mai_rating([], [], 999, charts + [deepcopy(charts[0])])
    assert len(p.steps) == 3 and p.final_rating == 3 * 226


@pytest.mark.parametrize("mode,denom", [("o30", 30), ("b50", 50)])
def test_chu_empty_slots_and_stages(mode, denom):
    # 已知分数用官方公式，未游玩曲库不携带成绩。五个档位分别应是最小足够档位。
    for goal, grade in [(990000, "S+"), (1000000, "SS"), (1005000, "SS+"),
                        (1007500, "SSS"), (1009000, "SSS+")]:
        r = chu_rating(14, goal)
        p = plan_chu_rating([], (r - .001) / denom, mode, [row(2, 14, score=1010000, rating=99)])
        s, = p.steps
        assert s.current_score is None and s.target_score == goal and s.target_grade == grade
        assert s.net_gain == p.final_rating == pytest.approx(r / denom)
        assert p.reached and all(f == 0 for f in p.final_floors.values())


def test_chu_modes_choose_different_floors_and_denominators():
    old = scores(30, 15)
    new = scores(20, 10, offset=2000, is_new=True)
    candidate = row(2, 14, is_new=True)
    o = plan_chu_rating(old + new, 100, candidates=[candidate])
    b = plan_chu_rating(old + new, 100, mode="b50", candidates=[candidate])
    assert o.initial_floors == {"O30": 15}
    assert b.initial_floors == {"B30": 15, "N20": 10}
    assert o.current_rating == 15 and b.current_rating == 13
    so, = o.steps
    sb, = b.steps
    assert (so.pool, sb.pool) == ("O30", "N20")
    assert so.net_gain == pytest.approx(1.15 / 30)
    assert sb.net_gain == pytest.approx(6.15 / 50)
    assert o.final_rating == pytest.approx((29 * 15 + 16.15) / 30)
    assert b.final_rating == pytest.approx((30 * 15 + 19 * 10 + 16.15) / 50)


def test_chu_dedup_source_rating_precedence_formula_fallback_and_worlds_end():
    rows = [row(1, 13, score=1000000, rating=15), row(1, 13, score=1010000, rating=14),
            row(2, 14, score=1000000), row(3, 19, score=1009000, level_index=5)]
    p = plan_chu_rating(rows, 2, candidates=[row(4, 19, level_index=5)])
    assert p.current_rating == 1.0  # 先取报告的 15，另一首按公式为 15。
    assert all(s.level_index < 5 for s in p.steps)
    assert p.final_rating == pytest.approx((15.15 + 16.15) / 30)


@pytest.mark.parametrize("ds", [14, 15])
def test_chu_exact_returned_average_is_reachable_but_next_float_is_not(ds):
    played = [row(1, ds, score=1009000)]
    end = plan_chu_rating(played, 99).final_rating
    equal = plan_chu_rating(played, end)
    assert equal.reached and equal.current_rating == equal.target_rating and not equal.steps
    assert not plan_chu_rating(played, nextafter(end, inf)).reached
    # 空榜的新谱面也必须能规划到同一个边界。
    replay = plan_chu_rating([], end, candidates=[row(1, ds)])
    assert replay.reached and replay.final_rating == end and len(replay.steps) == 1


def test_chu_already_at_target_and_no_round_up():
    rows = scores(29, 16.5) + [row(5, rating=16.49)]
    p = plan_chu_rating(rows, 16.50)
    assert not p.reached and not p.steps
    assert round(p.current_rating, 2) == 16.50 and p.remaining_gap > 0
    assert plan_chu_rating(scores(30, 16.5), 16.50).reached


@pytest.mark.parametrize("empty", [plan_mai_rating, plan_chu_rating])
def test_empty_input_empty_budget_and_unreachable_summary(empty):
    def run(target, **kwargs):
        return empty([], [], target, **kwargs) if empty is plan_mai_rating else empty([], target, **kwargs)
    assert run(0).reached
    p = run(1000)
    assert p.current_rating == p.final_rating == 0 and not p.reached and p.steps == ()
    assert "不可达" in format_rating_plan(p) and "仍差 1000" in format_rating_plan(p)
    assert not run(1, candidates=[row(1, 15)], max_steps=0).steps


def test_no_fake_gain_from_below_floor_or_missing_ds():
    p = plan_mai_rating(scores(35, 300), [], 12000, [row(1, 10), row(2, is_new=True)])
    assert p.current_rating == p.final_rating == 10500 and not p.steps


def test_selects_one_harder_chart_when_budget_would_otherwise_miss_target():
    # 按单步易度直接贪心会消耗唯一一步去打低定数谱，导致误报不可达。
    p = plan_mai_rating([], [], 300, [row(1, 9), row(2, 14)], max_steps=1)
    s, = p.steps
    assert s.music_id == 2 and s.target_grade == "SSS" and p.reached
    assert all(piece in format_rating_plan(p) for piece in ["Song2", "#2", "MASTER", "100%", "净增", "总"])


def test_existing_chart_upgrade_not_full_score_credited():
    old = scores(34, 300) + [row(1, 10, rating=215, achievements=99.99)]
    p = plan_mai_rating(old, [], 34 * 300 + 216, max_steps=1)
    s, = p.steps
    assert (s.current_score, s.target_score, s.net_gain) == (99.99, 100., 1)


@pytest.mark.parametrize("seed", [4, 19, 74, 88])
def test_small_catalog_against_exhaustive_rankings(seed):
    rng = Random(seed)
    old = scores(33, 270)
    new = scores(14, 260, offset=2000)
    live = [row(i, rng.choice([9.5, 11, 12.1, 13]), achievements=rng.choice([96.0, 99.8, 100.0]),
                is_new=i % 2 == 1) for i in range(4)]
    candidates = [row(i, rng.choice([10.1, 12.5, 13.7]), is_new=i % 2 == 1) for i in range(4, 7)]
    rows = live + candidates
    starting = {r.music_id: MusicDataManager.compute_ra(r.ds, r.achievements) for r in live}

    def best(ratings):
        def side(new_side, fillers, size):
            values = [r.rating for r in fillers] + [ratings.get(r.music_id, 0) for r in rows if r.is_new == new_side]
            return int(sum(sorted(values, reverse=True)[:size]))
        return side(False, old, 35) + side(True, new, 15)

    totals = []
    for k in range(4):
        all_sums = [best(starting)]
        for combo in combinations(rows, k):
            d = starting.copy()
            for r in combo:
                d[r.music_id] = MusicDataManager.compute_ra(r.ds, 100.5, is_ap=True)
            all_sums.append(best(d))
        totals.append(max(all_sums))
    for budget in range(4):
        for goal in (totals[budget], totals[budget] + 1, (totals[0] + totals[budget]) // 2):
            p = plan_mai_rating(old + live[::2], new + live[1::2], goal, candidates, max_steps=budget)
            assert p.reached == (totals[budget] >= goal)
            optimum = min(goal, totals[budget])
            assert len(p.steps) == next(k for k in range(budget + 1) if totals[k] >= optimum)
            running = starting.copy()
            seen = set()
            for s in p.steps:
                assert s.music_id not in seen
                seen.add(s.music_id)
                prior = best(running)
                running[s.music_id] = MusicDataManager.compute_ra(s.ds, s.target_score, is_ap=s.target_grade == "AP")
                assert s.net_gain == best(running) - prior > 0 and s.rating_after == best(running)
            assert p.final_rating == best(running)
            if not p.reached:
                assert p.final_rating == totals[budget]


@pytest.mark.parametrize("call", [
    lambda: plan_chu_rating([], 1, "b30"),
    lambda: plan_chu_rating([], float("nan")),
    lambda: plan_mai_rating([], [], 0.5),
    lambda: plan_mai_rating([], [], -1),
    lambda: plan_mai_rating([], [], 0, max_steps=-1),
    lambda: plan_mai_rating([row(1)], [row(1)], 1),
])
def test_invalid_parameters(call):
    with pytest.raises(ValueError):
        call()
