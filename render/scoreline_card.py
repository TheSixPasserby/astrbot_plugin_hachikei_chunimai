"""双游戏分数线卡：只排版调用方提供的扣分与容错结果，不计算分数线。"""

from __future__ import annotations

from dataclasses import dataclass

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

_WIDTH = 1080
_MARGIN = 24
_NOTE_TOP = 262
_ROW_H = 55
_ACCENTS = {
    "great": ("#118253", "#64e2aa"),
    "good": ("#956200", "#ffd078"),
    "miss": ("#b52553", "#ff8ea9"),
    "break": ("#ad4b10", "#ffad70"),
    "neutral": ("#545f8b", "#b6c1e5"),
}


@dataclass(frozen=True, slots=True)
class ScorelineItem:
    """一类判定的容错；最大个数和单次扣分均为上层格式化后的字符串。"""

    label: str
    max_count: str
    loss_per_note: str
    accent: str = "neutral"


@dataclass(frozen=True, slots=True)
class ScorelineCardData:
    game: str = "maimai"
    music_id: int | str = 0
    title: str = ""
    level_index: int = 3
    level_label: str = ""
    chart_type: str = "DX"
    ds: float = 0.0
    target_label: str = "100.5000%"
    budget_label: str = ""
    note_stats: tuple[tuple[str, int], ...] = ()
    rows: tuple[ScorelineItem, ...] = ()
    tips: tuple[str, ...] = ()


def _single_line(text: str) -> str:
    return " ".join(text.split())


def _label(draw, x, y, text, size, color, *, width=None, anchor="lm", number=False):
    text = _single_line(text)
    font = (
        get_num_font(size) if number and all(c.isascii() or c in "→·" for c in text)
        else get_font(size, bold=True)
    )
    if width is not None:
        text = truncate_text(draw, text, font, width)
    draw.text((x, y), text, font=font, fill=color, anchor=anchor)


