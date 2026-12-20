"""路线卡验收：验证真正绘出的信息、像素和边界，而非只检查能返回图片。"""

import ast
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageDraw

from astrbot_plugin_hachikei_chunimai.render import rating_plan as rp


def _plan(game="maimai", mode="b50"):
    chu = game == "chunithm"
    pools = ("B30", "N20") if chu and mode == "b50" else (("O30", "O30") if chu else ("B35", "B15"))
    steps = [
        rp.RatingPlanCardStep(1, pools[0], 101, "第一首", 3, "MASTER", "" if chu else "DX", 14.7,
                              None if chu else 14.53, 1000000 if chu else 99.99, 1007500 if chu else 100.0,
                              "SSS", 0.04 if chu else 18, 16.49 if chu else 14998),
        rp.RatingPlanCardStep(2, pools[1], 102, "第二首", 4, "14+", "" if chu else "SD", 14.8,
                              None, None, 1009000 if chu else 100.5, "SSS+", 0.01 if chu else 2,
                              16.50 if chu else 15000),
    ]
    return rp.RatingPlanCardData(game, mode, "玩家甲", 16.45 if chu else 14980,
                                 16.50 if chu else 15000, steps[-1].rating_after, True,
                                 dict.fromkeys(pools, 15.4 if chu else 260),
                                 dict.fromkeys(pools, 15.5 if chu else 265), steps)


@pytest.fixture
def labels(monkeypatch):
    seen = []
    real = ImageDraw.ImageDraw.text

    def capture(self, xy, text, *args, **kwargs):
        seen.append(text)
        return real(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", capture)
    return seen


@pytest.mark.parametrize("game,mode,expected", [
    ("maimai", "b50", ("B35+B15", "B35", "B15", "+18 Ra", "99.9900%", "100.5000%", "拟合 14.53")),
    ("chunithm", "o30", ("O30", "15.40 → 15.50", "+0.04", "1,007,500", "1,009,000")),
    ("chunithm", "b50", ("B50", "B30", "N20", "15.40 → 15.50", "ULTIMA 14+", "+0.01")),
])
def test_two_steps(game, mode, expected, labels):
    data = _plan(game, mode)
    cover = Image.new("RGB", (180, 100), "#fa0480")
    im = rp.render_rating_plan_card(data, {101: cover})
    text = "\n".join(labels)
    for s in (*expected, "玩家甲", "可达标", "模拟后", "第一首", "第二首", "未游玩", "SSS+", "MASTER 14+"):
        assert s in text
    assert im.width >= 1000 and im.height > 600
    assert im.mode == "RGBA" and im.getchannel("A").getextrema() == (255, 255)
    assert im.convert("RGB").getcolors(1) is None
    # 首步实际使用曲绘，第二步使用占位，且输入图像未被 resize/改透明度。
    assert im.getpixel((181, rp._START + 70)) == (250, 4, 128, 255)
    assert "NO COVER" in labels and cover.size == (180, 100) and cover.mode == "RGB"


@pytest.mark.parametrize("already", [True, False])
def test_empty_routes(already, labels):
    base = _plan()
    data = replace(base, steps=[], reached=already, current_rating=base.target_rating if already else 14800)
    img = rp.render_rating_plan_card(data)
    assert img.height < 600
    if already:
        assert "已达标" in labels and "目标已完成" in labels
    else:
        assert "当前步数上限" in labels and "暂无推荐步骤" in labels
    assert "共 0 步" in labels


@pytest.mark.parametrize("game,bg,logo", [
    ("maimai", "mai/bg_circle.jpg", "mai/logo_2027.png"),
    ("chunithm", "chu/bg_xversex_new.jpg", "chu/logo_2027.png"),
])
def test_assets_and_fallback(game, bg, logo, tmp_path, monkeypatch):
    data = _plan(game)
    checked = []
    original = rp.load_game_sprite

    def lookup(root, path):
        sprite = original(root, path)
        checked.append((path, sprite is not None))
        return sprite

    monkeypatch.setattr(rp, "load_game_sprite", lookup)
    normal = rp.render_rating_plan_card(data)
    assert (bg, True) in checked and (logo, True) in checked
    checked.clear()
    monkeypatch.setattr(rp, "_ASSETS_DIR", tmp_path)
    rp.clear_cache()
    fallback = rp.render_rating_plan_card(data)
    assert (bg, False) in checked and (logo, False) in checked
    assert fallback.size == normal.size
    assert ImageChops.difference(fallback.convert("RGB"), normal.convert("RGB")).getbbox()
    assert fallback.getchannel("A").getextrema() == (255, 255)
    # 不透明画布边缘没有卡片遮盖，缺少背景时仍应有平滑渐变。
    stripe = fallback.crop((0, 0, 1, fallback.height))
    assert len(stripe.getcolors(stripe.height)) > 12


def test_long_titles_and_step_limit(labels):
    data = _plan()
    base = data.steps[0]
    rows = [replace(base, step_no=n, title=("长曲名\n" * 400 if n == 1 else f"歌曲{n}"))
            for n in range(1, 12)]
    plan = replace(data, steps=rows, player_name="很长的玩家名" * 100)
    img = rp.render_rating_plan_card(plan)
    assert len(plan.steps) == 11 and rows[0].title.endswith("\n")
    assert any(s.startswith("长曲名") and s.endswith("...") for s in labels)
    assert "歌曲10" in labels and "歌曲11" not in labels
    assert "显示前 10 步 / 共 11 步" in labels
    assert img.height == rp.render_rating_plan_card(replace(plan, steps=rows[:10])).height


def test_fractional_chu_gain_does_not_display_as_zero(labels):
    data = _plan("chunithm", "o30")
    row = replace(data.steps[0], net_gain=0.01 / 30)
    rp.render_rating_plan_card(replace(data, reached=False, steps=[row]))
    assert "+0.000333" in labels and "当前步数上限" in labels


def test_ordered_covers_and_missing_floors(labels):
    data = _plan()
    img = rp.render_rating_plan_card(replace(data, initial_floors={}, final_floors={}),
                                     [None, Image.new("RGB", (12, 40), "green")])
    assert img.getpixel((181, rp._START + rp._PITCH + 70)) == (0, 128, 0, 255)
    assert any("— → —" in s for s in labels)


def test_render_dependency_boundary():
    src = Path(rp.__file__).read_text(encoding="utf-8")
    def allowed(name):
        return (name.split(".")[0] in sys.stdlib_module_names | {"PIL", "render"}
                or name == "data.unified")

    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            assert all(allowed(alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                assert allowed(node.module)
            elif node.level == 1:
                assert node.module  # 本包 render.* 助手
            else:
                assert node.level == 2 and node.module == "data.unified"
