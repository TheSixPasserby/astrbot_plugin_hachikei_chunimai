"""游戏贴图。缓存图像只读，所有组合操作均在新图层上完成。"""
from functools import lru_cache
from pathlib import Path

from PIL import Image


@lru_cache(maxsize=256)
def load_game_sprite(assets_dir: Path, rel_path: str) -> Image.Image | None:
    if ".." in Path(rel_path).parts or Path(rel_path).is_absolute():
        return None
    try:
        with Image.open(assets_dir / "game" / rel_path) as image:
            sprite = image.convert("RGBA")
            if Path(rel_path).name.startswith("logo_"):
                # 国服 Logo 四周有透明画布和极淡的边缘噪点。只用阈值定位，保留原始抗锯齿像素。
                bounds = sprite.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
                if bounds:
                    x0, y0, x1, y1 = bounds
                    sprite = sprite.crop((max(0, x0-3), max(0, y0-3),
                                          min(sprite.width, x1+3), min(sprite.height, y1+3)))
            return sprite
    except (OSError, ValueError):
        return None


def fit_sprite(sprite: Image.Image, max_w: int, max_h: int) -> Image.Image:
    scale = min(max_w / sprite.width, max_h / sprite.height)
    size = tuple(max(1, round(n * scale)) for n in sprite.size)
    return sprite.resize(size, Image.Resampling.LANCZOS)


def mai_course_sprite_index(course_rank: int, prober: str = "") -> int:
    if prober == "divingfish" and course_rank >= 11:
        course_rank += 1
    return max(0, min(23, course_rank))


def mai_rating_plate_key(rating: int) -> str:
    """将 maimai DX Rating 映射到 CiRCLE PLUS 官方 Rating 框文件名。"""
    val = max(0, int(rating))
    for floor, key in (
        (16000, "kiwami"),
        (15000, "rainbow"),
        (14500, "platinum"),
        (14000, "gold"),
        (13000, "silver"),
        (12000, "bronze"),
        (10000, "purple"),
        (7000, "red"),
        (4000, "yellow"),
        (2000, "green"),
        (1000, "blue"),
    ):
        if val >= floor:
            return key
    return "white"


