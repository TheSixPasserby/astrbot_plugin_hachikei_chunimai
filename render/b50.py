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
    draw_ambient_card_base,
    draw_footer_bar,
    draw_frosted_panel,
    draw_profile,
    draw_rating_table,
    place_sprite,
    round_clip,
    tint_white,
    truncate_text,
)
from .emoji import sanitize_emoji
from .font import get_font, get_num_font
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


@lru_cache(maxsize=4)
def _load_asset_image(filename: str) -> Image.Image | None:
    return _sprite(filename)


def _build_background(width: int, height: int, meta: B50PlayerMeta) -> Image.Image:
    theme = meta.theme if meta.theme in ("circle", "prism", "magical") else "circle"
    bg = _load_asset_image(f"bg_{theme}.jpg")
    if bg and bg.width > bg.height:
        tile = bg.resize((width, round(width * bg.height / bg.width)), Image.Resampling.LANCZOS)
        bg = Image.new("RGBA", (width, height))
        for y in range(0, height, tile.height):
            bg.paste(tile, (0, y))
            tile = tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    veil = (255, 250, 255, 76) if theme == "circle" else (255, 255, 255, 42)
    return build_layered_background(
        width, height, raw_bg=bg, raw_banner=meta.frame or _sprite("frame_default.png"),
        banner_alpha=170 if meta.frame else 35,
        fallback_stops=((255, 212, 238), (240, 224, 255), (220, 240, 255), (248, 244, 255)),
        veil_rgba=veil,
    )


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
    place_sprite(canvas, _sprite(logo + ".png"), margin+left-246, 42, 228, 128)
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
    banner_h = 54
    x1, x2 = margin, width - margin

    draw_frosted_panel(
        canvas,
        (x1, y, x2, y + banner_h),
        radius=16,
        fill=(255, 255, 255, 225),
        outline=(186, 230, 253, 240) if not is_new else (221, 214, 254, 240),
        shadow_alpha=24,
    )
    draw = ImageDraw.Draw(canvas)

    # 左侧棱镜渐变装饰竖条 + 菱形角标
    accent_stops = ((244, 114, 182), (139, 92, 246)) if is_new else ((14, 165, 233), (99, 102, 241))
    bar = make_gradient_rect(10, banner_h - 18, accent_stops, angle="v", radius=5)
    canvas.alpha_composite(bar, (x1 + 14, y + 9))

    cy = y + banner_h // 2
    title_font = get_font(22, bold=True)
    clean_title = sanitize_emoji(sec_title)
    draw.text((x1 + 36, cy), clean_title, font=title_font, fill=(15, 23, 42, 255), anchor="lm")

    # 右侧实时统计芯片：合计 / 均分 / 地板
    if scores:
        total_ra = int(round(sum(s.rating for s in scores)))
        avg_ra = total_ra / len(scores)
        floor_ra = int(round(min(s.rating for s in scores)))
        stats_chips = [
            (f"合计 {total_ra}", (239, 246, 255, 255), (30, 64, 175, 255)),
            (f"均分 {avg_ra:.1f}", (240, 253, 250, 255), (15, 118, 110, 255)),
            (f"地板 {floor_ra}", (250, 245, 255, 255), (107, 33, 168, 255)),
        ]
        chip_font = get_font(15, bold=True)
        rx = x2 - 14
        for text, c_bg, c_fg in reversed(stats_chips):
            cw = int(draw.textlength(text, font=chip_font)) + 26
            cx1 = rx - cw
            draw.rounded_rectangle([cx1, y + 11, rx, y + banner_h - 11], radius=16, fill=c_bg, outline=(203, 213, 225, 255), width=1)
            draw.text(((cx1 + rx) // 2, cy), text, font=chip_font, fill=c_fg, anchor="mm")
            rx = cx1 - 10

    return banner_h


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
    diff_color, diff_text_color, diff_border, diff_tag = _DIFF_STYLES.get(score.level_index, _DEFAULT_DIFF)

    draw_ambient_card_base(
        canvas,
        x,
        y,
        w,
        h,
        diff_color=diff_color,
        diff_border=diff_border,
        cover=cover,
        base_fill=(255, 255, 255, 236),
        blur_alpha_min=10,
        blur_alpha_max=48,
        shadow_rgba=(15, 23, 42, 26),
        radius=16,
    )

    draw = ImageDraw.Draw(canvas)

    cx, cy = x+16, y+16
    if cover:
        canvas.alpha_composite(round_clip(cover, (104, 104), 11), (cx, cy))
    else:
        draw.rounded_rectangle((cx, cy, cx+104, cy+104), 11, fill=tint_white(diff_color, .25))
        draw.text((cx+52, cy+52), "NO IMG", font=get_font(14), anchor="mm", fill="white")
    kind = "dx" if (score.type or "").lower() == "dx" else "std"
    pill = _sprite(f"type/{kind}.png") or render_chart_type_pill(kind)
    place_sprite(canvas, pill, cx+2, cy+3, 62, 18)
    draw.rounded_rectangle((cx+60, cy+82, cx+103, cy+103), 7, fill=diff_text_color)
    draw.text((cx+82, cy+92), diff_tag, font=get_font(12, bold=True), fill="white", anchor="mm")

    rx, end = x+129, x+w-9
    stars = compute_dx_stars(score.dx_score, score.max_dx_score)
    if stars:
        strip = compose_dx_stars_sprite(_ASSETS_DIR, stars) or render_dx_stars(stars)
        canvas.alpha_composite(strip, (end-strip.width, y+8))
    draw.text((rx, y+16), f"#{rank_num}", font=get_num_font(15), fill=diff_text_color, anchor="lm")
    draw.text((rx+36, y+16), f"ID {score.music_id}", font=get_font(12), fill="#52607a", anchor="lm")
    font = get_font(17, bold=True)
    title = truncate_text(draw, sanitize_emoji(score.title or "?"), font, end-rx)
    draw.text((rx, y+42), title, font=font, fill="#112042", anchor="lm")
    ach = f"{score.achievements:.4f}%" if score.achievements is not None else "?"
    if score.achievements is not None:
        font = get_num_font(15)
        for sz in (19, 18, 17, 16, 15):
            cand = get_num_font(sz)
            if draw.textlength(ach, font=cand) <= end - rx - 86:
                font = cand
                break
    else:
        font = get_font(19)
    draw.text((rx, y+74), ach, font=font, fill=diff_text_color, anchor="lm")
    ds = f"{score.ds:.1f}" if score.ds is not None else "?"
    draw.rounded_rectangle((end-80, y+60, end, y+88), 8, fill=diff_text_color)
    draw.text((end-40, y+74), f"{ds} → {score.rating:.0f}", font=get_font(12, bold=True),
              fill="white", anchor="mm")
    key = (score.rate or "").lower().replace("+", "p")
    rank = _sprite(f"rank/{key}.png") or render_rank_badge(key)
    place_sprite(canvas, rank, rx, y+94, 62, 30)
    for offset, value, fallback in ((60, score.fc, render_fc_badge), (86, score.fs, render_fs_badge)):
        code = (value or "blank").lower().replace("+", "p")
        icon = _sprite(f"icon/{code}.png") or fallback(value)
        place_sprite(canvas, icon, rx+offset, y+96, 26, 26)
    if score.max_dx_score and score.dx_score is not None:
        draw.text((end, y+109), f"{score.dx_score}/{score.max_dx_score}",
                  font=get_font(11, bold=True), fill="#42516d", anchor="rm")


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
