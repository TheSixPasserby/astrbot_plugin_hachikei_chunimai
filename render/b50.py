"""maimai B50 图片渲染（原创「棱镜晴空街机风」5 列高分辨率卡片布局）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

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
from .emoji import sanitize_emoji
from .font import get_font, get_num_font

_ASSETS_DIR = Path(__file__).resolve().parent / "assets"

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


def _tint_white(rgb: tuple[int, int, int], ratio: float) -> tuple[int, int, int, int]:
    """将主色按比例与纯白混合得到实色（Alpha=255），避免 RGBA 直接覆写破坏透明度。"""
    return (
        int(255 * (1.0 - ratio) + rgb[0] * ratio),
        int(255 * (1.0 - ratio) + rgb[1] * ratio),
        int(255 * (1.0 - ratio) + rgb[2] * ratio),
        255,
    )


@lru_cache(maxsize=4)
def _load_asset_image(filename: str) -> Image.Image | None:
    p = _ASSETS_DIR / filename
    if not p.exists():
        return None
    try:
        with Image.open(p) as im:
            return im.convert("RGB")
    except OSError:
        return None


def _build_background(width: int, height: int) -> Image.Image:
    """构建晴空棱镜主题全图背景（优先加载原创艺术素材，缺失时优雅降级为渐变背景）。"""
    raw_bg = _load_asset_image("b50_bg.jpg")
    if raw_bg is not None:
        bg = ImageOps.fit(raw_bg, (width, height), method=Image.Resampling.LANCZOS).convert("RGBA")
    else:
        bg = make_gradient_rect(
            width,
            height,
            ((192, 234, 255), (224, 244, 255), (242, 236, 255), (248, 244, 255)),
            angle="v",
        )

    banner_h = min(300, max(200, int(height * 0.14)))
    raw_banner = _load_asset_image("b50_banner.jpg")
    if raw_banner is not None:
        banner = ImageOps.fit(raw_banner, (width, banner_h), method=Image.Resampling.LANCZOS).convert("RGBA")
        # 底部 84px 线性渐隐羽化融合到主背景
        fade_h = min(88, banner_h // 2)
        alpha = np.full((banner_h, width), 235, dtype=np.uint8)
        alpha[banner_h - fade_h :] = np.linspace(235, 0, fade_h, dtype=np.uint8)[:, None]
        banner.putalpha(Image.fromarray(alpha, mode="L"))
        bg.alpha_composite(banner, (0, 0))

    # 全图叠加柔和亮白雾层，保证前景卡片与文字清晰通透
    veil = Image.new("RGBA", (width, height), (255, 255, 255, 42))
    bg.alpha_composite(veil)
    return bg


def _round_clip(im: Image.Image, size: tuple[int, int], radius: int) -> Image.Image:
    fitted = ImageOps.fit(im.convert("RGBA"), size, method=Image.Resampling.LANCZOS)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], radius=radius, fill=255)
    fitted.putalpha(mask)
    return fitted


def _truncate_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> str:
    if max_width <= 24 or draw.textlength(text, font=font) <= max_width:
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


def _draw_frosted_panel(
    canvas: Image.Image,
    box: tuple[int, int, int, int],
    *,
    radius: int = 20,
    fill: tuple[int, int, int, int] = (255, 255, 255, 214),
    outline: tuple[int, int, int, int] = (255, 255, 255, 245),
    shadow_alpha: int = 34,
) -> None:
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    overlay = Image.new("RGBA", (w + 16, h + 16), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    # 柔和投影
    od.rounded_rectangle([8, 12, w + 8, h + 12], radius=radius, fill=(30, 58, 138, shadow_alpha))
    od.rounded_rectangle([8, 6, w + 8, h + 6], radius=radius, fill=fill, outline=outline, width=2)
    canvas.alpha_composite(overlay, (x1 - 8, y1 - 6))


def _draw_header(
    canvas: Image.Image,
    player_name: str,
    rating: float,
    sections: list[tuple[str, list[UnifiedScore]]],
    meta: B50PlayerMeta,
    *,
    width: int,
    margin: int,
    header_h: int,
) -> None:
    card_y1 = 18
    card_y2 = header_h - 8
    card_h = card_y2 - card_y1
    gap = 18
    left_w = int((width - margin * 2 - gap) * 0.56)
    left_x1 = margin
    left_x2 = left_x1 + left_w
    right_x1 = left_x2 + gap
    right_x2 = width - margin

    # --- 左卡：玩家名片 ---
    _draw_frosted_panel(canvas, (left_x1, card_y1, left_x2, card_y2), radius=22, fill=(255, 255, 255, 218))
    draw = ImageDraw.Draw(canvas)

    # 头像（支持真实头像或原创默认头像）
    av_size = 128
    av_x = left_x1 + 24
    av_y = card_y1 + 22
    if meta.avatar is not None:
        av_img = _round_clip(meta.avatar, (av_size, av_size), 22)
    else:
        av_img = render_default_avatar(av_size)

    # 头像白边与阴影
    av_frame = Image.new("RGBA", (av_size + 12, av_size + 12), (0, 0, 0, 0))
    afd = ImageDraw.Draw(av_frame)
    afd.rounded_rectangle([4, 6, av_size + 8, av_size + 10], radius=24, fill=(15, 23, 42, 42))
    afd.rounded_rectangle([2, 2, av_size + 6, av_size + 6], radius=24, fill=(255, 255, 255, 245))
    av_frame.alpha_composite(av_img, (4, 4))
    canvas.alpha_composite(av_frame, (av_x - 4, av_y - 4))

    # 头像下方的数据源小胶囊
    prober_map = {
        "divingfish": ("水鱼查分器", ((14, 165, 233), (37, 99, 235))),
        "lxns": ("落雪咖啡屋", ((139, 92, 246), (109, 40, 217))),
    }
    p_label, p_stops = prober_map.get(meta.prober.lower(), ("maimai DX", ((59, 130, 246), (99, 102, 241))))
    prober_pill = make_gradient_rect(av_size, 30, p_stops, angle="h", radius=15, glossy=True, border_color=(255, 255, 255, 220), border_width=1)
    ImageDraw.Draw(prober_pill).text((av_size // 2, 15), p_label, font=get_font(14, bold=True), fill=(255, 255, 255, 255), anchor="mm")
    canvas.alpha_composite(prober_pill, (av_x, av_y + av_size + 12))

    # 名片右半部
    info_x = av_x + av_size + 24
    info_r = left_x2 - 22

    # Row 1: Rating 框 + 段位徽章 + 右上标签
    rating_int = int(round(rating))
    r_plate = render_rating_plate(rating_int, width=224, height=50)
    canvas.alpha_composite(r_plate, (info_x, card_y1 + 20))

    badge_cursor = info_x + r_plate.width + 12
    course_img = render_course_badge(meta.course_rank, height=38) if meta.course_rank > 0 else None
    if course_img is not None:
        canvas.alpha_composite(course_img, (badge_cursor, card_y1 + 26))
        badge_cursor += course_img.width + 10

    mode_pill_w = min(195, max(120, info_r - badge_cursor))
    if mode_pill_w >= 120:
        mode_pill = make_gradient_rect(
            mode_pill_w, 34, ((241, 245, 249), (224, 242, 254)), angle="h", radius=17, border_color=(125, 211, 252, 210), border_width=2
        )
        ImageDraw.Draw(mode_pill).text(
            (mode_pill_w // 2, 17), "PRISM SKY | B50", font=get_num_font(13, bold=True), fill=(30, 64, 175, 255), anchor="mm"
        )
        canvas.alpha_composite(mode_pill, (info_r - mode_pill_w, card_y1 + 28))

    # Row 2: 玩家姓名条（含称号/牌子可选右侧徽标）
    name_y = card_y1 + 82
    name_h = 62
    name_bar_w = info_r - info_x
    name_bar = make_gradient_rect(
        name_bar_w,
        name_h,
        ((255, 255, 255), (248, 250, 252)),
        angle="h",
        radius=14,
        border_color=(186, 230, 253, 240),
        border_width=2,
    )
    nb_draw = ImageDraw.Draw(name_bar)
    extra_tag = sanitize_emoji(meta.plate_text or meta.trophy_text).strip()
    extra_reserve = 0
    if extra_tag:
        tag_font = get_font(14, bold=True)
        extra_tag = _truncate_text(nb_draw, extra_tag, tag_font, 220)
        tw = int(nb_draw.textlength(extra_tag, font=tag_font)) + 26
        extra_reserve = tw + 12
        nb_draw.rounded_rectangle(
            [name_bar_w - tw - 10, 14, name_bar_w - 10, name_h - 14],
            radius=12,
            fill=(239, 246, 255, 255),
            outline=(147, 197, 253, 220),
            width=1,
        )
        nb_draw.text((name_bar_w - tw // 2 - 10, name_h // 2), extra_tag, font=tag_font, fill=(37, 99, 235, 255), anchor="mm")

    name_font = get_font(29, bold=True)
    disp_name = _truncate_text(nb_draw, sanitize_emoji(player_name or "玩家"), name_font, name_bar_w - 36 - extra_reserve)
    nb_draw.text((18, name_h // 2), disp_name, font=name_font, fill=(15, 23, 42, 255), anchor="lm")
    canvas.alpha_composite(name_bar, (info_x, name_y))

    # Row 3: 底部 Rating 构成汇总栏（自动从传入 sections 统计 B35 + B15）
    sum_y = card_y1 + 158
    sum_h = 44
    b35_scores = sections[0][1] if len(sections) >= 1 else []
    b15_scores = sections[1][1] if len(sections) >= 2 else []
    b35_sum = int(round(sum(s.rating for s in b35_scores[:35])))
    b15_sum = int(round(sum(s.rating for s in b15_scores[:15])))
    sum_pill = make_gradient_rect(
        name_bar_w,
        sum_h,
        ((239, 246, 255), (245, 243, 255)),
        angle="h",
        radius=12,
        border_color=(191, 219, 254, 220),
        border_width=1,
    )
    sd = ImageDraw.Draw(sum_pill)
    sum_text = f"旧版本 B35：{b35_sum}    +    当前版本 B15：{b15_sum}    =    总计 {rating_int}"
    sd.text((name_bar_w // 2, sum_h // 2), sum_text, font=get_font(17, bold=True), fill=(30, 58, 138, 255), anchor="mm")
    canvas.alpha_composite(sum_pill, (info_x, sum_y))

    # --- 右卡：动态 Rating 推分速查表 ---
    _draw_frosted_panel(canvas, (right_x1, card_y1, right_x2, card_y2), radius=22, fill=(255, 255, 255, 222))
    draw = ImageDraw.Draw(canvas)

    floor_ra = int(round(min((s.rating for s in b35_scores[:35]), default=0)))
    ds_rows = _select_table_ds_rows(floor_ra)

    t_pad_x = 18
    t_x1 = right_x1 + t_pad_x
    t_x2 = right_x2 - t_pad_x
    t_w = t_x2 - t_x1

    # 表顶提示栏
    draw.text((t_x1 + 4, card_y1 + 24), "推分速查表", font=get_font(18, bold=True), fill=(15, 23, 42, 255), anchor="lm")
    floor_label = f"B35 地板 {floor_ra}（高亮为可提分档）" if floor_ra > 0 else "现行 DX Rating 速查（S+ ~ SSS+）"
    draw.text((t_x2 - 4, card_y1 + 24), floor_label, font=get_font(13, bold=False), fill=(71, 85, 105, 255), anchor="rm")

    # 网格 6 列 × 6 行
    grid_y1 = card_y1 + 46
    grid_y2 = card_y2 - 16
    row_h = (grid_y2 - grid_y1) / 6.0
    col_w = t_w / 6.0

    # 表头渐变条
    hdr_rect = make_gradient_rect(t_w, max(1, int(row_h)), ((56, 189, 248), (99, 102, 241)), angle="h", radius=8)
    canvas.alpha_composite(hdr_rect, (t_x1, grid_y1))
    draw = ImageDraw.Draw(canvas)

    headers = ["定数", "S+", "SS", "SS+", "SSS", "SSS+"]
    for c_idx, title in enumerate(headers):
        cx = int(t_x1 + (c_idx + 0.5) * col_w)
        cy = int(grid_y1 + row_h * 0.5)
        h_font = get_font(14, bold=True) if c_idx == 0 else get_num_font(14, bold=True)
        draw.text((cx, cy), title, font=h_font, fill=(255, 255, 255, 255), anchor="mm")

    for r_idx, ds in enumerate(ds_rows, start=1):
        ry1 = int(grid_y1 + r_idx * row_h)
        ry2 = int(grid_y1 + (r_idx + 1) * row_h)
        cy = (ry1 + ry2) // 2
        if r_idx % 2 == 1:
            draw.rectangle([t_x1, ry1, t_x2, ry2], fill=(241, 245, 249, 255))

        # 第 0 列：定数
        ds_cx = int(t_x1 + 0.5 * col_w)
        draw.text((ds_cx, cy), f"{ds:.1f}", font=get_num_font(15, bold=True), fill=(30, 58, 138, 255), anchor="mm")

        for c_idx, (_rank_name, ach, factor) in enumerate(_TABLE_RANKS, start=1):
            ra_val = _calc_ra(ds, ach, factor)
            cx1 = int(t_x1 + c_idx * col_w)
            cx2 = int(t_x1 + (c_idx + 1) * col_w)
            cx = (cx1 + cx2) // 2

            is_upgrade = floor_ra == 0 or ra_val > floor_ra
            if is_upgrade:
                gain = ra_val - floor_ra if floor_ra > 0 else 0
                cell_fill = (207, 250, 254, 255) if gain <= 10 else (219, 234, 254, 255)
                draw.rounded_rectangle([cx1 + 3, ry1 + 2, cx2 - 3, ry2 - 2], radius=6, fill=cell_fill)
                draw.text((cx, cy), str(ra_val), font=get_num_font(15, bold=True), fill=(15, 23, 42, 255), anchor="mm")
            elif ra_val == floor_ra:
                draw.text((cx, cy), str(ra_val), font=get_num_font(14, bold=False), fill=(100, 116, 139, 255), anchor="mm")

    # 细网格线
    draw.rounded_rectangle([t_x1, grid_y1, t_x2, grid_y2], radius=8, outline=(147, 197, 253, 210), width=2)
    for c_idx in range(1, 6):
        lx = int(t_x1 + c_idx * col_w)
        draw.line([(lx, grid_y1 + int(row_h)), (lx, grid_y2)], fill=(203, 213, 225, 190), width=1)
    for r_idx in range(2, 6):
        ly = int(grid_y1 + r_idx * row_h)
        draw.line([(t_x1, ly), (t_x2, ly)], fill=(203, 213, 225, 190), width=1)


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
    w = x2 - x1

    _draw_frosted_panel(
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
            draw.rounded_rectangle([cx1, y + 11, rx, y + banner_h - 11], radius=16, fill=c_bg, outline=(203, 213, 225, 200), width=1)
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

    # 卡片独立图层（做圆角裁切 + 封面右半侧氛围模糊 + 左侧光条）
    card = Image.new("RGBA", (w, h), (255, 255, 255, 236))

    # 右侧封面氛围光晕（仅作为低饱和柔光，保证深色字体极高对比度）
    if cover is not None:
        blur_bg = ImageOps.fit(cover.convert("RGBA"), (w, h), method=Image.Resampling.BILINEAR)
        blur_bg = blur_bg.filter(ImageFilter.GaussianBlur(radius=14))
        # 从左向右逐渐显出极其柔和的 16% 封面色彩
        arr = np.array(blur_bg, dtype=np.uint8)
        alpha_grad = np.linspace(10, 48, w, dtype=np.uint8)[None, :]
        arr[:, :, 3] = alpha_grad
        card.alpha_composite(Image.fromarray(arr, mode="RGBA"))

    # 圆角遮罩裁切
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=16, fill=255)
    card.putalpha(mask)

    cd = ImageDraw.Draw(card)
    # 左侧 7px 发光难度色条
    cd.rounded_rectangle([4, 8, 11, h - 9], radius=4, fill=(*diff_color, 255))
    # Re:MASTER 白谱顶部淡淡粉紫高光，其余常规细边
    cd.rounded_rectangle([0, 0, w - 1, h - 1], radius=16, outline=diff_border, width=2)

    # 投影合并到主画布
    shadow = Image.new("RGBA", (w + 10, h + 10), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([5, 7, w + 5, h + 7], radius=16, fill=(15, 23, 42, 26))
    canvas.alpha_composite(shadow, (x - 5, y - 3))
    canvas.alpha_composite(card, (x, y))

    draw = ImageDraw.Draw(canvas)

    # --- 左侧曲绘（96×96） ---
    cov_sz = 96
    cov_x = x + 17
    cov_y = y + (h - cov_sz) // 2
    draw.rounded_rectangle(
        [cov_x - 2, cov_y - 2, cov_x + cov_sz + 2, cov_y + cov_sz + 2],
        radius=13,
        fill=(255, 255, 255, 255),
        outline=(*diff_color, 180),
        width=2,
    )
    if cover is not None:
        cov_img = _round_clip(cover, (cov_sz, cov_sz), 11)
        canvas.alpha_composite(cov_img, (cov_x, cov_y))
    else:
        placeholder = make_gradient_rect(cov_sz, cov_sz, ((226, 232, 240), (203, 213, 225)), radius=11)
        ImageDraw.Draw(placeholder).text((cov_sz // 2, cov_sz // 2), "NO IMG", font=get_num_font(13, bold=True), fill=(100, 116, 139, 255), anchor="mm")
        canvas.alpha_composite(placeholder, (cov_x, cov_y))

    # 曲绘左上角 DX/STD 胶囊
    if score.type:
        type_pill = render_chart_type_pill(score.type, width=40, height=18)
        canvas.alpha_composite(type_pill, (cov_x + 3, cov_y + 3))

    # 曲绘右下角 #序号 胶囊
    draw = ImageDraw.Draw(canvas)
    idx_txt = f"#{rank_num}"
    idx_font = get_num_font(11, bold=True)
    iw = int(draw.textlength(idx_txt, font=idx_font)) + 10
    ix2 = cov_x + cov_sz - 3
    iy2 = cov_y + cov_sz - 3
    draw.rounded_rectangle([ix2 - iw, iy2 - 18, ix2, iy2], radius=6, fill=(15, 23, 42, 195))
    draw.text((ix2 - iw // 2, iy2 - 9), idx_txt, font=idx_font, fill=(255, 255, 255, 255), anchor="mm")

    # --- 右侧信息区（四行清晰排布） ---
    rx = cov_x + cov_sz + 12
    rr = x + w - 12
    avail_w = rr - rx

    # Row 1: 曲名（独占整行宽度，智能省略截断）
    title_font = get_font(16, bold=True)
    title_str = _truncate_text(draw, sanitize_emoji(score.title or "?"), title_font, avail_w)
    draw.text((rx, y + 12), title_str, font=title_font, fill=(15, 23, 42, 255), anchor="lt")

    # Row 2: 拆分大号达成率（100.5702% -> 整数大字 + 小数与百分号稍小，同基线对齐）
    ach_y = y + 60
    if score.achievements is not None:
        ach_str = f"{score.achievements:.4f}%"
        dot_pos = ach_str.find(".")
        int_part = ach_str[:dot_pos] if dot_pos != -1 else ach_str
        dec_part = ach_str[dot_pos:] if dot_pos != -1 else ""
        int_font = get_num_font(27, bold=True)
        dec_font = get_num_font(18, bold=True)
        draw.text((rx, ach_y), int_part, font=int_font, fill=(15, 23, 42, 255), anchor="ls")
        int_w = int(draw.textlength(int_part, font=int_font))
        draw.text((rx + int_w + 1, ach_y), dec_part, font=dec_font, fill=(51, 65, 85, 255), anchor="ls")
    else:
        draw.text((rx, ach_y), "-", font=get_num_font(24, bold=True), fill=(100, 116, 139, 255), anchor="ls")

    # Row 3: 左侧「难度 + 定数 -> Rating」，右侧 5 颗 DX 星标
    row3_y = y + 79
    ds_txt = f"{score.ds:.1f}" if score.ds is not None else "?"
    ra_int = int(round(score.rating))
    stars = compute_dx_stars(score.dx_score, score.max_dx_score)
    stars_img = render_dx_stars(stars, height=15)

    meta_font = get_num_font(12, bold=True)
    pill_text = f"{diff_tag} {ds_txt} -> {ra_int}"
    max_pill_w = max(84, avail_w - stars_img.width - 8)
    pill_text = _truncate_text(draw, pill_text, meta_font, max_pill_w - 12)
    pw = min(max_pill_w, int(draw.textlength(pill_text, font=meta_font)) + 14)
    draw.rounded_rectangle(
        [rx, row3_y - 11, rx + pw, row3_y + 11],
        radius=7,
        fill=_tint_white(diff_color, 0.14),
        outline=(*diff_color, 255),
        width=1,
    )
    draw.text((rx + pw // 2, row3_y), pill_text, font=meta_font, fill=(*diff_text_color, 255), anchor="mm")

    canvas.alpha_composite(stars_img, (rr - stars_img.width, row3_y - stars_img.height // 2))

    # Row 4: 立体评级 + FC + FS 徽章组（3x 超采样）
    row4_y = y + h - 35
    bx = rx
    rank_img = render_rank_badge(score.rate, width=64, height=24)
    canvas.alpha_composite(rank_img, (bx, row4_y))
    bx += rank_img.width + 6

    fc_img = render_fc_badge(score.fc, width=44, height=24)
    canvas.alpha_composite(fc_img, (bx, row4_y))
    bx += fc_img.width + 6

    fs_img = render_fs_badge(score.fs, width=46, height=24)
    if bx + fs_img.width <= rr + 2:
        canvas.alpha_composite(fs_img, (bx, row4_y))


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
    """渲染原创「棱镜晴空街机风」5 列 maimai B50 图片（RGBA）。"""
    player_meta = meta or B50PlayerMeta()
    margin = 28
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
        non_empty_sections = sections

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
        rating,
        sections,
        player_meta,
        width=width,
        margin=grid_margin,
        header_h=header_h,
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
    draw = ImageDraw.Draw(canvas)
    fy = total_h - footer_h
    draw.rectangle([0, fy, width, total_h], fill=(255, 255, 255, 200))
    draw.line([(0, fy), (width, fy)], fill=(186, 230, 253, 220), width=2)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    src_note = (
        "Data via DivingFish" if player_meta.prober == "divingfish"
        else ("Data via Lxns" if player_meta.prober == "lxns" else "maimai DX B50")
    )
    footer_font = get_font(15, bold=False)
    draw.text((grid_margin, fy + footer_h // 2), f"Generated at {ts}  |  {src_note}", font=footer_font, fill=(71, 85, 105, 255), anchor="lm")
    draw.text((width - grid_margin, fy + footer_h // 2), "AstrBot | Hachikei Chunimai", font=get_font(15, bold=True), fill=(30, 64, 175, 255), anchor="rm")

    return canvas
