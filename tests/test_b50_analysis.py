"""验证双游戏分表口径，以及与渲染层解耦的原生值对象。"""

import ast
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path

import pytest
from PIL import Image, ImageStat

from astrbot_plugin_hachikei_chunimai.data import b50_analysis as analysis
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore, chu_rating
from astrbot_plugin_hachikei_chunimai.render import b50_analysis_card as card


def chart(i, rating=0, **kw):
    return UnifiedScore(i, kw.pop("title", f"Song {i}"), kw.pop("level_index", 3), rating=rating, **kw)


def test_maimai_pool_metrics_and_ranking():
    old = [
        chart(10, 320, achievements=100.6, fc="app", ds=14.6, fit_diff=14.1),
        chart(11, 307, achievements=100.5, fc="AP", ds=14.0, fit_diff=14.4, level_index=4),
        chart(12, 301, achievements=99.8, fc="fc", ds=13.9, level_index=2),
        chart(13, 300, rate="SSSP", ds=None, fit_diff=14.0),
    ]
    new = [chart(14, 298, achievements=99.9, ds=13.8, fit_diff=13.6)]
    pools = {"B35": old, "b15": new}
    copy = deepcopy(pools)
    r = analysis.analyze_best_pool(pools, player_name="玩家一")
    assert r.total_rating == 1526 and r.player_name == "玩家一"
    a, b = r.pools
    assert (a.name, a.count, a.total_rating, a.min_rating, a.max_rating, a.spread) == ("B35", 4, 1228, 300, 320, 20)
    assert (a.mean_rating, a.sss_plus_count, a.ap_count) == (307, 3, 2)
    assert a.mean_ds == pytest.approx((14.6 + 14.0 + 13.9) / 3)
    assert a.mean_fit_ds == pytest.approx((14.1 + 14.4 + 14.0) / 3)
    assert (b.name, b.count, b.mean_rating) == ("B15", 1, 298)
    assert r.mean_fit_delta == pytest.approx((.5 - .4 + .2) / 3)
    assert r.diff_distribution == {"EXPERT": 1, "MASTER": 3, "RE:MASTER": 1}
    assert [c.music_id for c in r.easiest_boosters] == [10, 14]
    assert [c.music_id for c in r.hardest_flexes] == [11]
    assert [c.music_id for c in r.drop_candidates] == [14, 13, 12, 11, 10]
    assert (r.drop_candidates[1].fit_delta, r.drop_candidates[1].score) == (0, None)
    assert 2 <= len(r.tags) <= 4 and "准度见长" in r.tags
    assert "平均拟合差" in analysis.format_best_analysis(r)
    assert "替换候选" in analysis.format_best_analysis(r) and "1526" in analysis.format_best_analysis(r)
    assert pools == copy


def test_rankings_respect_limits_and_deterministic_ties():
    src = [chart(i, 300, ds=14.4, fit_diff=14.1, achievements=100.5) for i in reversed(range(40))]
    fresh = [chart(i + 50, 200, ds=13.5, fit_diff=13.7) for i in reversed(range(20))]
    res = analysis.analyze_best_pool({"B35": src, "B15": fresh})
    assert [r.count for r in res.pools] == [35, 15]
    assert [x.music_id for x in res.easiest_boosters] == list(range(5))
    assert [x.music_id for x in res.hardest_flexes] == list(range(50, 55))
    assert [x.music_id for x in res.drop_candidates] == list(range(50, 55))
    assert {"鸟加稳定", "高难主力"}.issubset(res.tags)


@pytest.mark.parametrize("new_rating,expected,hint", [
    (330, "新池拉分", "高 30.00"), (270, "新池待加强", "低 30.00"), (302, "新旧池均衡", "单曲均值相近"),
])
def test_paired_pool_diagnosis_uses_mean_not_sum(new_rating, expected, hint):
    pools = {"B35": [chart(i, 300) for i in range(35)],
             "B15": [chart(i + 50, new_rating) for i in range(15)]}
    r = analysis.analyze_best_pool(pools)
    assert expected in r.tags and hint in r.summary_comment and len(r.tags) <= 4


def test_sparse_new_pool_reports_slots_not_low_or_high_strength():
    pools = {"B30": [chart(i, 16) for i in range(30)], "N20": [chart(50, 17.25)]}
    r = analysis.analyze_best_pool(pools, game="chunithm", mode="chub50")
    assert "新池待补位" in r.tags and "N20 已占槽位明显较少" in r.summary_comment
    assert "新池拉分" not in r.tags and "新池待加强" not in r.tags


def test_negative_fit_signal_requires_paired_evidence():
    rows = [chart(i, 300, ds=14.1, fit_diff=14.4) for i in range(3)]
    rows.append(chart(10, 300, fit_diff=15.4))
    res = analysis.analyze_best_pool({"B35": rows})
    assert "偏难谱偏多" in res.tags and res.mean_fit_delta == pytest.approx(-.3)
    assert res.pools[0].mean_fit_ds == pytest.approx(14.65)
    only_fit = analysis.analyze_best_pool({"B35": [rows[-1]]})
    assert only_fit.mean_fit_delta is None and only_fit.pools[0].mean_fit_ds == 15.4
    assert not only_fit.hardest_flexes and "偏难谱偏多" not in only_fit.tags


