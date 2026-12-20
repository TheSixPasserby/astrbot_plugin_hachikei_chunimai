"""双游戏清牌判定、去重、推荐边界与输出独立性。"""
import ast
from copy import deepcopy
from dataclasses import FrozenInstanceError, asdict, replace
from pathlib import Path

import pytest

from astrbot_plugin_hachikei_chunimai.data import plate_roadmap as mod
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore


def chart(mid=1, idx=3, ds=12.4, **kwargs):
    return UnifiedScore(mid, f"歌曲 {mid}", idx, ds=ds, **kwargs)


@pytest.mark.parametrize("goal,passed,not_yet", [
    ("clear", {"achievements": 80}, {"achievements": 79.9999}),
    ("sss", {"achievements": 100}, {"achievements": 99.9999}),
    ("sss+", {"achievements": 100.5}, {"achievements": 100.4999}),
    ("fc", {"fc": "FC"}, {"achievements": 101, "fs": "fdx"}),
    ("fc", {"fc": "APP"}, {"fs": "fs+"}),
    ("ap", {"fc": "ap"}, {"fc": "fcp", "achievements": 100.5}),
    ("ap", {"fc": "App"}, {"fc": "FC", "achievements": 101}),
    ("fdx", {"fs": "fdx"}, {"fs": "fs+", "fc": "AP+"}),
    ("fdx", {"fs": "FDX+"}, {"fc": "FDX"}),
    ("fdx", {"fs": "FSD"}, {"fs": "sync"}),
    ("fdx", {"fs": "FSD+"}, {"fs": "FSP"}),
    ("fdx", {"fs": "fsdp"}, {"fs": "fs"}),
])
def test_mai_goal_thresholds(goal, passed, not_yet):
    required = [chart(), chart(2)]
    plan = mod.plan_plate_roadmap(required, [chart(**passed), chart(2, **not_yet)], goal=goal)
    assert plan.completed_charts == plan.remaining_charts == 1
    assert plan.completion_rate == 50 and [x.music_id for x in plan.all_remaining] == [2]


@pytest.mark.parametrize("goal,passed,not_yet", [
    ("clear", {"score": 500_000}, {"score": 499_999, "clear": "failed"}),
    ("clear", {"clear": "HARD"}, {"clear": "FAILED"}),
    ("clear", {"score": 1, "clear": "catastrophy"}, {"clear": "mystery"}),
    ("ss", {"score": 1_000_000}, {"score": 999_999}),
    ("ss+", {"score": 1_005_000}, {"score": 1_004_999}),
    ("sss", {"score": 1_007_500}, {"score": 1_007_499}),
    ("sss+", {"score": 1_009_000}, {"score": 1_008_999}),
    ("fc", {"full_combo": "FULL_COMBO"}, {"score": 1_009_999}),
    ("aj", {"full_combo": "alljustice"}, {"full_combo": "FC"}),
    ("aj", {"full_combo": "AJC"}, {"full_combo": "fullchain"}),
    ("ajc", {"full_combo": "allJusticeCritical"}, {"full_combo": "AJ"}),
    ("ajc", {"score": 1_010_000}, {"score": 1_009_999, "full_combo": "AJ"}),
    ("fc", {"score": 1_010_000}, {"full_chain": "fullchain"}),
])
def test_chu_goal_thresholds(goal, passed, not_yet):
    plan = mod.plan_plate_roadmap([chart(), chart(2)], [chart(**passed), chart(2, **not_yet)],
                                 game="chunithm", goal=goal)
    assert plan.completed_charts == 1
    assert [x.music_id for x in plan.all_remaining] == [2]


