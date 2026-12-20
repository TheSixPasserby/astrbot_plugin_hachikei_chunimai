"""玩家画像：数据口径、双主题、跨层值对象适配。"""

import ast
from copy import deepcopy
from dataclasses import asdict
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageStat

from astrbot_plugin_hachikei_chunimai.data import player_stats as stats
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore
from astrbot_plugin_hachikei_chunimai.render import profile_card as card


def row(i, **fields):
    return UnifiedScore(i, f"Song {i}", fields.pop("level_index", 3), **fields)


def bands(result):
    return {r.level: r for r in result.levels}


def test_maimai_cumulative_levels_and_exclusive_lamps():
    rows = [
        row(1, ds=14.5, achievements=100.5, fc="app", fs="fsdp", rating=312, genre="原 创"),
        row(2, ds=14.5, achievements=100.0, fc="fc+", fs="fsp", rating=300, genre="原 创"),
        row(3, ds=14.6, achievements=99.9, fc="ap", fs="fsd", rating=290, genre="   "),
        row(4, ds=15.1, achievements=97.2, fc="fc", fs="fs"),
    ]
    result = stats.compute_player_stats(rows, player_name="玩家", rating=16000)
    lv = bands(result)
    assert tuple(lv) == ("12", "12+", "13", "13+", "14", "14+", "15")
    assert (lv["14"].played, lv["14"].mean_score, lv["14"].sss, lv["14"].sss_plus,
            lv["14"].fc, lv["14"].perfect) == (2, 100.25, 2, 1, 2, 1)
    assert lv["14+"].played == lv["15"].played == 1
    assert lv["12"].mean_score is None
    assert result.combo_counts == {"AP+": 1, "AP": 1, "FC+": 1, "FC": 1}
    assert result.sync_counts == {"FS+": 1, "FDX+": 1, "FS": 1, "FDX": 1}
    assert result.genres == (stats.GenreStats("原 创", 2, 306.0, 0.5),)
    assert not any(result.dx_stars.values()) and result.played_count == 4
    assert "玩家" in stats.format_player_stats(result) and "100.2500%" in stats.format_player_stats(result)


def test_dx_stars_real_thresholds_and_missing_data():
    rows = [row(i, achievements=90., dx_score=dx, max_dx_score=100) for i, dx in enumerate((0, 85, 90, 93, 95, 97))]
    rows += [row(10, achievements=100., dx_score=97), row(11, achievements=99., max_dx_score=100)]
    res = stats.compute_player_stats(rows)
    assert res.played_count == 8 and res.dx_stars == {i: 1 for i in range(6)}


def test_chu_thresholds_level_split_and_lamp_aliases():
    values = [(1004999, "fullcombo"), (1005000, "AJ"), (1007499, ""), (1007500, "alljustice"),
              (1008999, "alljusticecritical"), (1009000, "fc"), (1010000, "")]
    rows = [row(i, ds=14.5, score=score, full_combo=fc, rating=16, genre="原创")
            for i, (score, fc) in enumerate(values)]
    result = stats.compute_player_stats(rows, game="chunithm")
    r = bands(result)["14+"]
    assert (r.played, r.sss, r.sss_plus, r.fc, r.perfect) == (7, 4, 2, 6, 4)
    assert r.mean_score == pytest.approx(sum(x[0] for x in values)/7)
    assert result.rank_counts == {"SS+": 2, "SSS": 2, "SSS+": 2}
    assert result.combo_counts == {"AJC": 2, "AJ": 2, "FC": 2}
    assert result.dx_stars == result.sync_counts == {}
    assert result.genres[0].sss_plus_rate == pytest.approx(2/7)
    assert "AJ 4" in stats.format_player_stats(result)


def test_per_chart_best_independent_lamps_not_just_best_scoring_attempt():
    rows = [row(9, achievements=100.51, type="SD", ds=13.5, rating=290, genre="A"),
            row(9, achievements=100.3, type="standard", fc="app", fs="fsdp", dx_score=970, max_dx_score=1000),
            row(9, achievements=98, type="DX", ds=13.6), row(9, level_index=2, achievements=99, type="SD")]
    before = deepcopy(rows)
    r = stats.compute_player_stats(rows)
    assert r.played_count == 3 and r.dx_stars[5] == r.combo_counts["AP+"] == r.sync_counts["FDX+"] == 1
    assert bands(r)["13"].perfect == 1 and bands(r)["13"].mean_score == 100.51
    assert r.genres == (stats.GenreStats("A", 1, 290., 1.),)
    assert rows == before


