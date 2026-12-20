"""分数线卡双主题、边界及单向依赖验收。"""

import ast
from dataclasses import asdict, replace
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageDraw

from astrbot_plugin_hachikei_chunimai.render import scoreline_card as sc


def _maimai():
    return sc.ScorelineCardData(
        music_id=11226, title="系ぎて", level_label="14+", ds=14.9, target_label="100.5000%",
        budget_label="0.5000%",
        note_stats=(("TAP", 660), ("HOLD", 69), ("SLIDE", 81), ("TOUCH", 34), ("BREAK", 52), ("总物量", 896)),
        rows=(
            sc.ScorelineItem("TAP GREAT", "≤ 30", "-0.0165%", "great"),
            sc.ScorelineItem("HOLD GREAT", "≤ 15", "-0.0330%", "great"),
            sc.ScorelineItem("SLIDE GREAT", "≤ 10", "-0.0495%", "great"),
            sc.ScorelineItem("TAP GOOD", "≤ 12", "-0.0413%", "good"),
            sc.ScorelineItem("TAP MISS", "≤ 6", "-0.0825%", "miss"),
            sc.ScorelineItem("BREAK 2550 (50落)", "≤ 52", "-0.0048%", "break"),
        ),
        tips=("每一行的容错各自独立，不能直接相加。",),
    )


def _chunithm():
    return sc.ScorelineCardData(
        game="chunithm", music_id=2001, title="ENDYMION", level_index=4, level_label="15",
        chart_type="", ds=15.4, target_label="1,007,500", budget_label="2,500 分",
        note_stats=(("总物量", 2100),),
        rows=(
            sc.ScorelineItem("JUSTICE", "525", "-4.76", "great"),
            sc.ScorelineItem("ATTACK", "10", "-242.86", "good"),
            sc.ScorelineItem("MISS", "5", "-480.95", "miss"),
        ),
    )


@pytest.fixture
def printed(monkeypatch):
    calls = []
    original = ImageDraw.ImageDraw.text

    def record(self, xy, text, *args, **kwargs):
        calls.append((xy, text, kwargs))
        return original(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", record)
    return calls


@pytest.mark.parametrize("build,game_bits", [
    (_maimai, ("MASTER 14+", "DX", "CiRCLE", "BREAK 2550 (50落)", "0.5000%", "定数 14.9")),
    (_chunithm, ("ULTIMA 15", "X-VERSE-X", "ATTACK", "2,500 分", "定数 15.4")),
])
def test_complete_card(build, game_bits, printed):
    data = build()
    image = sc.render_scoreline_card(data)
    text = "\n".join(label for _, label, _ in printed)
    for expected in (*game_bits, "SCORELINE", "NOTE BREAKDOWN", "ALLOWABLE ERRORS", "2027",
                     data.target_label, data.title, f"ID {data.music_id}"):
        assert expected in text
    for label, count in data.note_stats:
        assert label in text and f"{count:,}" in text
    for item in data.rows:
        assert any(label == item.max_count and x == 1003 and style["anchor"] == "rm"
                   for (x, _), label, style in printed)
        assert item.label in text and item.loss_per_note in text
    assert image.mode == "RGB" and image.width == 1080
    # At x=500, pick two solid row pixels above the label center.
    table_top = sc._NOTE_TOP + 66 + 65 + 18
    assert image.getpixel((500, table_top + 91)) != image.getpixel((500, table_top + 91 + sc._ROW_H))


def test_cover_and_input_are_unchanged():
    data = _maimai()
    before = asdict(data)
    cover = Image.new("RGBA", (290, 210), (241, 83, 61, 255))
    before_cover = cover.tobytes()
    plain = sc.render_scoreline_card(data)
    img = sc.render_scoreline_card(data, cover)
    assert img.size == plain.size
    assert img.getpixel((100, 120)) == (241, 83, 61) != plain.getpixel((100, 120))
    assert img.getpixel((47, 60)) == plain.getpixel((47, 60))  # 圆角外没有方形曲绘
    assert asdict(data) == before and cover.tobytes() == before_cover
    assert cover.mode == "RGBA" and cover.size == (290, 210)


def test_empty_and_dynamic_height(printed):
    img = sc.render_scoreline_card(sc.ScorelineCardData())
    text = {label for _, label, _ in printed}
    assert {"未命名曲目", "暂无曲绘", "暂无物量数据", "暂无可展示的判定容错"} <= text
    assert "TIPS" not in text
    full = _maimai()
    without_tips = sc.render_scoreline_card(replace(full, tips=()))
    assert img.height < without_tips.height < sc.render_scoreline_card(full).height
    multi_line_notes = sc.render_scoreline_card(replace(full, note_stats=full.note_stats + (("EXTRA", 2),)))
    assert multi_line_notes.height == sc.render_scoreline_card(full).height + 65


def test_multiline_long_title_and_wrapping_tips(printed):
    long_tip = "单个判定容错是独立统计，" * 16
    data = replace(_chunithm(), title=("超长日文和中文题名\n" * 100), tips=(long_tip,))
    sc.render_scoreline_card(data)
    shown = [label for _, label, _ in printed]
    assert any(label.startswith("超长日文和中文题名") and label.endswith("...") for label in shown)
    assert not any("\n" in label for label in shown)
    assert "".join(label for (x, _), label, _ in printed if x == 68) == long_tip


@pytest.mark.parametrize("data,paths", [
    (_maimai(), ("mai/bg_circle.jpg", "mai/logo_2027.png")),
    (_chunithm(), ("chu/bg_xversex_new.jpg", "chu/logo_2027.png")),
])
def test_assets_and_gradient_fallback(data, paths, monkeypatch, tmp_path):
    found = []
    load = sc.load_game_sprite

    def capture(root, path):
        sprite = load(root, path)
        found.append((path, sprite is not None))
        return sprite

    monkeypatch.setattr(sc, "load_game_sprite", capture)
    original = sc.render_scoreline_card(data)
    assert found == [(p, True) for p in paths]
    found.clear()
    monkeypatch.setattr(sc, "_ASSETS_DIR", tmp_path)
    sc.clear_cache()
    fallback = sc.render_scoreline_card(data)
    assert found == [(p, False) for p in paths]
    assert fallback.size == original.size
    assert ImageChops.difference(original, fallback).getbbox()
    assert len(fallback.crop((0, 0, 1, fallback.height)).getcolors(fallback.height)) > 12


def test_cjk_and_symbols_do_not_use_the_street_number_font(monkeypatch, printed):
    num_font = sc.get_num_font
    used = set()

    def track(size):
        font = num_font(size)
        used.add(id(font))
        return font

    monkeypatch.setattr(sc, "get_num_font", track)
    sc.render_scoreline_card(_chunithm())
    relevant = [label for _, label, style in printed if id(style.get("font")) in used]
    assert "1,007,500" in relevant and "2,500 分" not in relevant
    assert all(all(c.isascii() or c in "→·" for c in label) for label in relevant)


def test_exact_import_boundary():
    src = Path(sc.__file__).read_text(encoding="utf-8")
    allowed = {(0, "__future__"), (0, "dataclasses"), (0, "PIL"),
               (1, "canvas"), (1, "font"), (1, "sprites")}
    for node in ast.walk(ast.parse(src)):
        assert not isinstance(node, ast.Import)
        if isinstance(node, ast.ImportFrom):
            assert (node.level, node.module) in allowed
    assert "developer" + "_token" not in src