def test_independent_bests_kind_aliases_catalog_is_not_evidence_and_is_not_mutated():
    sd = chart(type="SD", achievements=101, fc="AP+")
    dx = chart(type="DX")
    required = [sd, replace(sd, type="standard"), dx, chart(idx=4, type="DX")]
    scores = [chart(type="std", fc="fcP", achievements=95), chart(type="SD", achievements=100.31),
              chart(type="DX", fc="ap"), chart(99, fc="ap")]
    before = deepcopy((required, scores))
    plan = mod.plan_plate_roadmap(required, scores, goal="ap")
    assert (plan.total_charts, plan.completed_charts, plan.remaining_charts) == (3, 1, 2)
    quick, = plan.quick_wins
    assert (quick.chart_type, quick.current_lamp, quick.current_score, quick.gap_text) == (
        "SD", "FC+", 100.31, "已 FC+ 待 AP")
    assert plan.all_remaining[1].current_score is None
    assert (required, scores) == before
    assert len(asdict(plan)["all_remaining"]) == 2
    with pytest.raises(FrozenInstanceError):
        quick.title = "changed"
    with pytest.raises(FrozenInstanceError):
        plan.total_charts = 0


@pytest.mark.parametrize("game,goal,near,far", [
    ("maimai", "sss", {"achievements": 99.5}, {"achievements": 99.4999}),
    ("maimai", "sss+", {"achievements": 100.15}, {"achievements": 100.1499}),
    ("maimai", "fc", {"achievements": 99.5}, {"achievements": 99.4999}),
    ("maimai", "ap", {"achievements": 100.3, "fc": "fc+"}, {"achievements": 100.5, "fc": "FC"}),
    ("maimai", "fdx", {"fs": "FSP"}, {"fs": "FS"}),
    ("chunithm", "sss", {"score": 1_005_000}, {"score": 1_004_999}),
    ("chunithm", "sss+", {"score": 1_007_500}, {"score": 1_007_499}),
    ("chunithm", "aj", {"score": 1_007_000, "full_combo": "FC"},
     {"score": 1_009_999, "full_combo": ""}),
])
def test_quick_precedes_absolute_boss(game, goal, near, far):
    plan = mod.plan_plate_roadmap([chart(ds=15), chart(2, ds=15)], [chart(**near), chart(2, **far)],
                                 game=game, goal=goal)
    assert [i.music_id for i in plan.quick_wins] == [1]
    assert [i.music_id for i in plan.boss_charts] == [2]


def test_fit_difficulty_changes_tier_and_order_with_relative_boss_if_absolute_missing():
    required = [chart(1, ds=14.2, fit_diff=11.8), chart(2, ds=12), chart(3, ds=13.4),
                chart(4, ds=14.6)]
    plan = mod.plan_plate_roadmap(required, [])
    assert [i.music_id for i in plan.steady_picks] == [1, 2, 3]
    assert [i.music_id for i in plan.boss_charts] == [4]
    official = mod.plan_plate_roadmap(required, [], use_fit_diff=False)
    assert [i.music_id for i in official.boss_charts] == [1, 4]
    relative = mod.plan_plate_roadmap(required[:-1], [])
    assert [i.music_id for i in relative.boss_charts] == [3]
    assert relative.all_remaining[0].ds == 14.2 and relative.all_remaining[0].fit_diff == 11.8


def test_ties_reversal_limits_and_all_remaining():
    required = [chart(3), chart(1, idx=4), chart(1, type="DX"), chart(1, type="SD"),
                chart(4, ds=15), chart(4, ds=None)]
    plan = mod.plan_plate_roadmap(required, [], tier_limit=1)
    assert [(x.music_id, x.level_index, x.chart_type) for x in plan.all_remaining] == [
        (1, 3, "DX"), (1, 3, "SD"), (1, 4, "SD"), (3, 3, "SD"), (4, 3, "SD")]
    assert plan == mod.plan_plate_roadmap(required[::-1], [], tier_limit=1)
    assert len(plan.steady_picks) == len(plan.boss_charts) == 1
    assert all(a.effort_score <= b.effort_score for a, b in zip(plan.all_remaining, plan.all_remaining[1:]))
    assert "另有 3 张未列出" in mod.format_plate_roadmap(plan, per_tier=1)
    assert "另有 4 张未列出" in mod.format_plate_roadmap(plan, per_tier=0)
    hidden = mod.plan_plate_roadmap(required, [], tier_limit=-1)
    assert hidden.all_remaining == plan.all_remaining
    assert not (hidden.quick_wins or hidden.steady_picks or hidden.boss_charts)