def test_top_six_uses_rating_then_bird_plus_rate_and_skips_blank():
    rows = [row(i, rating=100-i, achievements=99, genre=x)
            for i, x in enumerate(("b", "c", "d", "e", "f", "g", "h", " "))]
    rows += [row(10, rating=100, achievements=100.5, genre="a")]
    result = stats.compute_player_stats(rows)
    assert tuple(x.genre for x in result.genres) == tuple("abcdef")


@pytest.mark.parametrize("game", ["maimai", "chunithm"])
def test_empty_and_mismatched_input(game):
    rows = [row(1, level_index=5, score=1010000, achievements=100), row(2),
            row(3, score=-1, achievements=float("nan"))]
    r = stats.compute_player_stats(rows, game=game)
    assert r.played_count == 0 and not r.tags and not r.genres and "暂无" in stats.format_player_stats(r)
    assert all(b.played == 0 and b.mean_score is None for b in r.levels)
    assert r == stats.compute_player_stats([], game=game)


def test_style_tags_use_real_scores():
    r = stats.compute_player_stats([row(i, achievements=101.0, fc="APP", ds=14.6) for i in range(8)])
    s = stats.compute_player_stats([row(1, achievements=97, ds=11)])
    assert 2 <= len(r.tags) <= 4 and "鸟加机器" in r.tags and "理论猎手" in r.tags and "高难攻坚" in r.tags
    assert 2 <= len(s.tags) <= 4 and set(r.tags).isdisjoint(s.tags)
    ordinary_ap = stats.compute_player_stats([row(1, achievements=100.4, fc="ap")])
    assert "理论猎手" not in ordinary_ap.tags


def test_outside_seven_display_levels_and_zero_score():
    r = stats.compute_player_stats([row(1, score=0, ds=14.4), row(2, score=900000, ds=15.5),
                                   row(3, score=975000, ds=None)], game="chunithm")
    assert r.played_count == 3 and sum(b.played for b in r.levels) == 1
    assert bands(r)["14"].mean_score == 0


@pytest.mark.parametrize("game", ["maimai", "chunithm"])
@pytest.mark.parametrize("missing", [False, True])
def test_profile_card_roundtrip_and_asset_fallback(game, missing, tmp_path, monkeypatch):
    if missing:
        monkeypatch.setattr(card, "_ASSETS_DIR", tmp_path)
    summary = stats.compute_player_stats(
        [row(1, ds=14.6, rating=16, score=1009000, achievements=100.5, genre="很长的分类名" * 20)],
        game=game, rating=16.75 if game == "chunithm" else 16000, player_name="很长的玩家名" * 35,
    )
    image_input = Image.new("RGBA", (301, 99), (48, 180, 123, 193))
    before = image_input.tobytes()
    dto = card.ProfileCardData(**asdict(summary))
    image = card.render_profile_card(dto, image_input)
    assert image_input.tobytes() == before and image.mode == "RGB" and image.width >= 1000 and image.height >= 720
    buf = BytesIO()
    image.save(buf, format="PNG")
    buf.seek(0)
    assert Image.open(buf).size == image.size
    if missing:  # no sprites: the uncovered margins must still be a gradient, not a flat color
        assert image.getpixel((0, 0)) != image.getpixel((0, image.height - 1))


def test_empty_cards_and_themes_visibly_differ(tmp_path, monkeypatch):
    monkeypatch.setattr(card, "_ASSETS_DIR", tmp_path)
    light = card.render_profile_card(card.ProfileCardData())
    dark = card.render_profile_card(card.ProfileCardData(game="chunithm"))
    assert ImageChops.difference(light, dark).getbbox()
    assert ImageStat.Stat(light.convert("L")).mean[0] > ImageStat.Stat(dark.convert("L")).mean[0] + 50


@pytest.mark.parametrize("module,allowed", [
    (stats, {"__future__", "collections", "collections.abc", "dataclasses", "math", "statistics", ".unified"}),
    (card, {"__future__", "dataclasses", "typing", "PIL", ".canvas", ".font", ".sprites"}),
])
def test_dependency_boundaries(module, allowed):
    source = Path(module.__file__).read_text("utf-8")
    assert "developer" + "_token" not in source
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, ast.ImportFrom):
            assert "." * n.level + (n.module or "") in allowed
        if isinstance(n, ast.Import):
            assert all(a.name in allowed for a in n.names)
