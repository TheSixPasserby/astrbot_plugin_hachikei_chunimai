"""Plate roadmap card contracts, both themes, and local render-layer boundaries."""

import ast
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from pathlib import Path
import sys

import pytest
from PIL import Image, ImageDraw

from astrbot_plugin_hachikei_chunimai.render import plate_roadmap_card as card


_TIERS = ("临门一脚", "稳健推进", "高难攻坚")


@dataclass
class RoadmapItem:
    music_id: int
    title: str
    level_index: int
    level_label: str
    chart_type: str
    ds: float
    fit_diff: float | None
    current_score: float | int | None
    current_lamp: str
    gap_text: str
    tier: str
    effort_score: float


@dataclass
class RoadmapResult:
    """Independent PR fixture mirroring the engine fields (no cross-branch import)."""

    game: str
    plate_name: str
    goal: str
    total_charts: int
    completed_charts: int
    remaining_charts: int
    completion_rate: float
    quick_wins: tuple[RoadmapItem, ...]
    steady_picks: tuple[RoadmapItem, ...]
    boss_charts: tuple[RoadmapItem, ...]
    all_remaining: tuple[RoadmapItem, ...]


def make_result(game="maimai", n=2):
    chu = game == "chunithm"
    groups = []
    for tier, label in enumerate(_TIERS):
        rows = []
        for i in range(1, n + 1):
            rows.append(RoadmapItem(
                tier * 10 + i, f"曲目 {tier + 1}-{i}", 4 if tier == 2 else 3,
                ("ULTIMA" if chu else "Re:MASTER") if tier == 2 else "MASTER",
                "" if chu else "DX", 14.7 if tier == 2 else 13.5,
                None if chu else 13.45, None if i == 2 else 1_007_456 if chu else 99.9845,
                "" if i == 2 else "FC+" if not chu else "AJ",
                "未游玩" if i == 2 else "差 44 分" if chu else "差 0.0155%",
                label, tier + i / (n + 1),
            ))
        groups.append(tuple(rows))
    pending = sum(groups, ())
    return RoadmapResult(game, "牌子 · 夜空的冒险", "sss", len(pending) + 20, 20,
                         len(pending), 2000 / (len(pending) + 20), *groups, pending)


