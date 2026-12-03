"""共享分表画布引擎：为 maimai B50 与 CHUNITHM B30 提供统一的排版、截断与绘制能力。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PIL import Image, ImageDraw

from ..data.unified import UnifiedScore
from .emoji import sanitize_emoji
from .font import get_font


@dataclass(frozen=True, slots=True)
class BoardTheme:
    header_bg: tuple[int, int, int, int]
    header_sub: tuple[int, int, int, int]
    accent: tuple[int, int, int, int]
    bg: tuple[int, int, int, int] = (245, 247, 250, 255)
    title: tuple[int, int, int, int] = (33, 33, 33, 255)
    text: tuple[int, int, int, int] = (55, 55, 55, 255)
    muted: tuple[int, int, int, int] = (130, 130, 130, 255)
    row_alt: tuple[int, int, int, int] = (238, 241, 246, 255)


@dataclass(frozen=True, slots=True)
class RightColumns:
    """单行卡片右侧 3 列文本数据。"""
    col1_top: str
    col1_bottom: str
    col2_top: str
    col2_bottom: str
    col3_top: str
    col3_bottom: str
    col1_x_offset: int
    col2_x_offset: int = 130
    col3_x_offset: int = 60
    col3_bold_size: int = 16


def _truncate_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> str:
    if max_width <= 20:
        return text
    if draw.textlength(text, font=font) <= max_width:
        return text
    ellipsis = "..."
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if draw.textlength(text[:mid] + ellipsis, font=font) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return (text[:lo] + ellipsis) if lo > 0 else ellipsis


def render_score_board(
    *,
    header_title: str,
    rating: float,
    sections: list[tuple[str, list[UnifiedScore]]],
    covers: dict[int, Image.Image],
    theme: BoardTheme,
    format_title: Callable[[UnifiedScore], str],
    format_subtitle: Callable[[UnifiedScore], str],
    format_right: Callable[[UnifiedScore], RightColumns],
    width: int = 760,
    card_h: int = 56,
) -> Image.Image:
    """渲染统一风格的分表图片（RGBA）。"""
    pad = 20
    header_h = 84
    section_title_h = 34
    gap = 14

    total_cards = sum(len(scores) for _, scores in sections)
    height = (
        header_h
        + len(sections) * section_title_h
        + total_cards * card_h
        + max(0, len(sections) - 1) * gap
        + pad * 2
    )

    img = Image.new("RGBA", (width, max(height, 200)), theme.bg)
    draw = ImageDraw.Draw(img)

    # 页眉
    draw.rectangle([0, 0, width, header_h], fill=theme.header_bg)
    title_font = get_font(26, bold=True)
    sub_font = get_font(17)
    draw.text((pad, 14), sanitize_emoji(header_title), font=title_font, fill=(255, 255, 255, 255))
    draw.text((pad, 54), f"Rating: {rating}", font=sub_font, fill=theme.header_sub)

    y = header_h + pad
    sec_font = get_font(18, bold=True)
    name_font = get_font(15, bold=True)
    small_font = get_font(12)
    meta_font = get_font(13)

    rank_w = 46
    cover_w = 48

    for sec_idx, (sec_title, scores) in enumerate(sections):
        draw.text((pad, y + 6), sanitize_emoji(sec_title), font=sec_font, fill=theme.title)
        y += section_title_h

        for i, s in enumerate(scores):
            top = y
            if i % 2 == 1:
                draw.rectangle([0, top, width, top + card_h], fill=theme.row_alt)

            # 排名
            draw.text((pad, top + 18), f"{i + 1:02d}", font=name_font, fill=theme.muted)

            # 封面
            cover = covers.get(s.music_id)
            cover_x = pad + rank_w
            if cover is not None:
                thumb = cover.resize((40, 40))
                img.paste(thumb, (cover_x, top + (card_h - 40) // 2))
            else:
                draw.rectangle([cover_x, top + 8, cover_x + 40, top + 48], fill=(200, 200, 200))

            cols = format_right(s)
            col1_x = width - pad - cols.col1_x_offset
            col2_x = width - pad - cols.col2_x_offset
            col3_x = width - pad - cols.col3_x_offset

            # 曲名 + 副标题（防超出与右侧成绩重叠）
            name_x = cover_x + cover_w
            max_title_w = max(80, col1_x - name_x - 12)
            song_title = _truncate_text(draw, sanitize_emoji(format_title(s)), name_font, max_title_w)
            draw.text((name_x, top + 6), song_title, font=name_font, fill=theme.title)
            draw.text((name_x, top + 30), sanitize_emoji(format_subtitle(s)), font=small_font, fill=theme.muted)

            # 右侧三列
            draw.text((col1_x, top + 8), cols.col1_top, font=meta_font, fill=theme.accent)
            draw.text((col1_x, top + 30), cols.col1_bottom, font=small_font, fill=theme.text)

            draw.text((col2_x, top + 8), cols.col2_top, font=small_font, fill=theme.text)
            draw.text((col2_x, top + 30), cols.col2_bottom, font=small_font, fill=theme.muted)

            draw.text((col3_x, top + 8), cols.col3_top, font=get_font(cols.col3_bold_size, bold=True), fill=theme.title)
            draw.text((col3_x, top + 30), cols.col3_bottom, font=small_font, fill=theme.muted)

            y += card_h

        if sec_idx < len(sections) - 1:
            y += gap

    return img
