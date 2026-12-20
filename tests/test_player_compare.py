"""玩家 PK：精度、谱面身份、分档及 asdict → RGB 卡片契约。"""

import ast
import sys
from copy import deepcopy
from dataclasses import FrozenInstanceError, asdict, fields, replace
from pathlib import Path

import pytest
from PIL import Image, ImageChops

from astrbot_plugin_hachikei_chunimai.data import player_compare as duel
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore
from astrbot_plugin_hachikei_chunimai.render import compare_card as card


def chart(music_id, value, *, game="maimai", level=3, title=None, ds=14.5, **extra):
    score = {"score" if game == "chunithm" else "achievements": value}
    return UnifiedScore(music_id, title or f"谱面 {music_id}", level, ds=ds, **score, **extra)


def test_maimai_identifies_best_common_charts_and_marks():
    left = [chart(1, 98.5, type="dx", fc="app"), chart(1, 100.5, type="DX", fc="fcp"),
            chart(1, 99., type="standard", fc="fc"), chart(2, 99., level=2),
            chart(4, 94), chart(5, 101, level=4)]
    right = [chart(1, 100., type="DX", fc="fc"), chart(1, 101., type="SD", fc="ap"),
             chart(2, 99., level=2), chart(4, 100, level=4), chart(9, 90)]
    saved = deepcopy(left)
    result = duel.compare_players(iter(left), iter(right), left_rating=16000, right_rating=15800)
    assert left == saved
    assert (result.left_played, result.right_played, result.common_count, result.rating_delta) == (5, 5, 3, 200)
    assert (result.left_wins, result.draws, result.right_wins) == (1, 1, 1)
    assert result.mean_delta == -0.5 and result.win_rate == 1 / 3
    assert [(r.chart_type, r.left_score, r.right_score, r.left_lamp, r.right_lamp)
            for r in result.biggest_wins] == [("DX", 100.5, 100, "FC+", "FC")]
    assert [(r.chart_type, r.delta) for r in result.biggest_losses] == [("SD", -2)]
    assert result == duel.compare_players(reversed(left), reversed(right), left_rating=16000, right_rating=15800)


def test_chunithm_uses_raw_score_no_type_and_only_valid_normal_charts():
    left = [chart(1, 1_000_000, game="chunithm", full_combo="aj", type="A"),
            chart(1, 1_010_000, game="chunithm", type="B"), chart(2, 0, game="chunithm")]
    right = [chart(1, 1_009_999, game="chunithm", full_combo="fullcombo"),
             chart(2, 500_000, game="chunithm")]
    invalid = [chart(3, 1, game="chunithm", level=-1), chart(4, 2, game="chunithm", level=5),
               chart(5, 100, game="chunithm", level=7), chart(6, float("nan"), game="chunithm"),
               chart(7, 1_010_001, game="chunithm"), chart(8, -1, game="chunithm"),
               chart(9, None, game="chunithm"), chart(10, 900000.3, game="chunithm"), chart(11, 100)]
    result = duel.compare_players(left + invalid, right + invalid, game="chunithm")
    assert result.common_count == result.left_played == result.right_played == 2
    assert (result.left_wins, result.draws, result.right_wins, result.mean_delta) == (1, 0, 1, -249999.5)
    a, = result.biggest_wins
    assert (a.chart_type, a.delta, a.left_lamp, a.right_lamp) == ("", 1, "AJC", "FC")
    assert result.level_duels[5].level == "14+" and result.level_duels[5].common_count == 2


@pytest.mark.parametrize(("offset", "outcome"), [
    (0., "draws"), (5e-10, "draws"), (1e-9, "draws"), (-1e-9, "draws"),
    (1.1e-9, "left_wins"), (-1.1e-9, "right_wins"),
])
def test_absolute_tolerance_near_100_percent(offset, outcome):
    report = duel.compare_players([chart(1, 100 + offset)], [chart(1, 100)])
    assert getattr(report, outcome) == 1
    assert len(report.biggest_wins) + len(report.biggest_losses) == int(outcome != "draws")


@pytest.mark.parametrize(("game", "threshold", "value"), [("maimai", .6, 100), ("chunithm", .5, 999_999)])
def test_all_seven_levels_and_missing_constants(game, threshold, value):
    constants = [12, 12+threshold, 13, 13+threshold, 14, 14+threshold, 15, 11.2, 15+threshold, None]
    left = [chart(i, value, game=game, ds=ds) for i, ds in enumerate(constants)]
    right = [chart(i, value-i, game=game, ds=None) for i in range(len(left))]
    res = duel.compare_players(left, right, game=game)
    assert [g.level for g in res.level_duels] == ["12", "12+", "13", "13+", "14", "14+", "15"]
    for i, g in enumerate(res.level_duels):
        assert (g.common_count, g.left_wins, g.draws, g.right_wins, g.mean_delta) == (1, int(i>0), int(i==0), 0, i)
    assert res.common_count == 10 and res.mean_delta == 4.5
    swapped = duel.compare_players(right, left, game=game)
    assert swapped.biggest_losses[0].delta == -res.biggest_wins[0].delta
    assert [g.common_count for g in swapped.level_duels] == [1]*7


