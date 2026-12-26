"""共享高分辨率分表画布原语（供 maimai B50 与 CHUNITHM B30 复用）。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Sequence

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from .badges import make_gradient_rect, render_rank_badge
from .font import get_font, get_num_font, get_score_font
from .sprites import compose_chu_rating_sprite, compose_mai_rating_plate, fit_sprite, load_game_sprite

ASSETS_DIR = Path(__file__).resolve().parent / "assets"


@lru_cache(maxsize=16)
def load_asset_image(assets_dir: Path, filename: str) -> Image.Image | None:
    """从指定素材目录读取 RGB 图片并缓存；缺失或损坏时返回 None。"""
    p = assets_dir / filename
    if not p.exists():
        return None
    try:
        with Image.open(p) as im:
            return im.convert("RGB")
    except OSError:
        return None


def tint_color(
    rgb: tuple[int, int, int],
    base_rgb: tuple[int, int, int],
    ratio: float,
) -> tuple[int, int, int, int]:
    """将主色按比例与底色混合得到实色（Alpha=255），避免 RGBA 直接覆写破坏透明度。"""
    r = max(0.0, min(1.0, float(ratio)))
    return (
        int(base_rgb[0] * (1.0 - r) + rgb[0] * r),
        int(base_rgb[1] * (1.0 - r) + rgb[1] * r),
        int(base_rgb[2] * (1.0 - r) + rgb[2] * r),
        255,
    )


def tint_white(rgb: tuple[int, int, int], ratio: float) -> tuple[int, int, int, int]:
    return tint_color(rgb, (255, 255, 255), ratio)


def tint_dark(
    rgb: tuple[int, int, int],
    ratio: float,
    base: tuple[int, int, int] = (18, 28, 54),
) -> tuple[int, int, int, int]:
    return tint_color(rgb, base, ratio)


def round_clip(im: Image.Image, size: tuple[int, int], radius: int) -> Image.Image:
    """等比裁切缩放至指定尺寸并应用抗锯齿圆角遮罩。"""
    fitted = im.convert("RGBA")
    if fitted.size != size:
        fitted = ImageOps.fit(fitted, size, method=Image.Resampling.LANCZOS)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], radius=radius, fill=255)
    fitted.putalpha(ImageChops.multiply(fitted.getchannel("A"), mask))
    return fitted


def truncate_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> str:
    """二分截断文本以适配像素宽度限制。"""
    if draw.textlength(text, font=font) <= max_width:
        return text
    ellipsis = "..."
    if draw.textlength(ellipsis, font=font) > max_width:
        return ""
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if draw.textlength(text[:mid] + ellipsis, font=font) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return (text[:lo] + ellipsis) if lo > 0 else ellipsis


def draw_frosted_panel(
    canvas: Image.Image,
    box: tuple[int, int, int, int],
    *,
    radius: int = 20,
    fill: tuple[int, int, int, int] = (255, 255, 255, 214),
    outline: tuple[int, int, int, int] = (255, 255, 255, 245),
    shadow_color: tuple[int, int, int] = (30, 58, 138),
    shadow_alpha: int = 34,
    border_width: int = 2,
) -> None:
    """在独立透明图层绘制磨砂卡片及柔和投影后 alpha_composite 至主画布。"""
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    overlay = Image.new("RGBA", (w + 16, h + 16), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rounded_rectangle([8, 12, w + 8, h + 12], radius=radius, fill=(*shadow_color, shadow_alpha))
    od.rounded_rectangle([8, 6, w + 8, h + 6], radius=radius, fill=fill, outline=outline, width=border_width)
    canvas.alpha_composite(overlay, (x1 - 8, y1 - 6))


def build_layered_background(
    width: int,
    height: int,
    *,
    raw_bg: Image.Image | None,
    raw_banner: Image.Image | None,
    fallback_stops: Sequence[tuple[int, int, int]],
    veil_rgba: tuple[int, int, int, int],
    banner_max_h: int = 300,
    banner_alpha: int = 235,
) -> Image.Image:
    """构建带顶部羽化横幅与柔和雾层的全图背景（素材缺失时无缝回退为渐变）。"""
    if raw_bg is not None:
        if raw_bg.size == (width, height):
            bg = raw_bg.convert("RGBA")
        else:
            bg = ImageOps.fit(raw_bg, (width, height), method=Image.Resampling.LANCZOS)
            if bg.mode != "RGBA":
                bg = bg.convert("RGBA")
    else:
        bg = make_gradient_rect(width, height, fallback_stops, angle="v")

    banner_h = min(banner_max_h, max(200, int(height * 0.14)))
    if raw_banner is not None:
        banner = ImageOps.fit(raw_banner, (width, banner_h), method=Image.Resampling.LANCZOS).convert("RGBA")
        fade_h = min(88, banner_h // 2)
        alpha = np.full((banner_h, width), banner_alpha, dtype=np.uint8)
        alpha[banner_h - fade_h :] = np.linspace(banner_alpha, 0, fade_h, dtype=np.uint8)[:, None]
        banner.putalpha(ImageChops.multiply(banner.getchannel("A"), Image.fromarray(alpha)))
        bg.alpha_composite(banner, (0, 0))

    veil = Image.new("RGBA", (width, height), veil_rgba)
    return Image.alpha_composite(bg, veil)


def draw_score_section(canvas, x, y, width, title, stats, *, levels, color, dark=False):
    """固定宽度的统计栏。长筛选条件只在标题区截断。"""
    end = width - x
    fg = "#f4fbff" if dark else "#172c52"
    sub = "#bdd1ed" if dark else "#506687"
    draw_frosted_panel(canvas, (x, y, end, y+54), radius=14,
                       fill=(13, 23, 50, 248) if dark else (255, 255, 255, 247),
                       outline=(87, 126, 176, 200) if dark else (255, 255, 255, 255))
    d = ImageDraw.Draw(canvas)
    font = get_font(24, True)
    title = truncate_text(d, " ".join(title.split()), font, end-x-850)
    edge = x + max(332, round(d.textlength(title, font)) + 78)
    d.rounded_rectangle((x+4, y+4, edge-25, y+50), 11, fill=color)
    d.polygon([(edge-42,y+4), (edge,y+4), (edge-24,y+50), (edge-42,y+50)], fill=color)
    for offset in (8, 20):
        d.line((edge+offset,y+6,edge+offset-22,y+48), fill=color, width=5)
    d.text((x+24, y+26), title, fill="#101d37" if dark else "white", font=font, anchor="lm")
    # 常规短标题右侧显示本分区的难度构成。自定义长标题优先保留筛选条件。
    names = ("BAS", "ADV", "EXP", "MAS", "ULT", "WE") if dark else ("BAS", "ADV", "EXP", "MAS", "Re:M")
    colors = ("#12ad75", "#ed9515", "#ed4167", "#9b60e7", "#f84165" if dark else "#e15aca", "#34c5dc")
    counts = [(i, levels.count(i)) for i in range(len(names)) if i in levels]
    pitch = 88 if len(counts) == 6 else 98
    if edge + 40 + pitch*len(counts) < end - 784:
        for j, (level, count) in enumerate(counts):
            tx = edge + 40 + pitch*j
            d.rounded_rectangle((tx, y+17, tx+6, y+37), 3, fill=colors[level])
            d.text((tx+13, y+27), names[level], fill=sub, font=get_font(15, True), anchor="lm")
            d.text((tx+pitch-12, y+27), str(count), fill=fg, font=get_num_font(17), anchor="rm")
    for i, (label, value) in enumerate(reversed(stats)):
        right = end - 24 - 196*i
        d.text((right-158, y+27), label, fill=sub, font=get_font(17, True), anchor="lm")
        d.text((right, y+27), value, fill=fg, font=get_score_font(26), anchor="rm")
        if i:
            d.line((right+19,y+14,right+19,y+40), fill=sub)
    return 54


def tiled_background(raw, width, height):
    """横版背景按宽度缩放后镜像接缝，竖图由画布统一裁切。"""
    if raw is None or raw.width <= raw.height:
        return raw
    tile = raw.resize((width, round(width * raw.height / raw.width)), Image.Resampling.LANCZOS)
    result = Image.new("RGBA", (width, height))
    flipped = tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    for i, y in enumerate(range(0, height, tile.height)):
        result.paste(flipped if i % 2 else tile, (0, y))
    return result


def draw_ambient_card_base(
    canvas: Image.Image,
    x: int,
    y: int,
    w: int,
    h: int,
    *,
    diff_color: tuple[int, int, int],
    diff_border: tuple[int, int, int, int],
    cover: Image.Image | None,
    base_fill: tuple[int, int, int, int] = (255, 255, 255, 236),
    blur_alpha_min: int = 10,
    blur_alpha_max: int = 48,
    shadow_rgba: tuple[int, int, int, int] = (15, 23, 42, 26),
    radius: int = 16,
    accent_bar_color: tuple[int, int, int, int] | None = None,
) -> None:
    """绘制带右侧封面氛围模糊、左侧发光难度色条与柔和投影的单曲卡片底板。"""
    card = Image.new("RGBA", (w, h), base_fill)

    if cover is not None:
        blur_bg = ImageOps.fit(cover.convert("RGBA"), (w, h), method=Image.Resampling.BILINEAR)
        blur_bg = blur_bg.filter(ImageFilter.GaussianBlur(radius=14))
        arr = np.array(blur_bg, dtype=np.uint8)
        alpha_grad = np.linspace(blur_alpha_min, blur_alpha_max, w, dtype=np.uint8)[None, :]
        arr[:, :, 3] = alpha_grad
        card.alpha_composite(Image.fromarray(arr))

    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    card.putalpha(ImageChops.multiply(card.getchannel("A"), mask))

    cd = ImageDraw.Draw(card)
    bar_fill = accent_bar_color if accent_bar_color is not None else (*diff_color, 255)
    cd.rounded_rectangle([4, 8, 11, h - 9], radius=4, fill=bar_fill)
    cd.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, outline=diff_border, width=2)

    shadow = Image.new("RGBA", (w + 10, h + 10), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([5, 7, w + 5, h + 7], radius=radius, fill=shadow_rgba)
    canvas.alpha_composite(shadow, (x - 5, y - 3))
    canvas.alpha_composite(card, (x, y))


def draw_footer_bar(
    canvas: Image.Image,
    width: int,
    total_h: int,
    footer_h: int,
    margin: int,
    *,
    left_text: str,
    right_text: str,
    bg_fill: tuple[int, int, int, int],
    border_color: tuple[int, int, int, int],
    left_color: tuple[int, int, int, int],
    right_color: tuple[int, int, int, int],
) -> None:
    """使用独立透明图层叠加半透明页脚栏，避免直接覆写 RGBA 主画布 Alpha。"""
    fy = total_h - footer_h
    overlay = Image.new("RGBA", (width, footer_h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rectangle([0, 0, width, footer_h], fill=bg_fill)
    od.line([(0, 0), (width, 0)], fill=border_color, width=2)
    od.text((margin, footer_h // 2), left_text, font=get_font(15, bold=False), fill=left_color, anchor="lm")
    od.text((width - margin, footer_h // 2), right_text, font=get_font(15, bold=True), fill=right_color, anchor="rm")
    canvas.alpha_composite(overlay, (0, fy))


def place_sprite(canvas, sprite, x, y, w, h):
    """按比例居中贴入指定区域。"""
    if sprite is not None:
        image = fit_sprite(sprite, w, h)
        canvas.alpha_composite(image, (x + (w - image.width) // 2, y + (h - image.height) // 2))


def draw_profile(canvas, x, w, plate, avatar, *, dark=False):
    tint = (12, 20, 49, 165) if dark else (255, 255, 255, 75)
    draw_frosted_panel(canvas, (x, 18, x+w, 258), fill=tint)
    if plate:
        panel = round_clip(plate, (w-4, 236), 18)
        veil = Image.new("RGBA", panel.size, tint)
        if dark:
            ramp = np.interp(np.arange(panel.width), [0, 190, 250, w-215, w], [35, 60, 195, 195, 60])
            veil.putalpha(Image.fromarray(ramp.astype("uint8")[None, :]).resize(panel.size))
        panel.alpha_composite(veil)
        canvas.alpha_composite(round_clip(panel, panel.size, 18), (x+2, 20))
    draw_frosted_panel(canvas, (x+22, 47, x+204, 229), fill=(255, 255, 255, 255), shadow_alpha=75)
    canvas.alpha_composite(round_clip(avatar, (174, 174), 16), (x+26, 51))


def draw_rating_table(canvas, x, w, rows, floor, load, *, dark=False):
    """两款游戏共享的五档评级表。rows 为定数及对应的五个 Rating。"""
    ink, muted, highlight, base = (
        ("#edfbff", "#c5d5f1", "#31568b", (12, 22, 55, 232)) if dark
        else ("#153a78", "#587090", "#d9ebff", (255, 255, 255, 241))
    )
    draw_frosted_panel(canvas, (x, 18, x+w, 258), fill=base)
    draw = ImageDraw.Draw(canvas)
    step = (w-20) // 6
    for col, key in enumerate(("", "sp", "ss", "ssp", "sss", "sssp")):
        cx = x + 10 + col*step + step//2
        if col:
            rank = load(f"rank/{key}.png") or render_rank_badge(key)
            place_sprite(canvas, rank, cx-52, 24, 104, 38)
        else:
            draw.text((cx, 43), "定数", font=get_font(18, bold=True), fill=ink, anchor="mm")
        for i, (ds, values) in enumerate(rows):
            cy = 82 + 37*i
            better = col > 0 and values[col-1] > floor
            if better:
                draw.rounded_rectangle((cx-step//2+2, cy-17, cx+step//2-2, cy+16), 8, fill=highlight)
            label = f"{ds:.1f}" if not col else format(values[col-1], ".2f" if dark else "d")
            draw.text((cx, cy), label, font=get_score_font(22),
                      fill=ink if better or not col else muted, anchor="mm")


def draw_player_banner(canvas, assets, *, dark, avatar, name, rating, title, tags, caption):
    """画像和分池诊断共用的 1280px 玩家栏，头像、名字与档位分别限宽。"""

    base, end = ("#101733", "#334080") if dark else ("#fffaff", "#c8eeff")
    ink, accent = ("#ffffff", "#6ff9ee") if dark else ("#192958", "#1457ae")
    band = ImageOps.colorize(Image.linear_gradient("L").rotate(90), base, end).resize((1224, 188))
    art = ImageDraw.Draw(band)
    line = "#425793" if dark else "#ffffff"
    for r in (118, 140, 146, 185):
        art.ellipse((1120-r, 90-r, 1120+r, 90+r), outline=line, width=3)
    for x, color in ((681, accent), (695, "#19244f" if dark else "#ffffff")):
        art.polygon([(x, 0), (x+360, 0), (x+280, 188), (x-80, 188)], fill=color)
    canvas.alpha_composite(round_clip(band, band.size, 24), (28, 24))
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle((52, 49, 190, 187), 29, fill="#273865" if dark else "white", outline=accent, width=3)
    if avatar is None:
        avatar = load_game_sprite(assets, "chu/char_default.png" if dark else "mai/icon_default.png")
    if avatar is not None:
        canvas.alpha_composite(round_clip(avatar, (126, 126), 21), (58, 55))
    else:
        d.text((121, 118), name.strip()[:1] or "♪", font=get_font(48, True), anchor="mm", fill=accent)
    d.text((216, 60), title, font=get_font(18, True), fill=accent, anchor="lm")
    font = get_font(41, True)
    label = truncate_text(d, " ".join(name.split()) or "玩家", font, 424)
    d.text((214, 109), label, font=font, anchor="lm", fill=ink)
    x = 215
    font = get_font(16, True)
    for tag in tags:
        if x > 560:
            break
        tag = truncate_text(d, " ".join(tag.split()), font, min(200, 593-x))
        length = round(d.textlength(tag, font=font)) + 22
        d.rounded_rectangle((x, 149, x+length, 182), 10, fill="#304571" if dark else "#d8e9ff")
        d.text((x+11, 165), tag, font=font, fill=ink, anchor="lm")
        x += length + 7
    plate = None
    if dark and rating >= 0:
        plate = compose_chu_rating_sprite(assets, rating, 48)
    elif not dark and 0 <= rating <= 99999 and rating == int(rating):
        plate = compose_mai_rating_plate(assets, int(rating), 66)
    if plate is not None:
        place_sprite(canvas, plate, 708, 68, 303, 61)
    else:
        value = f"{rating:.2f}" if dark else f"{rating:g}"
        d.text((858, 98), f"RATING  {value}", font=get_num_font(28), fill=ink, anchor="mm")
    d.text((848, 156), caption, font=get_font(20, True), fill=ink, anchor="mm")
    logo = load_game_sprite(assets, ("chu" if dark else "mai") + "/logo_2027.png")
    if logo is not None:
        place_sprite(canvas, logo, 1028, 40, 213, 156)
    else:
        d.text((1142, 118), "X-VERSE-X" if dark else "CiRCLE", font=get_num_font(23), fill=ink, anchor="mm")
