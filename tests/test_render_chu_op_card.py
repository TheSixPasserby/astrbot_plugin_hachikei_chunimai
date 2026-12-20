"""CHUNITHM OP card: public adapters, layout, fallbacks, and layer isolation."""

import ast
from copy import deepcopy
from dataclasses import asdict, fields, replace
from pathlib import Path
import sys

import pytest
from PIL import Image, ImageDraw

from astrbot_plugin_hachikei_chunimai.data.chu_op import ChuOPEntry, analyze_chu_op
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore
from astrbot_plugin_hachikei_chunimai.render import chu_op_card as card


def entry(idx=1, **overrides):
    values = card.ChuOPCardEntry(
        music_id=idx, title=f"曲目 {idx}", level_index=3, level_label="MASTER",
        ds=15.0, score=1_007_501, full_combo="FC", current_op=85.5015,
        max_op=90., potential_gain=4.4985, op_ratio=85.5015 / 90,
    )
    return {**values, **overrides}


def sample():
    rows = (entry(1, title="霓虹の夜 · Neon Sky"), entry(2, full_combo="AJ"),
            entry(3, full_combo="AJC", level_index=4, level_label="ULTIMA", score=1_010_000,
                  current_op=90., max_op=90., potential_gain=0., op_ratio=1.))
    return card.ChuOPCardData(
        player_name="Tester 甲", total_op=250., max_total_op=300., op_percent=83.3333,
        played_count=3, catalog_count=4, top_entries=rows, potential_entries=rows[:2],
    )


@pytest.fixture
def drawn(monkeypatch):
    """Inspect actual draw calls without pinning fonts or OS-specific pixel snapshots."""
    calls = []
    original = ImageDraw.ImageDraw.text

    def capture(self, xy, text, *args, **kwargs):
        calls.append(text)
        return original(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", capture)
    return calls


def test_report_is_a_zero_glue_adapter(drawn):
    scores = [UnifiedScore(11, "已玩", 3, ds=14.0, score=1_007_501, full_combo="fc")]
    catalog = [UnifiedScore(12, "未玩", 4, ds=15.0)]
    report = analyze_chu_op(scores, catalog)
    assert set(card.ChuOPCardEntry.__annotations__) == {f.name for f in fields(ChuOPEntry)}
    data = card.ChuOPCardData(**asdict(report), player_name="音音")
    img = card.render_chu_op_card(data)
    assert img.mode == "RGB" and img.width == 1280
    for label in ("音音", "按曲最佳", "已玩", "FC", "1,007,501", "80.5015 OP",
                  "+4.4985 OP", "1 / 2", f"{report.op_percent:.2f}%"):
        assert label in drawn
    assert "未玩" not in drawn


def test_covers_avatar_and_inputs_are_immutable(drawn):
    data = sample()
    before = deepcopy(data)
    cover = Image.new("RGBA", (51, 89), (247, 112, 61, 255))
    avatar = Image.new("RGB", (99, 43), "#82e6ff")
    images_before = [(img.mode, img.size, img.tobytes()) for img in (cover, avatar)]
    covers = {1: cover}
    without = card.render_chu_op_card(data)
    with_images = card.render_chu_op_card(data, covers, avatar)
    assert with_images.size == without.size
    assert {"FC", "AJ", "AJC", "ULTIMA 15.0", "霓虹の夜 · Neon Sky"} <= set(drawn)
    assert data == before and covers == {1: cover}
    assert images_before == [(img.mode, img.size, img.tobytes()) for img in (cover, avatar)]
    assert with_images.getpixel((93, 85)) == (130, 230, 255)
    # Both boards use the same caller cover. Second song still uses its placeholder.
    for x in (28, 650):
        for idx, painted in ((0, True), (1, False)):
            box = (x + 55, 381 + 82 * idx, x + 111, 437 + 82 * idx)
            changed = without.crop(box).tobytes() != with_images.crop(box).tobytes()
            assert changed == painted


@pytest.mark.parametrize("top,potential", [((), ()), ((entry(),), ()), ((), (entry(),))])
def test_empty_and_asymmetric_boards_render(top, potential, drawn):
    data = card.ChuOPCardData(top_entries=top, potential_entries=potential)
    img = card.render_chu_op_card(data)
    assert img.mode == "RGB"
    assert ("暂无有效游玩成绩" in drawn) == (not top)
    assert ("暂无可补分谱面" in drawn) == (not potential)


def test_truncated_report_does_not_claim_player_never_played(drawn):
    report = analyze_chu_op([UnifiedScore(1, "已玩", 3, ds=12., score=1_007_500)], top_n=0)
    card.render_chu_op_card(card.ChuOPCardData(**asdict(report)))
    assert "本次未列出成绩" in drawn and "暂无有效游玩成绩" not in drawn


def test_growing_layout_limits_each_column_independently(drawn):
    rows = tuple(entry(i, title=f"left-{i:02d}") for i in range(1, 13))
    opposite = tuple({**r, "title": "right-" + r["title"]} for r in rows)
    base = card.ChuOPCardData()
    short = card.render_chu_op_card(replace(base, top_entries=rows[:1]))
    tall = card.render_chu_op_card(replace(base, top_entries=rows, potential_entries=opposite))
    assert tall.height > short.height
    assert {"left-10", "right-left-10"} <= set(drawn)
    assert not {"left-11", "right-left-11"}.intersection(drawn)
    assert tall.size == card.render_chu_op_card(replace(base, potential_entries=opposite[:10])).size


def test_missing_assets_and_unbounded_cjk_text(monkeypatch, drawn, tmp_path):
    monkeypatch.setattr(card, "_ASSETS_DIR", tmp_path)
    # Exceeds Pillow's normal limit; raw text must be bounded *before* measuring.
    huge = "月夜 / 未来の歌  CHUNITHM\n" * 55_000
    data = card.ChuOPCardData(player_name=huge, top_entries=(entry(title=huge),))
    img = card.render_chu_op_card(data)
    assert img.getpixel((0, 0)) != img.getpixel((0, img.height - 1))
    assert "X-VERSE-X" in drawn
    clipped = [s for s in drawn if s.startswith("月夜") and s.endswith("...")]
    assert len(clipped) >= 2 and all(len(s) < 512 and "\n" not in s for s in clipped)


def test_render_imports_stay_on_the_allowlist():
    src = Path(card.__file__).read_text("utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                assert node.level == 1 and node.module in {"canvas", "font", "sprites"}
            else:
                assert (node.module or "").split(".")[0] in sys.stdlib_module_names | {"PIL"}
        elif isinstance(node, ast.Import):
            assert all(item.name.split(".")[0] in sys.stdlib_module_names | {"PIL"}
                       for item in node.names)
    assert "developer" + "_token" not in src