def mai_circleplus_stars(rating: int) -> int:
    """计算 CiRCLE PLUS Rating 框右侧勋章星数（14000 起启用，每 250 分升星）。"""
    val = max(0, int(rating))
    if val < 14000:
        return 0
    if val < 14500:
        return 1 + (val - 14000) // 250
    if val < 15000:
        return 1 + (val - 14500) // 250
    if val < 16000:
        return min(4, 1 + (val - 15000) // 250)
    return min(4, 1 + (val - 16000) // 250)


def compose_mai_rating_plate(assets_dir: Path, rating: int, target_h: int = 52) -> Image.Image | None:
    """使用 CiRCLE PLUS 官方 Rating 框、原版数字图集与勋章星标合成 DX Rating 牌。"""
    val = max(0, int(rating))
    base = load_game_sprite(assets_dir, f"mai/dx_rating/{mai_rating_plate_key(val)}.png")
    num_map = load_game_sprite(assets_dir, "mai/dx_rating/number_map.png")
    if base is None or num_map is None:
        return None

    stars = mai_circleplus_stars(val)
    star_sprite = load_game_sprite(assets_dir, f"mai/dx_rating/star/{stars}.png") if stars > 0 else None

    pw, ph = base.size  # 原图 664 x 130（CiRCLE PLUS 框体右侧 600..664 预留给星标勋章）
    total_w = pw
    star_x = round(pw * (592 / 664))
    scaled_star: Image.Image | None = None
    if star_sprite is not None:
        sw = max(1, round(star_sprite.width * (ph / star_sprite.height)))
        scaled_star = star_sprite.resize((sw, ph), Image.Resampling.LANCZOS)
        total_w = max(pw, star_x + sw)

    composed = Image.new("RGBA", (total_w, ph), (0, 0, 0, 0))
    composed.alpha_composite(base, (0, 0))

    # 原版 number_map 为 4x4 网格：0..9 按行排列，右对齐绘制到 5 个数字槽位
    uw, uh = num_map.width // 4, num_map.height // 4
    digits_str = str(val)[-5:]
    # 实测 664x130 底框 5 槽区为 x=313..570 (每格 51.6px), y=30..107
    slot_x0 = pw * (313 / 664)
    slot_w = pw * (258 / 664) / 5.0
    slot_cy = ph * (68.5 / 130)
    digit_h = max(1, round(ph * (62 / 130)))
    digit_w = max(1, round(digit_h * (uw / uh)))

    start_slot = 5 - len(digits_str)
    for idx, ch in enumerate(digits_str):
        d = ord(ch) - 48
        if not (0 <= d <= 9):
            continue
        cell = num_map.crop(((d % 4) * uw, (d // 4) * uh, (d % 4 + 1) * uw, (d // 4 + 1) * uh))
        glyph = cell.resize((digit_w, digit_h), Image.Resampling.LANCZOS)
        gx = round(slot_x0 + (start_slot + idx + 0.5) * slot_w - digit_w / 2)
        gy = round(slot_cy - digit_h / 2)
        composed.alpha_composite(glyph, (gx, gy))

    if scaled_star is not None:
        composed.alpha_composite(scaled_star, (star_x, 0))

    out_w = max(1, round(total_w * (target_h / ph)))
    return composed.resize((out_w, target_h), Image.Resampling.LANCZOS)


def chu_rating_num_key(rating: float) -> str:
    """将 CHUNITHM Rating 映射到官方数字图集档位（含 17.00+ kiwami）。"""
    for floor, key in (
        (17.00, "kiwami"),
        (16.00, "rainbow"),
        (15.25, "platinum"),
        (14.50, "gold"),
        (13.25, "silver"),
        (12.00, "bronze"),
    ):
        if rating >= floor:
            return key
    return "white"


def compose_chu_rating_sprite(assets_dir: Path, rating: float, target_h: int = 38) -> Image.Image | None:
    """使用 CHUNITHM 官方数字图集拼装原版 RATING + 数值贴图（含 17.00+ kiwami）。"""
    sheet = load_game_sprite(assets_dir, f"chu/rating_num/{chu_rating_num_key(rating)}.png")
    if sheet is None:
        return None
    uw, uh = sheet.width // 4, sheet.height // 4  # 96x96 -> 24x24
    word = sheet.crop((0, 3 * uh, 3 * uw, 4 * uh))

    text = f"{max(0.0, float(rating)):.2f}"
    glyphs: list[tuple[Image.Image, int]] = []
    for ch in text:
        if ch == ".":
            cell = sheet.crop((2 * uw, 2 * uh, 3 * uw, 3 * uh))
            glyphs.append((cell, round(uw * 0.45)))
        elif "0" <= ch <= "9":
            d = ord(ch) - 48
            cell = sheet.crop(((d % 4) * uw, (d // 4) * uh, (d % 4 + 1) * uw, (d // 4 + 1) * uh))
            glyphs.append((cell, round(uw * 0.72)))

    num_w = sum(adv for _, adv in glyphs) + round(uw * 0.30)
    gap = round(uw * 0.45)
    raw = Image.new("RGBA", (word.width + gap + num_w, uh), (0, 0, 0, 0))
    raw.alpha_composite(word, (0, 0))
    cur_x = word.width + gap
    for g, adv in glyphs:
        raw.alpha_composite(g, (cur_x, 0))
        cur_x += adv

    out_w = max(1, round(raw.width * (target_h / uh)))
    return raw.resize((out_w, target_h), Image.Resampling.LANCZOS)


def compose_dx_stars_sprite(assets_dir: Path, stars: int, star_size: int = 16) -> Image.Image | None:
    if stars <= 0:
        return None
    stars = min(stars, 5)
    star = load_game_sprite(assets_dir, f"mai/dx_star/{(stars + 1) // 2}.png")
    if star is None:
        return None
    star = fit_sprite(star, star_size, star_size)
    strip = Image.new("RGBA", (stars * star_size, star_size))
    for i in range(stars):
        strip.alpha_composite(star, (i * star_size, 0))
    return strip


def compose_chu_class_emblem(assets_dir: Path, base: int, medal: int, target_h: int = 40) -> Image.Image | None:
    bar = load_game_sprite(assets_dir, f"chu/class_base/{base}.png")
    badge = load_game_sprite(assets_dir, f"chu/class_medal/{medal}.png")
    if not bar or not badge:
        return None
    emblem = Image.new("RGBA", (bar.width, badge.height))
    emblem.alpha_composite(bar, (0, (badge.height - bar.height) // 2))
    emblem.alpha_composite(badge, ((bar.width - badge.width) // 2, 0))
    return fit_sprite(emblem, target_h * 2, target_h)


def chu_trophy_index(color: str) -> int:
    return {"bronze": 1, "silver": 2, "gold": 3, "platina": 4, "platinum": 4,
            "rainbow": 5, "staff": 6, "blue": 6, "p_rainbow": 7, "penguin": 8}.get(color.lower(), 0)


def chu_rating_word_key(rating: float) -> str:
    # 与 badges 的矢量 Rating 牌共用分档，银色文件名为 sliver。
    for floor, key in ((16, "rainbow"), (15.25, "platinum"), (14.5, "gold"),
                       (13.25, "sliver"), (12, "bronze"), (10, "murasaki"),
                       (7, "red"), (4, "orange")):
        if rating >= floor:
            return key
    return "green"