def test_duplicate_chart_and_type_aliases():
    res = analysis.analyze_best_pool({"B35": [
        chart(1, 300, type="SD", achievements=100.5),
        chart(1, 299, type="standard", fc="AP+", achievements=100.4),
        chart(1, 302, type="dx", achievements=100.2),
    ]})
    assert res.pools[0].count == 2 and res.pools[0].ap_count == 1 and res.pools[0].sss_plus_count == 1
    assert res.total_rating == 602


@pytest.mark.parametrize("mode,pool_names,slots", [("o30", ("O30",), 30), ("chub50", ("B30", "N20"), 50)])
def test_chu_pool_divisors_no_fit_hard_list_and_aj(mode, pool_names, slots):
    rows = [
        chart(1, 15, ds=14.4, score=1009000, full_combo="alljusticecritical"),
        chart(2, ds=15.1, score=1010000),
        chart(3, 16.1, ds=14.8, score=1008999, full_combo="aj"),
        chart(4, 20, ds=19.9, score=1010000, level_index=5),
    ]
    groups = {pool_names[0]: rows}
    if len(pool_names) == 2:
        groups["N20"] = [chart(5, 17, ds=15.3, score=1008999)]
    r = analysis.analyze_best_pool(groups, game="chunithm", mode=mode)
    assert tuple(p.name for p in r.pools) == pool_names
    assert r.total_rating == pytest.approx(round((15 + 16.1 + chu_rating(15.1, 1010000)
                                                    + (17 if len(pool_names) == 2 else 0)) / slots, 2))
    assert r.pools[0].sss_plus_count == 2 and r.pools[0].ap_count == 3
    assert r.pools[0].mean_fit_ds is None and r.mean_fit_delta is None
    assert not r.easiest_boosters and all(c.music_id != 4 for c in r.hardest_flexes)
    assert r.hardest_flexes[0].music_id == (5 if mode == "chub50" else 2)
    assert r.drop_candidates[0].music_id == 1
    assert "高难主力" in analysis.format_best_analysis(r)


def test_chu_partial_fit_keeps_actual_fit_ranks_not_hardest_ds():
    rows = [
        chart(1, 16, ds=14, fit_diff=14.3), chart(2, 17, ds=15),
        chart(3, 15, ds=14, fit_diff=13.7),
    ]
    r = analysis.analyze_best_pool({"O30": rows}, game="chunithm", mode="o30", total_rating=16.7)
    assert r.total_rating == 16.7 and r.mean_fit_delta == pytest.approx(0)
    assert [c.music_id for c in r.hardest_flexes] == [1]
    assert [c.music_id for c in r.easiest_boosters] == [3]


@pytest.mark.parametrize("game,mode", [("maimai", "b50"), ("chunithm", "o30"), ("chunithm", "chub50")])
def test_empty_safe_and_no_fictional_tags(game, mode):
    r = analysis.analyze_best_pool({}, game=game, mode=mode)
    assert r.total_rating == 0 and all(p.min_rating == p.max_rating == 0 for p in r.pools)
    assert not (r.tags or r.hardest_flexes or r.easiest_boosters or r.drop_candidates or r.diff_distribution)
    assert r.mean_fit_delta is None and "暂无" in analysis.format_best_analysis(r)


@pytest.mark.parametrize("game,mode", [("maimai", "b50"), ("chunithm", "o30"), ("chunithm", "chub50")])
def test_render_roundtrip_no_mutation(game, mode):
    groups = {"B35": [chart(1, 315, ds=14.9, fit_diff=14.3, achievements=100.5)],
              "B15": [chart(2, 309, ds=14.6, fit_diff=14.8)], "O30": [chart(1, 17.0, ds=15)],
              "B30": [chart(1, 17, ds=15.1)], "N20": [chart(2, 16.85, ds=14.7, title="长曲名" * 100)]}
    r = analysis.analyze_best_pool(groups, game=game, mode=mode, player_name="名字" * 100)
    avatar = Image.new("RGBA", (330, 100), (35, 110, 210, 150))
    before = avatar.tobytes()
    dto = card.BestAnalysisCardData(**asdict(r))
    assert card.render_best_analysis_card(dto, avatar).mode == "RGB"
    assert avatar.tobytes() == before and asdict(dto) == asdict(r)


def test_missing_assets_gradients_and_empty(monkeypatch, tmp_path):
    monkeypatch.setattr(card, "_ASSETS_DIR", tmp_path)
    bright = card.render_best_analysis_card(card.BestAnalysisCardData())
    dark = card.render_best_analysis_card(card.BestAnalysisCardData(game="chunithm", mode="o30"))
    assert bright.width == dark.width == 1280 and bright.height >= 1000
    for img in (bright, dark):
        assert img.getpixel((0, 0)) != img.getpixel((0, img.height - 1))
    assert ImageStat.Stat(bright.convert("L")).mean[0] > ImageStat.Stat(dark.convert("L")).mean[0] + 50


@pytest.mark.parametrize("mod,allowed", [
    (analysis, {"__future__", "collections", "collections.abc", "dataclasses", "math", "statistics", ".unified"}),
    (card, {"__future__", "dataclasses", "typing", "PIL", ".canvas", ".font", ".sprites"}),
])
def test_only_allowed_imports(mod, allowed):
    source = Path(mod.__file__).read_text(encoding="utf-8")
    assert "developer" + "_token" not in source
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom):
            assert "." * node.level + (node.module or "") in allowed
        elif isinstance(node, ast.Import):
            assert all(alias.name in allowed for alias in node.names)
