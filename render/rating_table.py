"""双游戏定数与评级速查表。"""
from dataclasses import dataclass

from PIL import Image, ImageDraw

from .canvas import ASSETS_DIR, build_layered_background, draw_frosted_panel, place_sprite, truncate_text
from .font import get_font, get_num_font
from .sprites import load_game_sprite


@dataclass(frozen=True, slots=True)
class RatingMatrixCell:
    value_text: str
    highlight: str = ""


@dataclass(frozen=True, slots=True)
class RatingMatrixRow:
    ds_label: str
    cells: tuple[RatingMatrixCell, ...]


@dataclass(frozen=True, slots=True)
class RatingMatrixData:
    game: str
    title: str
    subtitle: str
    grade_headers: tuple[str, ...]
    grade_subheaders: tuple[str, ...]
    rows: tuple[RatingMatrixRow, ...]
    legend: tuple[tuple[str, str], ...] = ()


def render_rating_table_card(data: RatingMatrixData) -> Image.Image:
    chu = data.game == "chunithm"
    folder = "chu" if chu else "mai"
    bg = "bg_xversex_new.jpg" if chu else "bg_circle.jpg"
    width, pitch = 1260, 62
    bottom = 288 + pitch * len(data.rows)
    canvas = build_layered_background(
        width, bottom + 116, raw_bg=load_game_sprite(ASSETS_DIR, f"{folder}/{bg}"),
        raw_banner=None,
        fallback_stops=((20, 35, 81), (66, 44, 114)) if chu else ((164, 231, 251), (254, 204, 227)),
        veil_rgba=(12, 17, 51, 100) if chu else (255, 247, 255, 85),
    )
    ink, muted = ("#f5f9ff", "#b8cce9") if chu else ("#243856", "#506886")
    stripes = ("#172146", "#212d55") if chu else ("#ffffff", "#eff6ff")
    accent = "#72efff" if chu else "#1369a2"
    highlights = {
        "b35": ("#bceeff", "#005681"), "b15": ("#ffd5e6", "#9d2359"),
        "both": ("#ded5ff", "#5529a3"), "o30": ("#194e65", "#85fff1"),
    }
    for top, end in ((28, 150), (168, bottom + 88)):
        draw_frosted_panel(
            canvas, (30, top, width - 30, end), radius=28,
            fill=(13, 20, 51, 242) if chu else (255, 255, 255, 237),
            outline=(118, 189, 251, 175) if chu else (255, 255, 255, 255),
        )
    draw = ImageDraw.Draw(canvas)

    def label(x, y, text, size, color, *, numeric=False, anchor="mm", limit=None):
        font = get_num_font(size) if numeric and text.isascii() else get_font(size, bold=True)
        if limit:
            text = truncate_text(draw, text, font, limit)
        draw.text((x, y), text, font=font, fill=color, anchor=anchor)

    label(68, 67, data.title, 36, ink, anchor="lm", limit=865)
    label(70, 116, data.subtitle, 22, muted, anchor="lm", limit=865)
    logo = load_game_sprite(ASSETS_DIR, f"{folder}/logo_2027.png")
    if logo is not None:
        place_sprite(canvas, logo, 946, 33, 262, 112)

    label(112, 214, "定数", 26, ink)
    label(112, 260, "DS", 20, muted, numeric=True)
    colors = ("#2774b9", "#2563b0", "#7150bc", "#8b40ac", "#be3972", "#c04047")
    step = 1020 / max(1, len(data.grade_headers))
    centers = [round(184 + (i + .5) * step) for i in range(len(data.grade_headers))]
    for x, grade, sub, color in zip(centers, data.grade_headers, data.grade_subheaders, colors):
        draw.rounded_rectangle((x-64, 191, x+64, 235), 16, fill=color)
        label(x, 213, grade, 27, "white", numeric=True)
        label(x, 260, sub, 21, muted, numeric=True)

    for i, row in enumerate(data.rows):
        y = 288 + i * pitch + pitch // 2
        draw.rounded_rectangle((48, y-31, width-48, y+30), 14, fill=stripes[i % 2])
        label(112, y, row.ds_label, 29, accent, numeric=True)
        for x, cell in zip(centers, row.cells):
            color = ink
            if cell.highlight:
                tint, color = highlights[cell.highlight]
                draw.rounded_rectangle((x-64, y-24, x+64, y+24), 20, fill=tint)
            label(x, y, cell.value_text, 29, color, numeric=True)

    x = 68
    for key, caption in data.legend:
        tint, color = highlights[key]
        draw.rounded_rectangle((x, bottom+22, x+156, bottom+64), 18, fill=tint)
        label(x+78, bottom+43, caption, 20, color, limit=146)
        x += 170
    label(width-66, bottom+43, "按评级最低分计算" if chu else "按评级最低达成率计算 · 不含 AP 加分",
          21, muted, anchor="rm")
    return canvas.convert("RGB")
