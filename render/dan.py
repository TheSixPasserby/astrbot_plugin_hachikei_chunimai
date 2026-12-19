"""maimai DX 段位认证 / 随机段位 2027 四曲高清挑战卡渲染。

仅依赖标准库、Pillow 与 render.*，严格遵守单向依赖 DAG。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from PIL import Image, ImageDraw

from .canvas import (
    ASSETS_DIR,
    build_layered_background,
    draw_frosted_panel,
    place_sprite,
    round_clip,
    truncate_text,
)
from .font import get_font, get_num_font
from .sprites import load_game_sprite

_ASSETS_DIR = ASSETS_DIR
clear_cache = load_game_sprite.cache_clear

_DIFF_COLORS = (
    ("#20ba82", "#e4f8f0"),  # BASIC
    ("#f59e0b", "#fff5dc"),  # ADVANCED
    ("#ef4766", "#ffe8ee"),  # EXPERT
    ("#914ce0", "#f3e8ff"),  # MASTER
    ("#c96ad8", "#fae8ff"),  # Re:MASTER
)
_DIFF_SHORT = ("BASIC", "ADVANCED", "EXPERT", "MASTER", "Re:MASTER")
_INK = "#172e58"
_MUTED = "#556a8f"

COURSE_NAME_TO_SPRITE_IDX: dict[str, int] = {
    "初段": 1, "二段": 2, "三段": 3, "四段": 4, "五段": 5,
    "六段": 6, "七段": 7, "八段": 8, "九段": 9, "十段": 10,
    "真初段": 12, "真二段": 13, "真三段": 14, "真四段": 15, "真五段": 16,
    "真六段": 17, "真七段": 18, "真八段": 19, "真九段": 20, "真十段": 21,
    "真皆传": 22, "里皆传": 23,
}


@dataclass(slots=True)
class DanTrackCard:
    track_no: int
    song_id: int | None
    title: str
    chart_type: str  # "DX" or "SD"
    diff_index: int
    level_label: str
    ds: float | None = None
    achievements: float | None = None
    rate: str = ""
    fc: str = ""


@dataclass(slots=True)
class DanCourseCardData:
    course_name: str
    hp: int
    great: int
    good: int
    miss: int
    heal: int
    ds_range: str
    tracks: list[DanTrackCard] = field(default_factory=list)
    course_sprite_idx: int | None = None
    is_random: bool = False
    player_name: str = ""
    estimate: str = ""


def _pill(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    bg: str,
    fg: str,
    *,
    num: bool = False,
    size: int = 16,
    px: int = 12,
    h: int = 32,
) -> int:
    font = get_num_font(size) if num else get_font(size)
    tw = int(draw.textlength(text, font=font))
    w = max(54, tw + px * 2)
    draw.rounded_rectangle((x, y, x + w, y + h), h // 2, fill=bg)
    draw.text((x + w // 2, y + h // 2), text, fill=fg, font=font, anchor="mm")
    return x + w + 8


def _wrap_two_lines(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    if draw.textlength(text, font=font) <= max_w:
        return [text]
    cut = 0
    for i in range(1, len(text) + 1):
        if draw.textlength(text[:i], font=font) <= max_w:
            cut = i
        else:
            break
    cut = max(1, cut)
    line1 = text[:cut]
    rest = text[cut:].strip()
    if not rest:
        return [line1]
    line2 = truncate_text(draw, rest, font, max_w)
    return [line1, line2]


def render_dan_card(
    data: DanCourseCardData,
    covers: dict[int, Image.Image] | None = None,
) -> Image.Image:
    """渲染 2027 CiRCLE 风格四曲段位认证 / 随机段位挑战卡。"""
    w = 1180
    pad = 28
    hero_h = 154
    has_scores = any(t.achievements is not None for t in data.tracks) or bool(data.player_name)
    card_h = 414 if has_scores else 356
    footer_h = 54
    h = pad + hero_h + 18 + card_h + 16 + footer_h + pad

    raw_bg = load_game_sprite(_ASSETS_DIR, "mai/bg_circle.jpg") or load_game_sprite(_ASSETS_DIR, "mai/bg_prism.jpg")
    canvas = build_layered_background(
        w,
        h,
        raw_bg=raw_bg,
        raw_banner=None,
        fallback_stops=[(255, 214, 240), (222, 240, 255)],
        veil_rgba=(255, 248, 255, 114),
    )

    # 1. Hero header
    draw_frosted_panel(canvas, (pad, pad, w - pad, pad + hero_h), radius=24, fill=(255, 255, 255, 234))
    d = ImageDraw.Draw(canvas)

    sprite_idx = data.course_sprite_idx
    if sprite_idx is None:
        sprite_idx = COURSE_NAME_TO_SPRITE_IDX.get(data.course_name)
    badge = load_game_sprite(_ASSETS_DIR, f"mai/course/{sprite_idx}.png") if sprite_idx is not None else None
    tx = pad + 26
    if badge is not None:
        place_sprite(canvas, badge, pad + 24, pad + 32, 168, 86)
        tx = pad + 208
        d = ImageDraw.Draw(canvas)

    logo = load_game_sprite(_ASSETS_DIR, "mai/logo_2027.png")
    if logo is not None:
        place_sprite(canvas, logo, w - pad - 156, pad + 18, 134, 62)
        d = ImageDraw.Draw(canvas)

    tag = "RANDOM DAN · 随机段位挑战" if data.is_random else "DAN COURSE · 段位认证课题"
    d.text((tx, pad + 22), tag, fill=_MUTED, font=get_font(15), anchor="lt")
    heading = data.course_name + (f"  ·  {data.player_name}" if data.player_name else "")
    d.text((tx, pad + 48), truncate_text(d, heading, get_font(32), w - pad - tx - 170), fill=_INK, font=get_font(32), anchor="lt")

    # Rule pills
    px = tx
    py = pad + 98
    px = _pill(d, px, py, f"HP {data.hp}", "#10b981", "white", num=True)
    px = _pill(d, px, py, f"回复 +{data.heal}", "#0ea5e9", "white")
    px = _pill(d, px, py, f"GREAT {data.great}", "#fef3c7", "#b45309")
    px = _pill(d, px, py, f"GOOD {data.good}", "#ffedd5", "#c2410c")
    px = _pill(d, px, py, f"MISS {data.miss}", "#fee2e2", "#b91c1c")
    if data.ds_range:
        _pill(d, px, py, f"定数 {data.ds_range}", "#e6eefb", _INK)

    # 2. Four track cards
    cy = pad + hero_h + 18
    gap = 16
    tracks = data.tracks[:4]
    cols = max(1, len(tracks))
    cw = (w - pad * 2 - gap * (cols - 1)) // cols
    cover_map = covers or {}

    for i, tr in enumerate(tracks):
        x0 = pad + i * (cw + gap)
        idx = max(0, min(tr.diff_index, 4))
        diff_fg, diff_tint = _DIFF_COLORS[idx]
        diff_name = _DIFF_SHORT[idx]

        draw_frosted_panel(canvas, (x0, cy, x0 + cw, cy + card_h), radius=20, fill=(255, 255, 255, 236))
        d = ImageDraw.Draw(canvas)
        # Top colored difficulty bar
        d.rounded_rectangle((x0 + 10, cy + 10, x0 + cw - 10, cy + 46), 12, fill=diff_fg)
        d.text((x0 + 22, cy + 28), f"TRACK {tr.track_no}", fill="white", font=get_num_font(15), anchor="lm")
        lv_str = f"{diff_name} {tr.level_label}"
        d.text((x0 + cw - 20, cy + 28), lv_str, fill="white", font=get_num_font(15), anchor="rm")

        # Jacket
        jsz = min(210, cw - 36)
        jx = x0 + (cw - jsz) // 2
        jy = cy + 58
        d.rounded_rectangle((jx - 3, jy - 3, jx + jsz + 3, jy + jsz + 3), 16, fill=diff_fg)
        cov = cover_map.get(tr.song_id) if tr.song_id is not None else None
        if cov is None:
            cov = Image.new("RGB", (jsz, jsz), _INK)
            ImageDraw.Draw(cov).text((jsz // 2, jsz // 2), f"#{tr.track_no}", "white", get_num_font(34), anchor="mm")
        canvas.alpha_composite(round_clip(cov, (jsz, jsz), 14), (jx, jy))

        stype = "dx" if str(tr.chart_type).upper() == "DX" else "std"
        sp_type = load_game_sprite(_ASSETS_DIR, f"mai/type/{stype}.png")
        if sp_type is not None:
            place_sprite(canvas, sp_type, jx + 6, jy + 6, 62, 24)
        d = ImageDraw.Draw(canvas)

        if tr.ds is not None and tr.ds > 0:
            ds_w = 62
            d.rounded_rectangle((jx + jsz - ds_w - 6, jy + jsz - 30, jx + jsz - 6, jy + jsz - 6), 8, fill=(23, 46, 88))
            d.text((jx + jsz - ds_w // 2 - 6, jy + jsz - 18), f"{tr.ds:.1f}", fill="white", font=get_num_font(15), anchor="mm")

        # Title (up to 2 lines)
        title_font = get_font(18)
        tlines = _wrap_two_lines(d, tr.title, title_font, cw - 28)
        ty = jy + jsz + 14
        for li, line in enumerate(tlines):
            d.text((x0 + cw // 2, ty + li * 23), line, fill=_INK, font=title_font, anchor="mt")

        # Optional player score strip at bottom of track card
        if has_scores:
            sy = cy + card_h - 66
            d.rounded_rectangle((x0 + 12, sy, x0 + cw - 12, sy + 54), 12, fill=diff_tint)
            if tr.achievements is not None:
                d.text((x0 + 22, sy + 27), f"{tr.achievements:.4f}%", fill=_INK, font=get_num_font(18), anchor="lm")
                rk = (tr.rate or "").lower().replace("+", "p")
                if rk:
                    sp_r = load_game_sprite(_ASSETS_DIR, f"mai/rank/{rk}.png")
                    if sp_r is not None:
                        place_sprite(canvas, sp_r, x0 + cw - 86, sy + 12, 66, 30)
                        d = ImageDraw.Draw(canvas)
            else:
                d.text((x0 + cw // 2, sy + 27), "暂无个人记录", fill=_MUTED, font=get_font(15), anchor="mm")

    # 3. Footer
    fy = cy + card_h + 16
    draw_frosted_panel(canvas, (pad, fy, w - pad, fy + footer_h), radius=16, fill=(255, 255, 255, 230))
    d = ImageDraw.Draw(canvas)
    left_msg = f"完走参考：{data.estimate}（无逐判定记录，无法精算扣血）" if data.estimate else "maimai DX 2027 · 四曲连续挑战 · 祝顺利完走！"
    d.text((pad + 22, fy + footer_h // 2), left_msg, fill=_INK if data.estimate else _MUTED, font=get_font(16), anchor="lm")
    d.text((w - pad - 22, fy + footer_h // 2), "发送「随机段位 <模式>」抽一组模拟课题", fill=_MUTED, font=get_font(15), anchor="rm")

    return canvas.convert("RGB")