@pytest.mark.parametrize(("limit", "expected"), [(100,5), (5,5), (2,2), (0,0), (-1,0)])
def test_cap_count_and_ordering(limit, expected):
    left = [chart(i, 90 + i/2) for i in range(21)]
    right = [chart(i, 95.) for i in range(21)]
    res = duel.compare_players(left, right, top_n=limit)
    assert [r.music_id for r in res.biggest_wins] == list(range(20,20-expected,-1))
    assert [r.music_id for r in res.biggest_losses] == list(range(expected))
    assert (res.left_wins, res.draws, res.right_wins) == (10,1,10)


def test_same_ids_different_difficulties_empty_and_text():
    res = duel.compare_players([chart(1, 99, level=2)], [chart(1, 99, level=3)],
                               left_name="左玩家", right_name="右玩家")
    assert res.common_count == res.left_wins == res.draws == res.right_wins == res.mean_delta == res.win_rate == 0
    assert res.biggest_wins == res.biggest_losses == ()
    assert "暂无共同谱面" in duel.format_player_compare(res)
    with pytest.raises(FrozenInstanceError):
        res.common_count = 3
    with pytest.raises(ValueError):
        duel.compare_players([], [], game="unknown")
    empty = duel.compare_players([], [])
    assert len(empty.level_duels) == 7 and all(g.common_count == 0 for g in empty.level_duels)
    r = duel.compare_players([chart(3, 100.2), chart(4, 99)], [chart(3, 99.2), chart(4, 100)],
                             left_name="左玩家", right_name="右玩家")
    s = duel.format_player_compare(r)
    for word in ("左玩家 vs 右玩家", "左胜 1", "右胜 1", "各等级交锋", "最大优势曲",
                 "复仇名单", "100.2000%", "-1.0000个百分点"):
        assert word in s


@pytest.mark.parametrize("game", ["maimai", "chunithm"])
def test_asdict_poster_with_long_names_and_optional_avatars(game):
    t = "中日 English リズムと進捗 🎶 " * 950
    val = 1_000_000 if game == "chunithm" else 99.
    left = [chart(i, val+(i%3)-1, game=game, title=t, level=i%5) for i in range(18)]
    right = [chart(i, val, game=game, title=t, level=i%5) for i in range(18)]
    r = duel.compare_players(left, right, game=game, left_name=t, right_name=t, left_rating=16.5)
    assert [f.name for f in fields(r)] == [f.name for f in fields(card.CompareCardData)]
    model = card.CompareCardData(**asdict(r))
    original = deepcopy(model)
    av = Image.new("RGBA", (46, 80), (250, 100, 90, 110))
    pixels = av.tobytes()
    image = card.render_compare_card(model, av, av)
    blank = card.render_compare_card(model)
    assert image.mode == blank.mode == "RGB" and image.width >= 1200
    assert image.height > 1000 and ImageChops.difference(image, blank).getbbox()
    assert av.tobytes() == pixels and av.size == (46, 80) and model == original


def test_empty_fallback_two_themes(monkeypatch, tmp_path):
    monkeypatch.setattr(card, "_ASSETS_DIR", tmp_path)
    model = card.CompareCardData(**asdict(duel.compare_players([], [])))
    a = card.render_compare_card(model)
    b = card.render_compare_card(replace(model, game="chunithm"))
    assert a.mode == b.mode == "RGB" and a.size == b.size
    assert a.height < 1000 and ImageChops.difference(a, b).getbbox()


@pytest.mark.parametrize(("module", "allowed", "extra"), [
    (duel, {"unified"}, set()), (card, {"canvas", "font", "sprites"}, {"PIL"}),
])
def test_strict_import_graph(module, allowed, extra):
    src = Path(module.__file__).read_text("utf-8")
    assert "developer" + "_token" not in src
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            assert all(a.name.split(".")[0] in sys.stdlib_module_names | extra for a in node.names)
        if isinstance(node, ast.ImportFrom):
            if node.level:
                assert node.level == 1 and node.module in allowed
            else:
                assert node.module.split(".")[0] in sys.stdlib_module_names | extra