def _wrap_tip(draw, text: str, width: int) -> list[str]:
    """提示可能混排中英文；优先在空格断行，无空格时按字宽断行。"""
    font = get_font(18, bold=True)
    remaining = _single_line(text)
    lines = []
    while remaining:
        if draw.textlength(remaining, font=font) <= width:
            lines.append(remaining)
            break
        lo, hi = 1, len(remaining)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if draw.textlength(remaining[:mid], font=font) <= width:
                lo = mid
            else:
                hi = mid - 1
        space = remaining.rfind(" ", lo // 2, lo + 1)
        end = space if space > 0 else lo
        lines.append(remaining[:end])
        remaining = remaining[end:].lstrip()
    return lines


def _difficulty(index: int, level_label: str, dark: bool) -> tuple[str, str]:
    names = ("BASIC", "ADVANCED", "EXPERT", "MASTER", "ULTIMA" if dark else "Re:MASTER", "WORLD'S END")
    colors = ("#087345", "#876007", "#b92c51", "#7542b7", "#39476d" if dark else "#994292", "#445073")
    if not 0 <= index < len(names):
        return level_label or "?", colors[-1]
    diff = names[index]
    if level_label:
        folded = level_label.casefold()
        if folded.startswith(diff.casefold()):
            diff = level_label
        else:
            diff += f" {level_label}"
    return diff, colors[index]


def render_scoreline_card(data: ScorelineCardData, cover: Image.Image | None = None) -> Image.Image:
    """返回动态高度的 RGB 卡片，不修改调用者的展示数据、曲绘或缓存素材。"""
    dark = data.game.casefold() in {"chunithm", "chu"}
    folder = "chu" if dark else "mai"
    bg = "bg_xversex_new.jpg" if dark else "bg_circle.jpg"
    ink, muted = ("#f1f8ff", "#c3d2ef") if dark else ("#172e54", "#465d80")
    tint, accent = ("#273f60", "#87ebff") if dark else ("#dfeffd", "#175d8c")
    panel = (17, 25, 58, 238) if dark else (255, 255, 255, 239)
    edge = (114, 168, 225, 173) if dark else (255, 255, 255, 248)
    zebra = ("#182349", "#222e55") if dark else ("#ffffff", "#edf4fc")
    dividing = "#4a5a7d" if dark else "#d4e3f2"

    notes = data.note_stats
    note_lines = (len(notes) + 5) // 6
    note_h = 66 + (max(1, note_lines) * 65 if notes else 25)
    table_top = _NOTE_TOP + note_h + 18
    table_h = 88 + _ROW_H * max(len(data.rows), 1) + 16
    tips_top = table_top + table_h + 18
    measurer = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    tips = [line for tip in data.tips for line in _wrap_tip(measurer, tip, 930)]
    tips_h = 62 + 30 * len(tips) if tips else 0
    h = tips_top + tips_h + 37

    canvas = build_layered_background(
        _WIDTH, h, raw_bg=load_game_sprite(_ASSETS_DIR, f"{folder}/{bg}"),
        raw_banner=None,
        fallback_stops=((21, 36, 81), (69, 42, 107)) if dark else ((165, 231, 250), (255, 207, 233)),
        veil_rgba=(13, 19, 55, 135) if dark else (249, 248, 255, 99),
    )
    draw = ImageDraw.Draw(canvas)

    def frame(y, end):
        draw_frosted_panel(canvas, (_MARGIN, y, _WIDTH - _MARGIN, end),
                           radius=24, fill=panel, outline=edge)

    def label(x, y, text, size, color=ink, **kwargs):
        _label(draw, x, y, text, size, color, **kwargs)

    def heading(y, title, zh):
        label(51, y, title, 22, ink, number=True)
        label(1025, y, zh, 18, muted, anchor="rm")

    # Hero：曲绘、谱面信息、目标与容错均分配独立区域。
    frame(24, 244)
    cover_x, cover_y, cover_size = 47, 60, 148
    draw.rounded_rectangle((cover_x - 3, cover_y - 3, cover_x + cover_size + 3,
                            cover_y + cover_size + 3), 20, fill=tint)
    if cover is not None:
        canvas.alpha_composite(round_clip(cover, (cover_size, cover_size), 17), (cover_x, cover_y))
    else:
        cx, cy = cover_x + cover_size // 2, cover_y + 65
        for r in (32, 23, 14):
            draw.ellipse((cx-r, cy-r, cx+r, cy+r), outline=accent, width=2)
        draw.ellipse((cx-4, cy-4, cx+4, cy+4), fill=accent)
        label(cx, cover_y + 122, "暂无曲绘", 15, accent, anchor="mm")

    label(219, 54, "SCORELINE  /  分数线", 17, accent)
    label(218, 94, data.title or "未命名曲目", 35, width=627)
    logo = load_game_sprite(_ASSETS_DIR, f"{folder}/logo_2027.png")
    if logo is not None:
        place_sprite(canvas, logo, 856, 36, 177, 113)
    else:
        label(1024, 71, "X-VERSE-X" if dark else "CiRCLE", 19, accent, anchor="rm", number=True)

    diff, diff_color = _difficulty(data.level_index, _single_line(data.level_label), dark)
    diff_font = get_font(16, bold=True)
    diff = truncate_text(draw, diff, diff_font, 204)
    diff_w = round(draw.textlength(diff, font=diff_font)) + 24
    draw.rounded_rectangle((218, 120, 218 + diff_w, 150), 15, fill=diff_color)
    draw.text((230, 135), diff, font=diff_font, fill="white", anchor="lm")
    metadata = [f"ID {data.music_id}"]
    chart_type = "" if dark and data.chart_type == "DX" else data.chart_type
    if chart_type:
        metadata.append(chart_type.upper())
    if data.ds > 0:
        metadata.append(f"定数 {data.ds:.1f}")
    label(231 + diff_w, 135, "   ·   ".join(metadata), 17, muted, width=590-diff_w)

    for left, right, caption, value in (
        (218, 606, "目标", data.target_label), (625, 1024, "容错空间", data.budget_label),
    ):
        draw.rounded_rectangle((left, 163, right, 223), 16, fill=tint)
        label(left + 15, 193, caption, 18, muted)
        val = value or "—"
        val_size = 24 if len(val) > 13 else 30
        label(right - 14, 193, val, val_size, accent, width=right - left - 96,
              anchor="rm", number=True)

    # 物量按调用方顺序布局，零物量也正常显示。
    frame(_NOTE_TOP, _NOTE_TOP + note_h)
    heading(_NOTE_TOP + 32, "NOTE BREAKDOWN", "谱面物量")
    for i, (name, quantity) in enumerate(notes):
        block, col = divmod(i, 6)
        cols = min(6, len(notes) - block * 6)
        w = (980 - (cols - 1) * 10) // cols
        x, y = 50 + col * (w + 10), _NOTE_TOP + 57 + 65 * block
        draw.rounded_rectangle((x, y, x + w, y + 54), 14, fill=tint)
        label(x + 13, y + 27, name, 16, muted, width=w // 2 - 15, number=True)
        label(x + w - 13, y + 27, f"{quantity:,}", 21, ink,
              width=w // 2 - 14, anchor="rm", number=True)
    if not notes:
        label(52, _NOTE_TOP + 67, "暂无物量数据", 17, muted)

    # 容错表用不透明配色和隔行底色；数字列右对齐。
    frame(table_top, table_top + table_h)
    heading(table_top + 32, "ALLOWABLE ERRORS", "各判定容错")
    header_y = table_top + 67
    label(79, header_y, "判定", 17, muted)
    label(764, header_y, "单个扣分", 17, muted, anchor="rm")
    label(1003, header_y, "最多个数", 17, muted, anchor="rm")
    draw.line((50, header_y + 16, 1028, header_y + 16), fill=dividing)
    for i, item in enumerate(data.rows):
        y = table_top + 88 + i * _ROW_H
        draw.rounded_rectangle((50, y, 1028, y + 50), 12, fill=zebra[i % 2])
        color = _ACCENTS.get(item.accent, _ACCENTS["neutral"])[int(dark)]
        draw.ellipse((67, y + 20, 77, y + 30), fill=color)
        label(89, y + 25, item.label, 22, width=445)
        label(764, y + 25, item.loss_per_note or "—", 22, muted,
              width=204, anchor="rm", number=True)
        label(1003, y + 25, item.max_count or "—", 30, color,
              width=202, anchor="rm", number=True)
    if not data.rows:
        label(540, table_top + 113, "暂无可展示的判定容错", 20, muted, anchor="mm")

    if tips:
        frame(tips_top, tips_top + tips_h)
        heading(tips_top + 28, "TIPS", "计分提示")
        for i, tip in enumerate(tips):
            y = tips_top + 57 + 30 * i
            draw.ellipse((51, y - 3, 57, y + 3), fill=accent)
            label(68, y, tip, 18, muted)

    label(1025, h - 20, "CHUNITHM  /  X-VERSE-X  ·  2027" if dark else "maimai DX  /  CiRCLE  ·  2027",
          15, ink, anchor="rm", number=True)
    return canvas.convert("RGB")
