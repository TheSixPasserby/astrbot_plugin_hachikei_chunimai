"""CHUNITHM B30 图片渲染（官方中二节奏 2027 / X-VERSE-X 5 列高分辨率卡片布局）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache

from PIL import Image, ImageDraw

from ..data.unified import UnifiedScore, chu_rank_label, chu_rating
from .badges import (
    make_gradient_rect,
    render_chu_chain_badge,
    render_chu_class_badge,
    render_chu_clear_badge,
    render_chu_default_avatar,
    render_chu_diff_pill,
    render_chu_fc_badge,
    render_chu_rating_plate,
    render_rank_badge,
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
    tint_dark,
    truncate_text,
)
from .emoji import sanitize_emoji
from .font import get_font, get_num_font
from .sprites import (
    chu_rating_word_key,
    chu_trophy_index,
    compose_chu_class_emblem,
    compose_chu_rating_sprite,
    load_game_sprite,
)

_ASSETS_DIR = ASSETS_DIR


def _sprite(path: str) -> Image.Image | None:
    return load_game_sprite(_ASSETS_DIR, "chu/" + path)


# CHUNITHM 6 难度主题配色：(主色 RGB, 浅色高对比文字 RGB, 卡片描边 RGBA, 发光左条 RGBA, 英文短标)
_CHU_DIFF_STYLES: dict[
    int,
    tuple[
        tuple[int, int, int],
        tuple[int, int, int],
        tuple[int, int, int, int],
        tuple[int, int, int, int],
        str,
    ],
] = {
    0: ((34, 197, 94), (134, 239, 172), (34, 197, 94, 165), (34, 197, 94, 255), "BAS"),
    1: ((245, 158, 11), (253, 224, 71), (245, 158, 11, 175), (250, 204, 21, 255), "ADV"),
    2: ((244, 63, 94), (253, 164, 175), (244, 63, 94, 170), (244, 63, 94, 255), "EXP"),
    3: ((168, 85, 247), (233, 213, 255), (168, 85, 247, 175), (192, 132, 252, 255), "MAS"),
    4: ((239, 68, 68), (252, 165, 165), (239, 68, 68, 225), (239, 68, 68, 255), "ULT"),
    5: ((34, 211, 238), (165, 243, 252), (103, 232, 249, 195), (244, 114, 182, 255), "WE"),
}
_DEFAULT_DIFF = ((100, 116, 139), (203, 213, 225), (148, 163, 184, 150), (148, 163, 184, 255), "?")

# 推分速查表评级与 CHUNITHM 分数锚点
_TABLE_RANKS: tuple[tuple[str, int], ...] = (
    ("S+", 990000),
    ("SS", 1000000),
    ("SS+", 1005000),
    ("SSS", 1007500),
    ("SSS+", 1009000),
)

_RANK_KEY_MAP = {
    "sss+": "sssp",
    "sss": "sss",
    "ss+": "ssp",
    "ss": "ss",
    "s+": "sp",
    "s": "s",
    "aaa": "aaa",
    "aa": "aa",
    "a": "a",
}


@dataclass(slots=True)
class B30PlayerMeta:
    """B30 顶部玩家档案与数据源元信息。"""

    prober: str = "lxns"
    over_power: float = 0.0
    over_power_progress: float = 0.0
    trophy_text: str = ""
    trophy_color: str = ""
    class_emblem_base: int = 0
    class_emblem_medal: int = 0
    avatar: Image.Image | None = None
    nameplate: Image.Image | None = None
    theme: str = "xversex"


@lru_cache(maxsize=4)
def _load_asset_image(filename: str) -> Image.Image | None:
    return _sprite(filename)


def _build_background(width: int, height: int) -> Image.Image:
    """构建中二节奏 2027（X-VERSE-X）双层背景（素材缺失时无缝降级为极光渐变）。"""
    raw_bg = _load_asset_image("bg_xversex_recents.jpg") or _load_asset_image("bg_verse_portrait.jpg")
    if raw_bg and raw_bg.width > raw_bg.height:
        tile = raw_bg.resize((width, round(width * raw_bg.height / raw_bg.width)), Image.Resampling.LANCZOS)
        tiled = Image.new("RGBA", (width, height))
        for y in range(0, height, tile.height):
            tiled.paste(tile, (0, y))
            tile = tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        raw_bg = tiled
    raw_banner = _load_asset_image("bg_xversex_new.jpg") or _load_asset_image("bg_verse_wide.jpg")
    return build_layered_background(
        width,
        height,
        raw_bg=raw_bg,
        raw_banner=raw_banner,
        fallback_stops=((11, 18, 40), (18, 32, 66), (25, 42, 78), (15, 23, 50)),
        veil_rgba=(10, 18, 44, 118),
        banner_max_h=300,
        banner_alpha=215,
    )


def _select_table_ds_rows(floor_ra: float) -> list[float]:
    """根据玩家 B30 地板 Rating 动态选取 5 个相邻定数行（步长 0.2，起点范围 [10.0, 14.6]）。"""
    if floor_ra <= 0:
        return [13.8, 14.0, 14.2, 14.4, 14.6]
    start = 10.0
    while start < 14.6:
        if chu_rating(start, 1009000) >= floor_ra:
            break
        start = round(start + 0.2, 1)
    start = max(10.0, min(start, 14.6))
    return [round(start + 0.2 * i, 1) for i in range(5)]


def _section_kind(sec_title: str) -> str:
    low = sec_title.lower()
    if "o30" in low or "overall" in low or "全曲" in low:
        return "overall"
    if "new" in low or "新" in low or "n20" in low:
        return "new"
    if "recent 50" in low or "r50" in low:
        return "recent50"
    if "recent" in low or "r10" in low or "最近" in low:
        return "recent"
    if "select" in low or "选" in low or "s10" in low:
        return "selection"
    return "best"


def _find_section_scores(sections: list[tuple[str, list[UnifiedScore]]], kind: str) -> list[UnifiedScore]:
    for title, scores in sections:
        if _section_kind(title) == kind:
            return scores
    return []


def _resolve_rank_key(score: UnifiedScore) -> str:
    if score.rate:
        raw = score.rate.strip().lower()
        return _RANK_KEY_MAP.get(raw, raw)
    if score.score is not None:
        lbl = chu_rank_label(score.score).lower()
        return _RANK_KEY_MAP.get(lbl, lbl)
    return ""


def _draw_header(
    canvas: Image.Image,
    player_name: str,
    rating: float,
    sections: list[tuple[str, list[UnifiedScore]]],
    meta: B30PlayerMeta,
    *,
    width: int,
    margin: int,
) -> None:
    left = int((width - margin*2 - 18)*0.57)
    x = margin + 228
    plate = meta.nameplate or _sprite("plate_default.png")
    avatar = meta.avatar or _sprite("char_default.png") or render_chu_default_avatar(174)
    draw_profile(canvas, margin, left, plate, avatar, dark=True)
    place_sprite(canvas, _sprite("logo_2027.png"), margin+left-246, 44, 232, 118)
    draw = ImageDraw.Draw(canvas)
    if meta.trophy_text:
        bar = _sprite(f"trophy/{chu_trophy_index(meta.trophy_color)}.png")
        place_sprite(canvas, bar, x, 32, 488, 48)
        font = get_font(19, bold=True)
        trophy = truncate_text(draw, sanitize_emoji(meta.trophy_text), font, 438)
        draw.text((x+244, 56), trophy, font=font, fill="#142144", stroke_width=2,
                  stroke_fill="white", anchor="mm")
    font = get_font(32, bold=True)
    name = truncate_text(draw, sanitize_emoji(player_name), font, 365)
    draw.text((x, 107), name, font=font, anchor="lm", fill="white")
    base, medal = meta.class_emblem_base, meta.class_emblem_medal
    emblem = compose_chu_class_emblem(_ASSETS_DIR, base, medal, 50) or render_chu_class_badge(base, medal)
    place_sprite(canvas, emblem, x+378, 82, 110, 50)
    rating_sprite = compose_chu_rating_sprite(_ASSETS_DIR, rating, target_h=40)
    if rating_sprite is not None:
        place_sprite(canvas, rating_sprite, x, 141, 268, 40)
    else:
        word = _sprite(f"rating_word/{chu_rating_word_key(rating)}.png")
        if word:
            place_sprite(canvas, word, x, 143, 132, 36)
            draw.text((x+142, 161), f"{rating:.2f}", font=get_num_font(40), fill="#ffeb9e", anchor="lm")
        else:
            canvas.alpha_composite(render_chu_rating_plate(rating), (x, 135))
    if meta.over_power:
        op = f"OP {meta.over_power:.2f} ({meta.over_power_progress:.2f}%)"
        draw.rounded_rectangle((x+276, 143, x+520, 180), 15, fill="#183761")
        draw.text((x+398, 161), op, font=get_font(17, bold=True), anchor="mm", fill="#acf4ff")
    labels = {"overall": "O30", "best": "B30", "new": "N20", "recent": "R10", "selection": "S10"}
    kinds = {_section_kind(title) for title, _ in sections}
    if "recent50" in kinds:
        labels["recent50"] = "R50"
    active = [k for k in labels if k in kinds] or ["best"]
    groups = [_find_section_scores(sections, k) for k in active]
    step = 520 // len(active)
    draw.rounded_rectangle((x, 199, x+520, 239), 12, fill="#111c39")
    for i, (label, scores) in enumerate(zip((labels[k] for k in active), groups)):
        avg = f"{sum(s.rating for s in scores)/len(scores):.2f}" if scores else "—"
        draw.text((x+step//2+step*i, 219), f"{label}   {avg}", font=get_font(18, bold=True),
                  fill="#c9eaff", anchor="mm")
    floor = min((s.rating for s in groups[0]), default=0)
    rows = [(ds, [chu_rating(ds, anchor) for _, anchor in _TABLE_RANKS])
            for ds in _select_table_ds_rows(floor)]
    right = margin + left + 18
    draw_rating_table(canvas, right, width-margin-right, rows, floor, _sprite, dark=True)


def _draw_section_banner(
    canvas: Image.Image,
    sec_title: str,
    scores: list[UnifiedScore],
    *,
    y: int,
    width: int,
    margin: int,
    kind: str,
) -> int:
    banner_h = 54
    x1, x2 = margin, width - margin

    if kind == "new":
        accent_stops = ((251, 191, 36), (249, 115, 22))
        outline = (253, 224, 71, 145)
    elif kind == "selection":
        accent_stops = ((192, 132, 252), (244, 114, 182))
        outline = (232, 121, 249, 145)
    else:
        accent_stops = ((34, 211, 238), (99, 102, 241))
        outline = (103, 232, 249, 145)

    draw_frosted_panel(
        canvas,
        (x1, y, x2, y + banner_h),
        radius=16,
        fill=(15, 23, 48, 228),
        outline=outline,
        shadow_color=(2, 6, 23),
        shadow_alpha=85,
    )
    draw = ImageDraw.Draw(canvas)

    bar = make_gradient_rect(10, banner_h - 18, accent_stops, angle="v", radius=5)
    canvas.alpha_composite(bar, (x1 + 14, y + 9))

    cy = y + banner_h // 2
    title_font = get_font(22, bold=True)
    draw.text((x1 + 36, cy), sanitize_emoji(sec_title), font=title_font, fill=(248, 250, 252, 255), anchor="lm")

    if scores:
        vals = [s.rating for s in scores]
        avg_ra = sum(vals) / len(vals)
        max_ra = max(vals)
        min_ra = min(vals)
        stats_chips = [
            (f"均值 {avg_ra:.2f}", tint_dark((6, 182, 212), 0.25), (165, 243, 252, 255), (34, 211, 238, 170)),
            (f"最高 {max_ra:.2f}", tint_dark((245, 158, 11), 0.22), (254, 240, 138, 255), (251, 191, 36, 170)),
            (f"地板 {min_ra:.2f}", tint_dark((168, 85, 247), 0.25), (233, 213, 255, 255), (192, 132, 252, 170)),
        ]
        chip_font = get_font(15, bold=True)
        rx = x2 - 14
        for text, c_bg, c_fg, c_border in reversed(stats_chips):
            cw = int(draw.textlength(text, font=chip_font)) + 26
            cx1 = rx - cw
            draw.rounded_rectangle([cx1, y + 11, rx, y + banner_h - 11], radius=16, fill=c_bg, outline=c_border[:3], width=1)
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
    frame = _sprite(f"frame/{min(score.level_index, 4)}.png")
    if frame:
        card = frame.resize((332, 141), Image.Resampling.LANCZOS)
        draw = ImageDraw.Draw(card)
        if cover:
            card.alpha_composite(round_clip(cover, (102, 94), 2), (8, 10))
        else:
            draw.text((59, 57), "NO IMG", font=get_font(15), fill="#42516d", anchor="mm")
        draw.rounded_rectangle((9, 11, 46, 32), 5, fill="#132342")
        draw.text((27, 21), f"#{rank_num}", font=get_num_font(13), fill="white", anchor="mm")
        if score.level_index == 5:
            tag = make_gradient_rect(102, 21, ((91, 235, 246), (255, 159, 222)), radius=3)
            card.alpha_composite(tag, (226, 44))
            draw.text((277, 54), "WORLD'S END", font=get_font(12, bold=True), fill="#182447", anchor="mm")
        font = get_font(18, bold=True)
        title = truncate_text(draw, sanitize_emoji(score.title or "?"), font, 201)
        draw.text((118, 24), title, font=font, fill="white", anchor="lm", stroke_width=1, stroke_fill="#243355")
        number = f"{score.score:,}" if score.score is not None else "?"
        if score.score is not None:
            font = get_num_font(17)
            for sz in (21, 20, 19, 18, 17):
                cand = get_num_font(sz)
                if draw.textlength(number, font=cand) <= 98:
                    font = cand
                    break
        else:
            font = get_font(21)
        draw.text((118, 61), number, font=font, fill="white", anchor="lm", stroke_width=1, stroke_fill="#243355")
        key = _resolve_rank_key(score)
        rank = _sprite(f"rank/{key}.png") or render_rank_badge(key)
        place_sprite(card, rank, 118, 78, 99, 18)
        # 三灯齐全时把 FullChain 放到评级右边。
        lamps = [(score.clear, render_chu_clear_badge), (score.full_combo, render_chu_fc_badge),
                 (score.full_chain, render_chu_chain_badge)]
        positions = iter(((10, 111), (102, 111), (232, 79)))
        for value, fallback in lamps:
            if value:
                key = value.lower().replace("+", "p")
                icon = _sprite(f"icon/{key}.png") or fallback(value)
                place_sprite(card, icon, *next(positions), 88, 16)
        ds = f"{score.ds:.1f}" if score.ds is not None else "?"
        draw.text((263, 118), f"{ds} → {score.rating:.2f}", font=get_font(15, bold=True),
                  fill="#19274b", anchor="mm")
        shadow = Image.new("RGBA", (w, h), (5, 8, 24, 95))
        canvas.alpha_composite(shadow, (x, y+4))
        canvas.alpha_composite(card.resize((w, h), Image.Resampling.LANCZOS), (x, y))
        return

    diff_color, diff_text_color, diff_border, bar_rgba, _diff_tag = _CHU_DIFF_STYLES.get(score.level_index, _DEFAULT_DIFF)
    is_ultima = score.level_index == 4
    base_fill = (22, 16, 26, 232) if is_ultima else (17, 25, 48, 228)

    draw_ambient_card_base(
        canvas,
        x,
        y,
        w,
        h,
        diff_color=diff_color,
        diff_border=diff_border,
        cover=cover,
        base_fill=base_fill,
        blur_alpha_min=12,
        blur_alpha_max=58,
        shadow_rgba=(2, 6, 23, 95),
        radius=16,
        accent_bar_color=bar_rgba,
    )

    draw = ImageDraw.Draw(canvas)

    # --- 左侧曲绘（98×98） ---
    cov_sz = 98
    cov_x = x + 17
    cov_y = y + (h - cov_sz) // 2
    draw.rounded_rectangle(
        [cov_x - 2, cov_y - 2, cov_x + cov_sz + 2, cov_y + cov_sz + 2],
        radius=13,
        fill=(15, 23, 42, 255),
        outline=diff_border[:3],
        width=2,
    )
    if cover is not None:
        cov_img = round_clip(cover, (cov_sz, cov_sz), 11)
        canvas.alpha_composite(cov_img, (cov_x, cov_y))
    else:
        placeholder = make_gradient_rect(cov_sz, cov_sz, ((30, 41, 59), (15, 23, 42)), radius=11)
        ImageDraw.Draw(placeholder).text(
            (cov_sz // 2, cov_sz // 2), "NO IMG", font=get_font(13, bold=True), fill=(148, 163, 184, 255), anchor="mm"
        )
        canvas.alpha_composite(placeholder, (cov_x, cov_y))

    # 曲绘左上角 CHUNITHM 难度胶囊
    diff_pill = render_chu_diff_pill(score.level_index, width=44, height=18)
    canvas.alpha_composite(diff_pill, (cov_x + 3, cov_y + 3))

    # 曲绘右下角 #序号 胶囊
    draw = ImageDraw.Draw(canvas)
    idx_txt = f"#{rank_num}"
    idx_font = get_num_font(11, bold=True)
    iw = int(draw.textlength(idx_txt, font=idx_font)) + 10
    ix2 = cov_x + cov_sz - 3
    iy2 = cov_y + cov_sz - 3
    draw.rounded_rectangle([ix2 - iw, iy2 - 18, ix2, iy2], radius=6, fill=(10, 15, 32, 255))
    draw.text((ix2 - iw // 2, iy2 - 9), idx_txt, font=idx_font, fill=(248, 250, 252, 255), anchor="mm")

    # --- 右侧信息区（四行清晰排布） ---
    rx = cov_x + cov_sz + 12
    rr = x + w - 12
    avail_w = rr - rx

    # Row 1: 曲名（白字高对比截断）
    title_font = get_font(16, bold=True)
    title_str = truncate_text(draw, sanitize_emoji(score.title or "?"), title_font, avail_w)
    draw.text((rx, y + 12), title_str, font=title_font, fill=(248, 250, 252, 255), anchor="lt")

    # Row 2: 拆分 7 位千分位大号分数（高位纯白，后 3 位按高分档位发光着色）
    score_y = y + 61
    if score.score is not None:
        s_val = int(score.score)
        s_str = f"{s_val:,}"
        if "," in s_str:
            cut = s_str.rfind(",") + 1
            hi_part, lo_part = s_str[:cut], s_str[cut:]
        else:
            hi_part, lo_part = s_str, ""

        if s_val >= 1010000:
            lo_color = (249, 168, 212, 255)
        elif s_val >= 1009000:
            lo_color = (253, 230, 138, 255)
        else:
            lo_color = (186, 230, 253, 255)

        hi_font = get_num_font(24, bold=True)
        lo_font = get_num_font(19, bold=True)
        draw.text((rx, score_y), hi_part, font=hi_font, fill=(248, 250, 252, 255), anchor="ls")
        hi_w = int(draw.textlength(hi_part, font=hi_font))
        if lo_part:
            draw.text((rx + hi_w + 1, score_y), lo_part, font=lo_font, fill=lo_color, anchor="ls")
    else:
        draw.text((rx, score_y), "-", font=get_font(24, bold=True), fill=(148, 163, 184, 255), anchor="ls")

    # Row 3: 左实色定数 -> Rating 胶囊，右 Clear Lamp 徽章
    row3_y = y + 81
    ds_txt = f"{score.ds:.1f}" if score.ds is not None else "?"
    clear_img = render_chu_clear_badge(score.clear, width=50, height=20)
    canvas.alpha_composite(clear_img, (rr - clear_img.width, row3_y - clear_img.height // 2))

    draw = ImageDraw.Draw(canvas)
    meta_font = get_font(12, bold=True)
    pill_text = f"{ds_txt} → {score.rating:.2f}"
    max_pill_w = max(76, avail_w - clear_img.width - 8)
    pill_text = truncate_text(draw, pill_text, meta_font, max_pill_w - 12)
    pw = min(max_pill_w, int(draw.textlength(pill_text, font=meta_font)) + 14)
    pill_bg = tint_dark(diff_color, 0.24, base=(24, 14, 22) if is_ultima else (18, 28, 54))
    draw.rounded_rectangle(
        [rx, row3_y - 11, rx + pw, row3_y + 11],
        radius=7,
        fill=pill_bg,
        outline=(*diff_color, 255),
        width=1,
    )
    draw.text((rx + pw // 2, row3_y), pill_text, font=meta_font, fill=(*diff_text_color, 255), anchor="mm")

    # Row 4: 立体评级 + FC/AJ/AJC + 铂/金FC 徽章组
    row4_y = y + h - 35
    bx = rx
    rank_key = _resolve_rank_key(score)
    rank_img = render_rank_badge(rank_key, width=60, height=24)
    canvas.alpha_composite(rank_img, (bx, row4_y))
    bx += rank_img.width + 6

    fc_img = render_chu_fc_badge(score.full_combo, width=50, height=24)
    canvas.alpha_composite(fc_img, (bx, row4_y))
    bx += fc_img.width + 6

    chain_img = render_chu_chain_badge(score.full_chain, width=54, height=24)
    if bx + chain_img.width <= rr + 2:
        canvas.alpha_composite(chain_img, (bx, row4_y))


def render_b30(
    player_name: str,
    rating: float,
    sections: list[tuple[str, list[UnifiedScore]]],
    covers: dict[int, Image.Image],
    *,
    meta: B30PlayerMeta | None = None,
    width: int = 1800,
    card_h: int = 141,
) -> Image.Image:
    """渲染官方 VERSE 5 列 CHUNITHM B30 图片（RGBA）。"""
    # 以 1800 像素设计坐标绘制，避免自定义宽度时名片和卡片内容溢出。
    if width != 1800:
        full = render_b30(player_name, rating, sections, covers, meta=meta, card_h=card_h)
        return full.resize((width, round(full.height * width / 1800)), Image.Resampling.LANCZOS)
    player_meta = meta or B30PlayerMeta()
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
    actual_grid_w = card_w * cols + col_gap * (cols - 1)
    grid_margin = (width - actual_grid_w) // 2

    non_empty_sections = [(title, scores) for title, scores in sections if scores]
    if not non_empty_sections:
        non_empty_sections = sections[:1] if sections else [("Best 30", [])]

    y_cursor = header_h + sec_top_gap
    for idx, (_sec_title, scores) in enumerate(non_empty_sections):
        rows = max(1, (len(scores) + cols - 1) // cols) if scores else 1
        y_cursor += sec_banner_h + sec_bottom_gap
        y_cursor += rows * card_h + max(0, rows - 1) * row_gap
        if idx < len(non_empty_sections) - 1:
            y_cursor += sec_between_gap

    total_h = max(620, y_cursor + 24 + footer_h)

    canvas = _build_background(width, total_h)
    _draw_header(
        canvas,
        player_name,
        float(rating or 0.0),
        sections,
        player_meta,
        width=width,
        margin=grid_margin,
    )

    y_cursor = header_h + sec_top_gap
    for idx, (sec_title, scores) in enumerate(non_empty_sections):
        y_cursor += _draw_section_banner(
            canvas,
            sec_title,
            scores,
            y=y_cursor,
            width=width,
            margin=grid_margin,
            kind=_section_kind(sec_title),
        )
        y_cursor += sec_bottom_gap

        if not scores:
            draw = ImageDraw.Draw(canvas)
            draw.text(
                (width // 2, y_cursor + card_h // 2),
                "暂无该分区游玩记录",
                font=get_font(18),
                fill=(148, 163, 184, 255),
                anchor="mm",
            )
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

    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    draw_footer_bar(
        canvas,
        width,
        total_h,
        footer_h,
        grid_margin,
        left_text=f"Generated at {ts}  |  Data via Lxns (CHUNITHM)",
        right_text="AstrBot | Hachikei Chunimai",
        bg_fill=(11, 18, 40, 212),
        border_color=(103, 232, 249, 130),
        left_color=(148, 163, 184, 255),
        right_color=(165, 243, 252, 255),
    )

    return canvas