def test_chu_type_ignored_unknown_score_not_zero_and_separate_clear():
    required = [chart(type="DX"), chart(type="SD"), chart(2), chart(3)]
    scores = [chart(type="std", full_combo="fullcombo"), chart(type="dx", score=1_007_000),
              chart(2, score=0, clear="FAILED")]
    plan = mod.plan_plate_roadmap(required, scores, game="chunithm", goal="aj")
    assert plan.total_charts == 3
    assert (plan.quick_wins[0].current_score, plan.quick_wins[0].current_lamp) == (1_007_000, "FC")
    assert [(i.current_score, i.gap_text) for i in plan.steady_picks] == [(0, "待 AJ"), (None, "未游玩")]
    assert plan == mod.plan_plate_roadmap(required[::-1], scores[::-1], game="chunithm", goal="aj")


def test_invalid_fit_and_scores_gap_output_and_complete():
    required = [chart(1, ds=15, fit_diff=float("nan")), chart(2), chart(3), chart(4, ds=None)]
    scores = [chart(1, achievements=99.8158), chart(2, achievements=float("nan")), chart(3, achievements=101.1)]
    plan = mod.plan_plate_roadmap(required, scores, plate_name="真将")
    assert plan.quick_wins[0].fit_diff is None
    assert all(item.current_score is None for item in plan.all_remaining[1:])
    assert plan.all_remaining[-1].music_id == 4
    text = mod.format_plate_roadmap(plan)
    for fragment in ["真将", "0/4", "差 0.1842%", "未游玩", "临门一脚", "稳健推进", "高难攻坚"]:
        assert fragment in text
    chu = mod.plan_plate_roadmap([chart()], [chart(score=1_007_080)], game="chunithm")
    assert "差 420 分" in mod.format_plate_roadmap(chu)
    finished = mod.plan_plate_roadmap([chart()], [chart(achievements=100)])
    assert finished.completion_rate == 100 and not finished.all_remaining
    assert "恭喜" in mod.format_plate_roadmap(finished)


def test_lamp_only_record_and_deduped_sync_best():
    rows = [chart(fc="ap", fs="fs"), chart(fs="fsdp"), chart(2, fs="fsp")]
    p = mod.plan_plate_roadmap([chart(), chart(2)], rows, goal="fdx")
    assert p.completed_charts == 1
    assert (p.quick_wins[0].current_lamp, p.quick_wins[0].gap_text) == ("FS+", "已 FS+ 待 FDX")
    incomplete = mod.plan_plate_roadmap([chart()], rows, goal="sss")
    assert incomplete.all_remaining[0].gap_text == "缺少分数记录"


def test_no_catalog_invalid_difficulties_unsupported_options():
    p = mod.plan_plate_roadmap([chart(idx=-1), chart(idx=5)], [])
    assert p.total_charts == p.completed_charts == p.completion_rate == 0
    assert "集合为空" in mod.format_plate_roadmap(p)
    for game, goal in [("other", "sss"), ("chunithm", "ap"), ("maimai", "ajc")]:
        with pytest.raises(ValueError):
            mod.plan_plate_roadmap([], [], game=game, goal=goal)


def test_dependency_boundary():
    src = Path(mod.__file__).read_text(encoding="utf-8")
    assert "developer" + "_token" not in src
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            pytest.fail(f"unexpected dependency: {ast.unparse(node)}")
        if isinstance(node, ast.ImportFrom):
            if node.level:
                assert node.level == 1 and node.module == "unified"
            else:
                assert node.module in {"__future__", "collections", "collections.abc", "dataclasses", "math"}
