"""CHUNITHM B30 图片渲染（基于 render.board）。"""

from __future__ import annotations

from PIL import Image

from ..data.chu_data import CHU_CHAIN_LABELS, CHU_CLEAR_LABELS, CHU_FC_LABELS
from ..data.unified import UnifiedScore
from .board import BoardTheme, RightColumns, render_score_board

_B30_THEME = BoardTheme(
    header_bg=(38, 166, 154, 255),
    header_sub=(230, 240, 238, 255),
    accent=(0, 137, 123, 255),
)


def _fmt_score(score: int | None) -> str:
    return "-" if score is None else f"{score:,}"


def _fmt_ds(ds: float | None) -> str:
    return "?" if ds is None else f"{ds:.1f}"


def render_b30(
    player_name: str,
    rating: float,
    sections: list[tuple[str, list[UnifiedScore]]],
    covers: dict[int, Image.Image],
    *,
    width: int = 760,
    card_h: int = 56,
) -> Image.Image:
    """渲染 CHUNITHM B30 图片（RGBA）。"""

    def _right(s: UnifiedScore) -> RightColumns:
        fc = CHU_FC_LABELS.get(s.full_combo, "-")
        chain = CHU_CHAIN_LABELS.get(s.full_chain, "")
        fc_text = fc if not chain else f"{fc}/{chain}"
        clear = CHU_CLEAR_LABELS.get(s.clear, "-")
        return RightColumns(
            col1_top=_fmt_score(s.score),
            col1_bottom=f"{s.rating:.2f}",
            col2_top=fc_text,
            col2_bottom="FC",
            col3_top=clear,
            col3_bottom="CLEAR",
            col1_x_offset=250,
            col3_bold_size=12,
        )

    return render_score_board(
        header_title=f"🎵 {player_name} 的 CHUNITHM Best 30",
        rating=rating,
        sections=sections,
        covers=covers,
        theme=_B30_THEME,
        format_title=lambda s: s.title,
        format_subtitle=lambda s: f"{s.level_label or '?'}  |  定数 {_fmt_ds(s.ds)}",
        format_right=_right,
        width=width,
        card_h=card_h,
    )
