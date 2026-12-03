"""3x 超采样矢量徽章与街机元素绘制库（Rating 框、段位、评级、FC/FS、DX 星标、默认头像）。"""

from __future__ import annotations

from functools import lru_cache
from typing import Sequence

import numpy as np
from PIL import Image, ImageDraw

from .font import get_font, get_num_font

_SUPERSAMPLE = 3

# --- 官方 11 档 maimai DX Rating 配色：(下限, 主渐变 stops, 描边色, 字色) ---
_RATING_TIERS: tuple[tuple[int, tuple[tuple[int, int, int], ...], tuple[int, int, int, int], tuple[int, int, int, int]], ...] = (
    (15000, ((255, 110, 178), (255, 198, 92), (105, 224, 195), (96, 165, 250), (192, 132, 252)), (255, 255, 255, 240), (35, 28, 66, 255)),
    (14500, ((236, 243, 255), (206, 224, 252), (242, 246, 255)), (255, 255, 255, 240), (42, 56, 88, 255)),
    (14000, ((253, 224, 71), (245, 158, 11), (252, 211, 77)), (255, 248, 210, 240), (88, 42, 6, 255)),
    (13000, ((226, 232, 240), (148, 163, 184), (203, 213, 225)), (248, 250, 252, 235), (30, 41, 59, 255)),
    (12000, ((224, 159, 103), (180, 108, 62), (217, 147, 94)), (255, 229, 204, 225), (255, 255, 255, 255)),
    (10000, ((168, 85, 247), (124, 58, 237), (192, 132, 252)), (243, 232, 255, 230), (255, 255, 255, 255)),
    (7000, ((244, 63, 94), (225, 29, 72), (251, 113, 133)), (255, 228, 230, 230), (255, 255, 255, 255)),
    (4000, ((250, 204, 21), (234, 179, 8), (253, 224, 71)), (254, 249, 195, 235), (82, 48, 5, 255)),
    (2000, ((52, 211, 153), (16, 185, 129), (110, 231, 183)), (209, 250, 229, 230), (255, 255, 255, 255)),
    (1000, ((56, 189, 248), (14, 165, 233), (125, 211, 252)), (224, 242, 254, 235), (255, 255, 255, 255)),
    (0, ((248, 250, 252), (226, 232, 240), (241, 245, 249)), (203, 213, 225, 240), (51, 65, 85, 255)),
)

