"""分表公共底图、难度框及无损输出的回归检查。"""

import base64
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pytest
from PIL import Image, ImageDraw

from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore
from astrbot_plugin_hachikei_chunimai.render import b30, b50
from astrbot_plugin_hachikei_chunimai.render.image_utils import image_to_base64


@pytest.mark.parametrize("chu", [False, True])
def test_public_background_isolated_between_players(chu):
    render = b30.render_b30 if chu else b50.render_b50
    meta = b30.B30PlayerMeta if chu else b50.B50PlayerMeta

    def run(color):
        cover = Image.new("RGB", (96, 96), color)
        avatar = Image.new("RGB", (180, 180), color)
        score = UnifiedScore(123, color, 3, score=1009000, achievements=100.5, rating=15)
        image = render(color, 15, [("Best", [score])], {123: cover}, meta=meta(avatar=avatar))
        # 不比较带当前分钟的页脚。
        pixels = image.crop((0, 0, image.width, 500)).tobytes()
        image.paste("black", (0, 0, image.width, image.height))
        image.close()
        return pixels

    red, blue = run("red"), run("blue")
    assert red != blue
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(run, ["blue", "red"])) == [blue, red]


def test_custom_frame_does_not_replace_background():
    blank = b50.B50PlayerMeta()
    original = b50._build_background(1800, 620, blank)
    frame = Image.new("RGBA", (100, 50), "red")
    custom = b50._build_background(1800, 620, b50.B50PlayerMeta(frame=frame))
    assert custom.getpixel((8, 60)) != original.getpixel((8, 60))
    assert b50._build_background(1800, 620, blank).tobytes() == original.tobytes()


def test_large_png_keeps_alpha_and_pixels():
    image = Image.new("RGBA", (1000, 1000), (15, 85, 46, 92))
    ImageDraw.Draw(image).ellipse((2, 3, 998, 999), fill="white")
    with Image.open(BytesIO(base64.b64decode(image_to_base64(image)))) as output:
        assert output.mode == image.mode
        assert output.tobytes() == image.tobytes()


@pytest.mark.parametrize("text,size,width", [("100.5000%", 24, 131), ("1,010,000", 22, 100)])
def test_score_font_fits_with_fallback(monkeypatch, text, size, width):
    from astrbot_plugin_hachikei_chunimai.render import font

    assert font.get_score_font(size).getname()[0] == "Chakra Petch"
    assert font.fit_score_font(text, size, width).getlength(text) <= width
    fallback = font.get_num_font(size)
    font.get_score_font.cache_clear()
    try:
        original = font._load_first
        monkeypatch.setattr(font, "_load_first", lambda family, *args:
                            None if family == "score" else original(family, *args))
        assert font.get_score_font(size) is fallback
        assert font.fit_score_font(text, size, width).getlength(text) <= width
    finally:
        font.get_score_font.cache_clear()