@pytest.fixture
def drawn(monkeypatch):
    calls = []
    original = ImageDraw.ImageDraw.text

    def capture(self, xy, label, *args, **kwargs):
        calls.append(label)
        return original(self, xy, label, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", capture)
    return calls


@pytest.mark.parametrize(("game", "logo", "score", "diff", "lamp", "gap"), [
    ("maimai", "mai", "99.9845%", "Re:MASTER DX", "FC+", "差 0.0155%"),
    ("chunithm", "chu", "1,007,456", "ULTIMA", "AJ", "差 44 分"),
])
def test_both_themes_accept_asdict_report(monkeypatch, drawn, game, logo, score, diff, lamp, gap):
    loads = []
    original = card.load_game_sprite

    def spy(root, path):
        loads.append(path)
        return original(root, path)

    monkeypatch.setattr(card, "load_game_sprite", spy)
    report = make_result(game)
    data = card.PlateRoadmapCardData(**asdict(report), player_name="玩家甲")
    img = card.render_plate_roadmap_card(data)
    assert img.mode == "RGB" and img.width == 1280
    asset = "bg_circle.jpg" if game == "maimai" else "bg_xversex_new.jpg"
    assert loads == [f"{logo}/{asset}", f"{logo}/logo_2027.png"]
    assert set(_TIERS) <= set(drawn)
    assert {report.plate_name, "玩家甲", "目标 SSS", "20 / 26", "还剩 6 张谱面",
            "76.92%", score, diff, lamp, gap, "未游玩"} <= set(drawn)


def test_fit_plate_and_cover_are_optional_and_read_only():
    data = card.PlateRoadmapCardData(**asdict(make_result()))
    before = deepcopy(data)
    plate = Image.new("RGB", (240, 52), "#fda326")
    cover = Image.new("RGBA", (50, 81), "#f74232")
    covers = {1: cover}
    pixels = [(im.size, im.mode, im.tobytes()) for im in (plate, cover)]
    original = card.render_plate_roadmap_card(data)
    with_art = card.render_plate_roadmap_card(data, covers=covers, plate_image=plate)
    assert with_art.size == original.size
    # Aspect-fit: center has the plate, the top of its taller slot does not.
    assert with_art.getpixel((806, 100)) == (253, 163, 38)
    assert with_art.getpixel((806, 52)) == original.getpixel((806, 52))
    # Only the supplied chart jacket replaces its placeholder.
    assert with_art.getpixel((96, 421)) == (247, 66, 50)
    assert with_art.getpixel((694, 421)) == original.getpixel((694, 421))
    assert pixels == [(im.size, im.mode, im.tobytes()) for im in (plate, cover)]
    assert data == before and covers == {1: cover}


def test_each_tier_independently_caps_six_and_compacts_empty(drawn):
    data = card.PlateRoadmapCardData(**asdict(make_result(n=8)))
    full = card.render_plate_roadmap_card(data)
    assert all(f"曲目 {i}-6" in drawn and f"曲目 {i}-7" not in drawn for i in range(1, 4))
    assert drawn.count("显示 6 / 共 8 张") == 3
    drawn.clear()
    compact = card.render_plate_roadmap_card(replace(data, steady_picks=()))
    assert compact.height < full.height
    assert "本次未列出该梯队谱面" in drawn and "显示 0 / 共 8 张" in drawn
    assert not any(s.startswith("曲目 2-") for s in drawn)


@pytest.mark.parametrize(("total", "expected"), [(0, "暂无目标谱面"), (20, "清牌完成！")])
def test_empty_and_completed_are_distinct(total, expected, drawn):
    img = card.render_plate_roadmap_card(card.PlateRoadmapCardData(
        total_charts=total, completed_charts=total, completion_rate=100.0 if total else 0.0,
    ))
    assert img.mode == "RGB" and expected in drawn
    assert not set(_TIERS).intersection(drawn)


def test_long_text_and_asset_fallback(monkeypatch, drawn, tmp_path):
    monkeypatch.setattr(card, "_ASSETS_DIR", tmp_path)
    huge = "夜の歌 · 流星 Galaxy\n" * 75_000
    data = card.PlateRoadmapCardData(**asdict(make_result("chunithm")))
    first, rest = data.quick_wins[0], data.quick_wins[1:]
    data = replace(data, plate_name=huge, player_name=huge,
                   quick_wins=({**first, "title": huge, "gap_text": huge}, *rest))
    img = card.render_plate_roadmap_card(data)
    assert img.getpixel((0, 0)) != img.getpixel((0, img.height - 1))
    assert "X-VERSE-X" in drawn
    clips = [s for s in drawn if s.startswith("夜の") and s.endswith("...")]
    assert len(clips) == 4 and all(len(s) < 512 and "\n" not in s for s in clips)


def test_missing_score_is_not_mistaken_for_unplayed_if_lamp_known(drawn):
    data = card.PlateRoadmapCardData(**asdict(make_result(n=1)))
    current = {**data.quick_wins[0], "current_score": None, "gap_text": "已 FC+ 待 AP"}
    card.render_plate_roadmap_card(replace(data, quick_wins=(current,)))
    assert "缺少分数" in drawn and "未游玩" not in drawn


def test_render_layer_imports_are_on_the_strict_allowlist():
    src = Path(card.__file__).read_text("utf-8")
    roots = sys.stdlib_module_names | {"PIL"}
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                assert node.level == 1 and node.module in {"canvas", "font", "sprites"}
            else:
                assert (node.module or "").split(".")[0] in roots
        elif isinstance(node, ast.Import):
            assert all(item.name.split(".")[0] in roots for item in node.names)
    assert "developer" + "_token" not in src
