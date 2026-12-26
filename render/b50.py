"""maimai B50 图片渲染（官方多主题 5 列高分辨率卡片布局）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache

from PIL import Image, ImageDraw

from ..data.unified import UnifiedScore, compute_dx_stars
from .badges import (
    make_gradient_rect,
    render_chart_type_pill,
    render_course_badge,
    render_default_avatar,
    render_dx_stars,
    render_fc_badge,
    render_fs_badge,
    render_rank_badge,
    render_rating_plate,
)
from .canvas import (
    ASSETS_DIR,
    build_layered_background,
    draw_footer_bar,
    draw_score_section,
    tiled_background,
    draw_profile,
    draw_rating_table,
    place_sprite,
    round_clip,
    tint_white,
    truncate_text,
)
from .emoji import sanitize_emoji
from .font import fit_score_font, get_font, get_num_font, get_score_font
from .sprites import (
    compose_dx_stars_sprite,
    compose_mai_rating_plate,
    load_game_sprite,
    mai_course_sprite_index,
)

_ASSETS_DIR = ASSETS_DIR


def _sprite(path: str) -> Image.Image | None:
    return load_game_sprite(_ASSETS_DIR, "mai/" + path)


# 五难度主题配色：(边框/主色 RGB, 深色高对比文字 RGB, 卡片柔和描边 RGBA, 英文短标)
_DIFF_STYLES: dict[int, tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int, int], str]] = {
    0: ((34, 197, 94), (21, 128, 61), (34, 197, 94, 145), "BAS"),
    1: ((245, 158, 11), (180, 83, 9), (245, 158, 11, 155), "ADV"),
    2: ((244, 63, 94), (190, 18, 60), (244, 63, 94, 145), "EXP"),
    3: ((147, 51, 234), (107, 33, 168), (147, 51, 234, 145), "MAS"),
    4: ((217, 70, 239), (162, 28, 175), (217, 70, 239, 155), "Re:M"),
}
_DEFAULT_DIFF = ((100, 116, 139), (51, 65, 85), (148, 163, 184, 135), "?")

# 推分速查表评级与 maimai DX 现行百分制系数（公式：int(ds * ach / 100 * factor)）
_TABLE_RANKS: tuple[tuple[str, float, float], ...] = (
    ("S+", 98.0, 20.3),
    ("SS", 99.0, 20.8),
    ("SS+", 99.5, 21.1),
    ("SSS", 100.0, 21.6),
    ("SSS+", 100.5, 22.4),
)


@dataclass(slots=True)
class B50PlayerMeta:
    """B50 顶部玩家档案与数据源元信息。"""

    prober: str = ""  # "divingfish" | "lxns" | ""
    course_rank: int = 0
    class_rank: int = 0
    plate_text: str = ""
    trophy_text: str = ""
    trophy_color: str = ""
    avatar: Image.Image | None = None
    nameplate: Image.Image | None = None
    ap_only: bool = False
    frame: Image.Image | None = None
    theme: str = "circle"


def _calc_ra(ds: float, ach: float, factor: float) -> int:
    return int(ds * min(ach, 100.5) / 100.0 * factor + 1e-6)


def _select_table_ds_rows(floor_ra: int) -> list[float]:
    """根据玩家 B35 地板 Rating 动态选取 5 个相邻定数行（步长 0.2）。"""
    if floor_ra <= 0:
        return [13.6, 13.8, 14.0, 14.2, 14.4]
    # 让第 1 行定数的 SSS+ 刚好 >= floor_ra，便于同时参考 SSS+ 与高定数 SSS 提分
    start = 8.0
    while start < 14.2:
        if _calc_ra(start, 100.5, 22.4) >= floor_ra:
            break
        start = round(start + 0.2, 1)
    start = max(8.0, min(start, 14.2))
    return [round(start + 0.2 * i, 1) for i in range(5)]


def _compose_background(assets, width, height, theme, frame=None):
    bg = tiled_background(load_game_sprite(assets, f"mai/bg_{theme}.jpg"), width, height)
    return build_layered_background(
        width, height, raw_bg=bg, raw_banner=frame or load_game_sprite(assets, "mai/frame_default.png"),
        banner_alpha=170 if frame else 35,
        fallback_stops=((255, 212, 238), (240, 224, 255), (220, 240, 255), (248, 244, 255)),
        veil_rgba=(255, 250, 255, 76) if theme == "circle" else (255, 255, 255, 42),
    )


@lru_cache(maxsize=1)
def _load_asset_image(assets, width, height, theme):
    """只保存最近一张公共底图，绝不接收玩家背景框。"""
    return _compose_background(assets, width, height, theme)


def _build_background(width: int, height: int, meta: B50PlayerMeta) -> Image.Image:
    theme = meta.theme if meta.theme in ("circle", "prism", "magical") else "circle"
    if meta.frame is not None or height > 2100:
        return _compose_background(_ASSETS_DIR, width, height, theme, meta.frame)
    return _load_asset_image(_ASSETS_DIR, width, height, theme).copy()


def _draw_header(
    canvas: Image.Image,
    player_name: str,
    rating: float,
    sections: list[tuple[str, list[UnifiedScore]]],
    meta: B50PlayerMeta,
    *,
    width: int,
    margin: int,
) -> None:
    left = int((width - margin*2 - 18)*0.57)
    x = margin + 228
    plate = meta.nameplate or _sprite("plate_default.png")
    avatar = meta.avatar or _sprite("icon_default.png") or render_default_avatar(174)
    draw_profile(canvas, margin, left, plate, avatar)
    logo = "logo_magical" if meta.theme == "magical" else "logo_2027"
    place_sprite(canvas, _sprite(logo + ".png"), margin+left-264, 30, 250, 158)
    rating_plate = compose_mai_rating_plate(_ASSETS_DIR, int(rating), target_h=52) or render_rating_plate(int(rating))
    canvas.alpha_composite(rating_plate, (x, 34))
    badge_x = x + rating_plate.width + 10
    if meta.class_rank > 0:
        place_sprite(canvas, _sprite(f"class/{min(25, meta.class_rank)}.png"), badge_x, 37, 72, 46)
        badge_x += 78
    idx = mai_course_sprite_index(meta.course_rank, meta.prober)
    course = _sprite(f"course/{idx}.png") or render_course_badge(idx)
    place_sprite(canvas, course, badge_x, 37, 108, 46)

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((x, 92, x+458, 147), 12, fill="white")
    font = get_font(30, bold=True)
    name = truncate_text(draw, sanitize_emoji(player_name), font, 426)
    draw.text((x+16, 119), name, font=font, fill="#172b52", anchor="lm")
    trophy = sanitize_emoji(meta.trophy_text or meta.plate_text)
    if trophy:
        font = get_font(17, bold=True)
        trophy = truncate_text(draw, trophy, font, 415)
        tw = int(draw.textlength(trophy, font=font)) + 44
        draw.rounded_rectangle((x, 154, x+tw, 187), 16, fill="#42337b", outline="#ffdc83", width=2)
        draw.text((x+tw//2, 170), trophy, font=font, fill="white", anchor="mm")

    old = sections[0][1] if sections else []
    new = sections[1][1] if len(sections) > 1 else []
    a, b = (round(sum(s.rating for s in group)) for group in (old, new))
    source = {"lxns": "落雪咖啡屋", "divingfish": "水鱼查分器"}.get(meta.prober, "maimai DX")
    draw.rounded_rectangle((x, 199, margin+left-20, 239), 12, fill="#eff7ff")
    draw.text((x+16, 219), f"旧曲 B35: {a}   +   新曲 B15: {b}   =   {a+b}",
              font=get_font(19, bold=True), fill="#173769", anchor="lm")
    draw.text((margin+left-38, 219), ("AP50   " if meta.ap_only else "") + source,
              font=get_font(17, bold=True), fill="#bb2775" if meta.ap_only else "#1760ae", anchor="rm")
    floor = min((int(s.rating) for s in old), default=0)
    rows = [(ds, [_calc_ra(ds, ach, factor) for _, ach, factor in _TABLE_RANKS])
            for ds in _select_table_ds_rows(floor)]
    right = margin + left + 18
    draw_rating_table(canvas, right, width-margin-right, rows, floor, _sprite)


def _draw_section_banner(
    canvas: Image.Image,
    sec_title: str,
    scores: list[UnifiedScore],
    *,
    y: int,
    width: int,
    margin: int,
    is_new: bool,
) -> int:
    stats = []
    if scores:
        total = round(sum(s.rating for s in scores))
        stats = [("谱面", str(len(scores))), ("合计", str(total)), ("均分", f"{total/len(scores):.1f}"),
                 ("地板", f"{min(s.rating for s in scores):.0f}")]
    return draw_score_section(canvas, margin, y, width, sanitize_emoji(sec_title), stats,
                              levels=[s.level_index for s in scores],
                              color="#bb306f" if is_new else "#2455b6")


@lru_cache(maxsize=6)
def _score_template(level):
    """只复用按难度配色的空白底板。曲绘、成绩和玩家信息在副本上绘制。"""
    color, ink, _, _ = _DIFF_STYLES.get(level, _DEFAULT_DIFF)
    tile = Image.new("RGBA", (332, 136))
    d = ImageDraw.Draw(tile)
    d.rounded_rectangle((0, 0, 331, 135), 14, fill="white", outline=ink, width=2)
    band = make_gradient_rect(326, 35, (ink, tuple((a+b)//2 for a, b in zip(ink, color))), radius=11)
    tile.alpha_composite(band, (3, 3))
    d.rectangle((3, 23, 110, 117), fill=ink)
    d.rounded_rectangle((3, 98, 328, 132), 10, fill=tint_white(color, .12))
    d.polygon([(3, 99), (130, 99), (114, 132), (13, 132), (3, 123)], fill=ink)
    return tile


def _draw_score_card(
    canvas: Image.Image,
    rank_num: int,
    score: UnifiedScore,
    cover: Image.Image | None,
    *,
    x: int,
    y: int,
    w: int,
    h: int,
) -> None:
    level = score.level_index if score.level_index in _DIFF_STYLES else -1
    color, ink, _, tag = _DIFF_STYLES.get(level, _DEFAULT_DIFF)
    card = _score_template(level).copy()
    draw = ImageDraw.Draw(card)
    if cover is not None:
        card.alpha_composite(round_clip(cover, (99, 94), 9), (7, 6))
    else:
        draw.rounded_rectangle((7, 6, 105, 99), 9, fill=tint_white(color, .18))
        draw.text((56, 56), "NO IMG", font=get_num_font(14), anchor="mm", fill=ink)
    marker = {1: "#ffdf69", 2: "#ccedff", 3: "#ffb782"}.get(rank_num, "#162343")
    draw.rounded_rectangle((8, 7, 47, 29), 6, fill=marker)
    draw.text((28, 18), f"#{rank_num}", font=get_score_font(16), anchor="mm",
              fill="#162343" if rank_num <= 3 else "white")
    kind = "dx" if (score.type or "").lower() == "dx" else "std"
    place_sprite(card, _sprite(f"type/{kind}.png") or render_chart_type_pill(kind), 9, 78, 58, 20)

    font = get_font(19, True)
    title = truncate_text(draw, " ".join(sanitize_emoji(score.title or "?").splitlines()), font, 203)
    draw.text((115, 20), title, font=font, fill="white", anchor="lm")
    ach = f"{score.achievements:.4f}%" if score.achievements is not None else "?"
    number_font = fit_score_font(ach, 24, 131)
    draw.text((115, 58), ach, font=number_font, fill="#19264b", anchor="lm")
    rank_key = (score.rate or "").lower().replace("+", "p")
    place_sprite(card, _sprite(f"rank/{rank_key}.png") or render_rank_badge(rank_key), 253, 42, 69, 32)
    stars = compute_dx_stars(score.dx_score, score.max_dx_score)
    if stars:
        strip = compose_dx_stars_sprite(_ASSETS_DIR, stars) or render_dx_stars(stars)
        card.alpha_composite(strip, (115, 77))
    if score.max_dx_score and score.dx_score is not None:
        dx = f"DX {score.dx_score}/{score.max_dx_score}"
        draw.text((320, 85), dx, font=fit_score_font(dx, 16, 120), fill="#344369", anchor="rm")
    draw.text((13, 115), tag, font=get_font(14, True), fill="white", anchor="lm")
    draw.text((114, 115), str(score.music_id), font=fit_score_font(str(score.music_id), 15, 55), fill="white", anchor="rm")
    for offset, value, fallback in ((134, score.fc, render_fc_badge), (165, score.fs, render_fs_badge)):
        code = (value or "blank").lower().replace("+", "p")
        place_sprite(card, _sprite(f"icon/{code}.png") or fallback(value), offset, 101, 30, 30)
    ds = f"{score.ds:.1f}" if score.ds is not None else "?"
    draw.text((208, 115), ds, font=get_score_font(18), fill=ink, anchor="lm")
    draw.text((259, 115), "→", font=get_font(17, True), fill=ink, anchor="mm")
    draw.text((319, 115), f"{score.rating:.0f}", font=get_score_font(24), fill=ink, anchor="rm")
    if card.size != (w, h):
        card = card.resize((w, h), Image.Resampling.LANCZOS)
    canvas.alpha_composite(card, (x, y))


def render_b50(
    player_name: str,
    rating: float,
    sections: list[tuple[str, list[UnifiedScore]]],
    covers: dict[int, Image.Image],
    *,
    meta: B50PlayerMeta | None = None,
    width: int = 1800,
    card_h: int = 136,
) -> Image.Image:
    """渲染官方多主题 5 列 maimai B50 图片（RGBA）。"""
    # 以 1800 像素设计坐标绘制，避免自定义宽度时名片和卡片内容溢出。
    if width != 1800:
        full = render_b50(player_name, rating, sections, covers, meta=meta, card_h=card_h)
        return full.resize((width, round(full.height * width / 1800)), Image.Resampling.LANCZOS)
    player_meta = meta or B50PlayerMeta()
    margin = 38
    cols = 5
    col_gap = 16
    row_gap = 14
    header_h = 266
    sec_banner_h = 54
    sec_top_gap = 16
    sec_bottom_gap = 12
    sec_between_gap = 24
    footer_h = 52

    card_w = max(200, (width - margin * 2 - col_gap * (cols - 1)) // cols)
    # 按列精确对齐实际左/右边距
    actual_grid_w = card_w * cols + col_gap * (cols - 1)
    grid_margin = (width - actual_grid_w) // 2

    # 预计算画布精确总高
    y_cursor = header_h + sec_top_gap
    non_empty_sections = [(title, scores) for title, scores in sections if scores]
    if not non_empty_sections:
        non_empty_sections = sections[:1] or [("Best 50", [])]

    for idx, (_sec_title, scores) in enumerate(non_empty_sections):
        rows = max(1, (len(scores) + cols - 1) // cols) if scores else 1
        y_cursor += sec_banner_h + sec_bottom_gap
        y_cursor += rows * card_h + max(0, rows - 1) * row_gap
        if idx < len(non_empty_sections) - 1:
            y_cursor += sec_between_gap

    total_h = max(620, y_cursor + 24 + footer_h)

    canvas = _build_background(width, total_h, player_meta)
    _draw_header(
        canvas,
        player_name,
        rating,
        sections,
        player_meta,
        width=width,
        margin=grid_margin,
    )

    y_cursor = header_h + sec_top_gap
    for idx, (sec_title, scores) in enumerate(non_empty_sections):
        is_new = any(k in sec_title.lower() for k in ("dx", "新", "当前", "b15"))
        y_cursor += _draw_section_banner(
            canvas,
            sec_title,
            scores,
            y=y_cursor,
            width=width,
            margin=grid_margin,
            is_new=is_new,
        )
        y_cursor += sec_bottom_gap

        if not scores:
            draw = ImageDraw.Draw(canvas)
            draw.text((width // 2, y_cursor + card_h // 2), "暂无该分区游玩记录", font=get_font(18), fill=(100, 116, 139, 255), anchor="mm")
            y_cursor += card_h
        else:
            for item_idx, s in enumerate(scores):
                row_i = item_idx // cols
                col_i = item_idx % cols
                cx = grid_margin + col_i * (card_w + col_gap)
                cy = y_cursor + row_i * (card_h + row_gap)
                _draw_score_card(
                    canvas,
                    item_idx + 1,
                    s,
                    covers.get(s.music_id),
                    x=cx,
                    y=cy,
                    w=card_w,
                    h=card_h,
                )
            rows = (len(scores) + cols - 1) // cols
            y_cursor += rows * card_h + max(0, rows - 1) * row_gap

        if idx < len(non_empty_sections) - 1:
            y_cursor += sec_between_gap

    # 页脚条
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    src_note = (
        "Data via DivingFish" if player_meta.prober == "divingfish"
        else ("Data via Lxns" if player_meta.prober == "lxns" else "maimai DX B50")
    )
    draw_footer_bar(
        canvas,
        width,
        total_h,
        footer_h,
        grid_margin,
        left_text=f"Generated at {ts}  |  {src_note}",
        right_text="AstrBot | Hachikei Chunimai",
        bg_fill=(255, 255, 255, 200),
        border_color=(186, 230, 253, 220),
        left_color=(71, 85, 105, 255),
        right_color=(30, 64, 175, 255),
    )

    return canvas