# --- 段位中文标签 ---
_CN_NUM = ("", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十")


def format_course_label(course_rank: int) -> str:
    """将水鱼/落雪的整数段位编号转换为中文段位名。"""
    if course_rank <= 0:
        return ""
    if 1 <= course_rank <= 10:
        return f"{_CN_NUM[course_rank]}段"
    if 11 <= course_rank <= 20:
        return f"真{_CN_NUM[course_rank - 10]}段"
    if course_rank == 21:
        return "真皆传"
    if course_rank == 22:
        return "里皆传"
    return f"段位 {course_rank}"


def make_gradient_rect(
    width: int,
    height: int,
    stops: Sequence[tuple[int, int, int]],
    *,
    angle: str = "h",
    radius: int = 0,
    glossy: bool = False,
    border_color: tuple[int, int, int, int] | None = None,
    border_width: int = 0,
) -> Image.Image:
    """基于 NumPy 快速构造平滑多色渐变 RGBA 圆角矩形。"""
    w = max(1, int(width))
    h = max(1, int(height))
    n = len(stops)
    if n == 0:
        stops = ((255, 255, 255),)
        n = 1

    if n == 1:
        rgb = np.zeros((h, w, 3), dtype=np.uint8)
        rgb[:, :] = stops[0]
    else:
        if angle == "v":
            t = np.linspace(0.0, 1.0, h)[:, None]
        elif angle == "d":
            tx = np.linspace(0.0, 1.0, w)[None, :]
            ty = np.linspace(0.0, 1.0, h)[:, None]
            t = 0.65 * tx + 0.35 * ty
        else:
            t = np.linspace(0.0, 1.0, w)[None, :]

        xp = np.linspace(0.0, 1.0, n)
        r = np.interp(t, xp, [s[0] for s in stops])
        g = np.interp(t, xp, [s[1] for s in stops])
        b = np.interp(t, xp, [s[2] for s in stops])
        rgb = np.broadcast_to(np.stack([r, g, b], axis=-1), (h, w, 3)).astype(np.uint8).copy()

    if glossy:
        top_h = max(1, int(h * 0.48))
        alpha_curve = np.linspace(88, 12, top_h, dtype=np.float32)[:, None, None]
        rgb[:top_h] = np.clip(
            rgb[:top_h].astype(np.float32) * (1.0 - alpha_curve / 255.0) + alpha_curve,
            0,
            255,
        ).astype(np.uint8)

    rgba = np.dstack([rgb, np.full((h, w), 255, dtype=np.uint8)])
    img = Image.fromarray(rgba, mode="RGBA")

    if radius > 0:
        mask = Image.new("L", (w, h), 0)
        md = ImageDraw.Draw(mask)
        md.rounded_rectangle([0, 0, w - 1, h - 1], radius=min(radius, w // 2, h // 2), fill=255)
        img.putalpha(mask)

    if border_color and border_width > 0:
        bd = ImageDraw.Draw(img)
        bd.rounded_rectangle(
            [border_width // 2, border_width // 2, w - 1 - border_width // 2, h - 1 - border_width // 2],
            radius=max(0, min(radius, w // 2, h // 2)),
            outline=border_color,
            width=border_width,
        )

    return img


def _draw_centered_text(
    img: Image.Image,
    text: str,
    font,
    fill: tuple[int, int, int, int],
    *,
    shadow: tuple[int, int, int, int] | None = None,
    shadow_offset: tuple[int, int] = (0, 2),
    outline: tuple[int, int, int, int] | None = None,
    outline_w: int = 0,
    y_bias: int = 0,
) -> None:
    draw = ImageDraw.Draw(img)
    cx, cy = img.width // 2, img.height // 2 + y_bias
    if shadow is not None:
        draw.text((cx + shadow_offset[0], cy + shadow_offset[1]), text, font=font, fill=shadow, anchor="mm")
    draw.text(
        (cx, cy),
        text,
        font=font,
        fill=fill,
        anchor="mm",
        stroke_width=outline_w if outline else 0,
        stroke_fill=outline if outline else None,
    )


def _finalize_ss(ss_img: Image.Image, scale: int = _SUPERSAMPLE) -> Image.Image:
    return ss_img.resize(
        (max(1, ss_img.width // scale), max(1, ss_img.height // scale)),
        Image.Resampling.LANCZOS,
    )


@lru_cache(maxsize=64)
def render_rating_plate(rating: int, width: int = 216, height: int = 50) -> Image.Image:
    """绘制按 maimai DX 11 档标准动态配色的立体 DX Rating 框。"""
    s = _SUPERSAMPLE
    w, h = width * s, height * s
    val = max(0, int(rating))

    stops, border, text_fill = _RATING_TIERS[-1][1:]
    for threshold, tier_stops, tier_border, tier_text in _RATING_TIERS:
        if val >= threshold:
            stops, border, text_fill = tier_stops, tier_border, tier_text
            break

    plate = make_gradient_rect(
        w,
        h,
        stops,
        angle="d",
        radius=12 * s,
        glossy=True,
        border_color=border,
        border_width=2 * s,
    )
    draw = ImageDraw.Draw(plate)

    # 左侧小标区（深色半透明胶囊写 DX RATING）
    tag_w = int(w * 0.40)
    tag_pad = 5 * s
    draw.rounded_rectangle(
        [tag_pad, tag_pad, tag_w, h - tag_pad],
        radius=8 * s,
        fill=(15, 23, 42, 190),
    )
    tag_font = get_num_font(10 * s, bold=True)
    draw.text((tag_pad + (tag_w - tag_pad) // 2, int(h * 0.36)), "DX", font=tag_font, fill=(125, 211, 252, 255), anchor="mm")
    draw.text((tag_pad + (tag_w - tag_pad) // 2, int(h * 0.67)), "RATING", font=get_num_font(8 * s, bold=True), fill=(248, 250, 252, 240), anchor="mm")

    # 右侧 Rating 大数字
    num_font = get_num_font(23 * s, bold=True)
    num_x = tag_w + (w - tag_w - tag_pad) // 2
    num_y = h // 2
    is_light_text = text_fill[0] > 180
    if is_light_text:
        draw.text((num_x, num_y + 2 * s), str(val), font=num_font, fill=(15, 23, 42, 130), anchor="mm")
    draw.text((num_x, num_y), str(val), font=num_font, fill=text_fill, anchor="mm")

    return _finalize_ss(plate, s)


@lru_cache(maxsize=32)
def render_course_badge(course_rank: int, height: int = 34) -> Image.Image | None:
    """绘制玩家段位小徽章（初段~十段、真段位、皆传）。"""
    label = format_course_label(course_rank)
    if not label:
        return None
    width = 92 if len(label) <= 2 else 108
    s = _SUPERSAMPLE
    w, h = width * s, height * s

    if course_rank >= 21:
        stops = ((251, 191, 36), (244, 114, 182), (56, 189, 248))
        border = (255, 255, 255, 245)
        txt = (255, 255, 255, 255)
    elif course_rank >= 11:
        stops = ((244, 63, 94), (217, 70, 239))
        border = (254, 215, 170, 240)
        txt = (255, 255, 255, 255)
    elif course_rank >= 6:
        stops = ((59, 130, 246), (37, 99, 235))
        border = (219, 234, 254, 235)
        txt = (255, 255, 255, 255)
    else:
        stops = ((16, 185, 129), (5, 150, 105))
        border = (209, 250, 229, 235)
        txt = (255, 255, 255, 255)

    badge = make_gradient_rect(w, h, stops, angle="h", radius=9 * s, glossy=True, border_color=border, border_width=2 * s)
    _draw_centered_text(badge, label, get_font(15 * s, bold=True), txt, shadow=(15, 23, 42, 120))
    return _finalize_ss(badge, s)


@lru_cache(maxsize=8)
def render_chart_type_pill(chart_type: str, width: int = 44, height: int = 20) -> Image.Image:
    """绘制谱面制式微胶囊（DX 彩虹 vs STD 蔚蓝）。"""
    is_dx = str(chart_type).strip().lower() == "dx"
    s = _SUPERSAMPLE
    w, h = width * s, height * s
    if is_dx:
        stops = ((249, 115, 22), (236, 72, 153), (99, 102, 241))
        label = "DX"
    else:
        stops = ((14, 165, 233), (37, 99, 235))
        label = "STD"

    pill = make_gradient_rect(
        w, h, stops, angle="h", radius=h // 2, glossy=True, border_color=(255, 255, 255, 230), border_width=1 * s
    )
    _draw_centered_text(pill, label, get_num_font(11 * s, bold=True), (255, 255, 255, 255), shadow=(15, 23, 42, 110))
    return _finalize_ss(pill, s)


@lru_cache(maxsize=32)
def render_rank_badge(rate: str, width: int = 64, height: int = 24) -> Image.Image:
    """绘制评级徽章（SSS+ ~ D）。"""
    norm = str(rate or "").strip().lower()
    mapping = {
        "sssp": ("SSS+", ((255, 115, 179), (250, 204, 21), (56, 189, 248)), (255, 255, 255, 245)),
        "sss": ("SSS", ((250, 204, 21), (245, 158, 11)), (254, 243, 199, 240)),
        "ssp": ("SS+", ((253, 186, 116), (249, 115, 22)), (255, 237, 213, 240)),
        "ss": ("SS", ((251, 191, 36), (217, 119, 6)), (254, 243, 199, 230)),
        "sp": ("S+", ((251, 146, 60), (234, 88, 12)), (255, 237, 213, 230)),
        "s": ("S", ((245, 158, 11), (180, 83, 9)), (254, 243, 199, 220)),
        "aaa": ("AAA", ((244, 63, 94), (225, 29, 72)), (255, 228, 230, 230)),
        "aa": ("AA", ((251, 113, 133), (244, 63, 94)), (255, 228, 230, 220)),
        "a": ("A", ((248, 113, 113), (220, 38, 38)), (254, 226, 226, 220)),
    }
    label, stops, border = mapping.get(
        norm,
        (norm.upper() or "-", ((148, 163, 184), (100, 116, 139)), (226, 232, 240, 210)),
    )
    s = _SUPERSAMPLE
    w, h = width * s, height * s
    badge = make_gradient_rect(w, h, stops, angle="d", radius=7 * s, glossy=True, border_color=border, border_width=2 * s)
    font_sz = 13 * s if len(label) <= 3 else 12 * s
    _draw_centered_text(
        badge,
        label,
        get_num_font(font_sz, bold=True),
        (255, 255, 255, 255),
        outline=(30, 27, 75, 180) if norm in ("sssp", "sss") else None,
        outline_w=2 * s if norm in ("sssp", "sss") else 0,
        shadow=(15, 23, 42, 130),
    )
    return _finalize_ss(badge, s)


@lru_cache(maxsize=16)
def render_fc_badge(fc: str, width: int = 44, height: int = 24) -> Image.Image:
    """绘制 FC / AP 徽章（空状态显示半透明柔和槽位）。"""
    norm = str(fc or "").strip().lower()
    mapping = {
        "app": ("AP+", ((255, 115, 179), (250, 204, 21), (249, 115, 22)), (255, 255, 255, 245)),
        "ap": ("AP", ((250, 204, 21), (245, 158, 11)), (254, 249, 195, 240)),
        "fcp": ("FC+", ((52, 211, 153), (5, 150, 105)), (209, 250, 229, 240)),
        "fc": ("FC", ((74, 222, 128), (22, 163, 74)), (220, 252, 231, 235)),
    }
    s = _SUPERSAMPLE
    w, h = width * s, height * s
    if norm not in mapping:
        empty = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(empty)
        d.rounded_rectangle([1 * s, 1 * s, w - 2 * s, h - 2 * s], radius=7 * s, fill=(148, 163, 184, 42), outline=(148, 163, 184, 95), width=1 * s)
        d.text((w // 2, h // 2), "—", font=get_num_font(11 * s, bold=True), fill=(100, 116, 139, 140), anchor="mm")
        return _finalize_ss(empty, s)

    label, stops, border = mapping[norm]
    badge = make_gradient_rect(w, h, stops, angle="h", radius=7 * s, glossy=True, border_color=border, border_width=2 * s)
    _draw_centered_text(badge, label, get_num_font(12 * s, bold=True), (255, 255, 255, 255), shadow=(15, 23, 42, 120))
    return _finalize_ss(badge, s)


@lru_cache(maxsize=16)
def render_fs_badge(fs: str, width: int = 46, height: int = 24) -> Image.Image:
    """绘制 FS / FDX / SYNC 徽章（空状态显示半透明柔和槽位）。"""
    norm = str(fs or "").strip().lower()
    mapping = {
        "fsdp": ("FDX+", ((255, 115, 179), (249, 115, 22), (250, 204, 21)), (255, 255, 255, 245)),
        "fsd": ("FDX", ((251, 146, 60), (234, 88, 12)), (255, 237, 213, 240)),
        "fsp": ("FS+", ((34, 211, 238), (2, 132, 199)), (207, 250, 254, 240)),
        "fs": ("FS", ((56, 189, 248), (37, 99, 235)), (224, 242, 254, 235)),
        "sync": ("SYNC", ((129, 140, 248), (79, 70, 229)), (224, 231, 255, 230)),
    }
    s = _SUPERSAMPLE
    w, h = width * s, height * s
    if norm not in mapping:
        empty = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(empty)
        d.rounded_rectangle([1 * s, 1 * s, w - 2 * s, h - 2 * s], radius=7 * s, fill=(148, 163, 184, 42), outline=(148, 163, 184, 95), width=1 * s)
        d.text((w // 2, h // 2), "—", font=get_num_font(11 * s, bold=True), fill=(100, 116, 139, 140), anchor="mm")
        return _finalize_ss(empty, s)

    label, stops, border = mapping[norm]
    badge = make_gradient_rect(w, h, stops, angle="h", radius=7 * s, glossy=True, border_color=border, border_width=2 * s)
    font_sz = 11 * s if len(label) >= 4 else 12 * s
    _draw_centered_text(badge, label, get_num_font(font_sz, bold=True), (255, 255, 255, 255), shadow=(15, 23, 42, 120))
    return _finalize_ss(badge, s)


@lru_cache(maxsize=8)
def render_dx_stars(stars: int, height: int = 16) -> Image.Image:
    """绘制 5 颗 maimai DX 四角菱形星标（1~2 绿 / 3~4 橙红 / 5 金）。"""
    count = max(0, min(5, int(stars)))
    s = _SUPERSAMPLE
    star_size = height * s
    gap = 2 * s
    total_w = 5 * star_size + 4 * gap
    canvas = Image.new("RGBA", (total_w, star_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    if count >= 5:
        active_fill = (234, 179, 8, 255)
        active_outline = (254, 240, 138, 255)
    elif count >= 3:
        active_fill = (249, 115, 22, 255)
        active_outline = (254, 215, 170, 255)
    else:
        active_fill = (16, 185, 129, 255)
        active_outline = (167, 243, 208, 255)

    inactive_fill = (148, 163, 184, 55)
    inactive_outline = (148, 163, 184, 120)

    r_outer = star_size * 0.45
    r_inner = star_size * 0.19
    for idx in range(5):
        cx = idx * (star_size + gap) + star_size / 2
        cy = star_size / 2
        pts = [
            (cx, cy - r_outer),
            (cx + r_inner, cy - r_inner),
            (cx + r_outer, cy),
            (cx + r_inner, cy + r_inner),
            (cx, cy + r_outer),
            (cx - r_inner, cy + r_inner),
            (cx - r_outer, cy),
            (cx - r_inner, cy - r_inner),
        ]
        is_on = idx < count
        draw.polygon(
            pts,
            fill=active_fill if is_on else inactive_fill,
            outline=active_outline if is_on else inactive_outline,
        )

    return _finalize_ss(canvas, s)


@lru_cache(maxsize=8)
def render_default_avatar(size: int = 104) -> Image.Image:
    """绘制原创「晴空棱镜音符」默认玩家头像（无第三方版权元素）。"""
    s = 2
    sz = size * s
    bg = make_gradient_rect(
        sz,
        sz,
        ((56, 189, 248), (129, 140, 248), (244, 114, 182)),
        angle="d",
        radius=20 * s,
        glossy=True,
        border_color=(255, 255, 255, 230),
        border_width=3 * s,
    )
    draw = ImageDraw.Draw(bg)
    cx, cy = sz // 2, sz // 2
    # 双同心棱镜光环
    for r, alpha in ((int(sz * 0.36), 110), (int(sz * 0.27), 165)):
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 255, 255, alpha), width=3 * s)
    # 中心双八分音符几何图形
    note_y = cy + int(sz * 0.08)
    head_r = int(sz * 0.085)
    stem_h = int(sz * 0.24)
    dx = int(sz * 0.11)
    for ox, oy in ((-dx, note_y), (dx, note_y - int(sz * 0.03))):
        draw.ellipse([ox + cx - head_r, oy - head_r // 2, ox + cx + head_r, oy + head_r], fill=(255, 255, 255, 245))
        stem_x = ox + cx + head_r - int(3 * s)
        draw.rectangle([stem_x, oy - stem_h, stem_x + int(4 * s), oy], fill=(255, 255, 255, 245))
    # 横梁
    draw.polygon(
        [
            (cx - dx + head_r - int(3 * s), note_y - stem_h),
            (cx + dx + head_r + int(1 * s), note_y - int(sz * 0.03) - stem_h),
            (cx + dx + head_r + int(1 * s), note_y - int(sz * 0.03) - stem_h + int(8 * s)),
            (cx - dx + head_r - int(3 * s), note_y - stem_h + int(8 * s)),
        ],
        fill=(255, 255, 255, 245),
    )
    return _finalize_ss(bg, s)
