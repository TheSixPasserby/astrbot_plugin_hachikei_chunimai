"""官方贴图、分档与成绩卡合成。"""
from PIL import Image, ImageChops

from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore
from astrbot_plugin_hachikei_chunimai.render import b30, b50, sprites
from astrbot_plugin_hachikei_chunimai.render.badges import format_course_label
from astrbot_plugin_hachikei_chunimai.render.canvas import ASSETS_DIR


def test_course_index():
    for rank in range(24):
        assert sprites.mai_course_sprite_index(rank, "lxns") == rank
        idx = sprites.mai_course_sprite_index(rank, "divingfish")
        assert idx == (rank if rank <= 10 else min(rank + 1, 23))
    assert [format_course_label(i) for i in (11, 12, 13, 21, 22, 23)] == [
        "真传", "真初段", "真二段", "真十段", "真皆传", "里皆传"
    ]


def test_sprites_and_missing_assets(tmp_path):
    assert sprites.compose_dx_stars_sprite(ASSETS_DIR, 0) is None
    for n in range(1, 6):
        strip = sprites.compose_dx_stars_sprite(ASSETS_DIR, n)
        assert strip.size == (16*n, 16)
        star = sprites.load_game_sprite(ASSETS_DIR, f"mai/dx_star/{[1, 1, 2, 2, 3][n-1]}.png")
        assert strip.crop((0, 0, 16, 16)).tobytes() == sprites.fit_sprite(star, 16, 16).tobytes()
    assert sprites.compose_chu_class_emblem(ASSETS_DIR, 6, 4).height == 40
    assert sprites.compose_chu_class_emblem(tmp_path, 6, 4) is None
    assert sprites.compose_dx_stars_sprite(tmp_path, 5) is None
    assert sprites.load_game_sprite(tmp_path, "chu/logo_2027.png") is None
    assert sprites.load_game_sprite(ASSETS_DIR, "chu/logo_2027.png") is not None
    assert sprites.load_game_sprite(ASSETS_DIR, "mai/logo_2027.png") is not None


def test_circleplus_rating_plates_and_chu_rating_sprites(tmp_path):
    assert [
        (r, sprites.mai_rating_plate_key(r), sprites.mai_circleplus_stars(r))
        for r in (500, 12000, 14000, 14250, 14500, 14750, 15000, 15500, 15750, 16000, 16500, 16750, 17200)
    ] == [
        (500, "white", 0),
        (12000, "bronze", 0),
        (14000, "gold", 1),
        (14250, "gold", 2),
        (14500, "platinum", 1),
        (14750, "platinum", 2),
        (15000, "rainbow", 1),
        (15500, "rainbow", 3),
        (15750, "rainbow", 4),
        (16000, "kiwami", 1),
        (16500, "kiwami", 3),
        (16750, "kiwami", 4),
        (17200, "kiwami", 4),
    ]
    plate_low = sprites.compose_mai_rating_plate(ASSETS_DIR, 12500, target_h=52)
    plate_kiwami = sprites.compose_mai_rating_plate(ASSETS_DIR, 16026, target_h=52)
    assert plate_low is not None and plate_low.height == 52
    assert plate_kiwami is not None and plate_kiwami.height == 52
    assert plate_kiwami.width > plate_low.width  # 14000+ 附带 CiRCLE PLUS 右侧勋章星标
    assert sprites.compose_mai_rating_plate(tmp_path, 16026) is None

    for val, key in ((11.0, "white"), (12.5, "bronze"), (13.8, "silver"), (14.9, "gold"), (15.5, "platinum"), (16.5, "rainbow"), (17.05, "kiwami")):
        assert sprites.chu_rating_num_key(val) == key
        sp = sprites.compose_chu_rating_sprite(ASSETS_DIR, val, target_h=40)
        assert sp is not None and sp.height == 40
    assert sprites.compose_chu_rating_sprite(tmp_path, 17.05) is None


def test_chu_tiers():
    assert [sprites.chu_rating_word_key(v) for v in (0, 4, 7, 10, 12, 13.25, 14.5, 15.25, 16)] == [
        "green", "orange", "red", "murasaki", "bronze", "sliver", "gold", "platinum", "rainbow"
    ]
    assert [sprites.chu_trophy_index(k) for k in ("platina", "platinum", "blue", "p_rainbow")] == [4, 4, 6, 7]


def test_mai_themes_and_personalization():
    backgrounds = set()
    plate = Image.new("RGB", (720, 116), "red")
    frame = Image.new("RGBA", (1080, 452), "blue")
    for theme in ("circle", "prism", "magical"):
        meta = b50.B50PlayerMeta(theme=theme, frame=frame, nameplate=plate, ap_only=True)
        img = b50.render_b50("玩家", 15000, [], {}, meta=meta)
        assert img.width == 1800 and img.getpixel((51, 129))[0] > 240
        assert img.getpixel((8, 60))[2] > 170
        backgrounds.add(img.crop((0, 400, 100, 500)).tobytes())
    assert len(backgrounds) == 3


def test_chu_frames_and_worlds_end():
    scores = [UnifiedScore(i, "测试", i, score=1009450) for i in range(6)]
    plate = Image.new("RGB", (576, 228), "red")
    img = b30.render_b30("玩家", 17, [("B30", scores)], {}, meta=b30.B30PlayerMeta(nameplate=plate))
    assert img.getpixel((51, 129))[0] > 180
    for i in range(6):
        x, y = 38 + i % 5 * 348, 348 + i // 5 * 155
        frame = sprites.load_game_sprite(ASSETS_DIR, f"chu/frame/{min(4,i)}.png").resize((332,141), Image.Resampling.LANCZOS)
        assert img.getpixel((x+218, y+33)) == frame.getpixel((218, 33))
        label = img.crop((x+230, y+45, x+320, y+64)).convert("RGB")
        original = frame.crop((230, 45, 320, 64)).convert("RGB")
        assert bool(ImageChops.difference(label, original).getbbox()) == (i == 5)


def test_logo_trims_faint_padding_without_clipping_edges(tmp_path):
    game = tmp_path / "game"
    game.mkdir()
    image = Image.new("RGBA", (80, 50), (0, 0, 0, 3))
    image.paste("white", (25, 10, 55, 40))
    image.putpixel((24, 20), (240, 10, 30, 7))
    image.save(game / "logo_test.png")
    image.save(game / "plate.png")

    logo = sprites.load_game_sprite(tmp_path, "logo_test.png")
    assert logo.size == (36, 36)
    assert logo.getpixel((2, 13)) == image.getpixel((24, 20))
    assert sprites.load_game_sprite(tmp_path, "plate.png").size == image.size
