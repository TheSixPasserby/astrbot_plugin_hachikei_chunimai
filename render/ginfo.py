"""maimai DX 全服统计（ginfo）2027 高清卡片渲染。

仅依赖标准库、Pillow 与 render.*，严格保持 render/ 层零业务依赖。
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
_DIFF_NAMES = ("BASIC", "ADVANCED", "EXPERT", "MASTER", "Re:MASTER")
_RANK_BAR_COLORS = {
    "SSS+": "#ff5ca8",
    "SSS": "#f59e0b",
    "SS+": "#fbbf24",
    "SS": "#eab308",
    "S+": "#22c55e",
    "S": "#10b981",
    "AAA": "#38bdf8",
    "AA": "#60a5fa",
    "A": "#818cf8",
    "≤BBB": "#94a3b8",
}
_FC_BAR_COLORS = {
    "FC": "#22c55e",
    "FC+": "#10b981",
    "AP": "#f97316",
    "AP+": "#ef4444",
}
_INK = "#172e58"
_MUTED = "#556a8f"


@dataclass(slots=True)
class GinfoCardData:
    song_id: str
    title: str
    artist: str
    chart_type: str
    diff_index: int
    level_label: str
    ds: float
    fit_diff: float | None = None
    jp_ds: float | None = None
    charter: str = ""
    play_count: int = 0
    avg_ach: float = 0.0
    avg_dx: float = 0.0
    std_dev: float = 0.0
    rank_dist: list[tuple[str, float]] = field(default_factory=list)
    fc_dist: list[tuple[str, float]] = field(default_factory=list)


def _pill(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    bg: str,
    fg: str,
    *,
    num: bool = False,
    size: int = 18,
    px: int = 14,
    h: int = 34,
) -> int:
    font = get_num_font(size) if num else get_font(size)
    tw = int(draw.textlength(text, font=font))
    w = max(56, tw + px * 2)
    draw.rounded_rectangle((x, y, x + w, y + h), h // 2, fill=bg)
    draw.text((x + w // 2, y + h // 2), text, fill=fg, font=font, anchor="mm")
    return x + w + 10


def _rank_key(label: str) -> str:
    return label.lower().replace("+", "p")


def render_ginfo_card(data: GinfoCardData, cover: Image.Image | None = None) -> Image.Image:
    """渲染 2027 CiRCLE 风格全服统计高清卡片。"""
    w = 1120
    pad = 28
    hero_h = 228
    kpi_h = 104
    rank_rows = data.rank_dist or []
    chart_h = max(320, 74 + max(len(rank_rows), 5) * 40 + 24)
    footer_h = 44
    h = pad + hero_h + 18 + kpi_h + 18 + chart_h + 14 + footer_h + pad

    raw_bg = load_game_sprite(_ASSETS_DIR, "mai/bg_circle.jpg") or load_game_sprite(_ASSETS_DIR, "mai/bg_prism.jpg")
    canvas = build_layered_background(
        w,
        h,
        raw_bg=raw_bg,
        raw_banner=None,
        fallback_stops=[(255, 214, 240), (222, 240, 255)],
        veil_rgba=(255, 248, 255, 118),
    )

    idx = max(0, min(data.diff_index, 4))
    diff_fg, diff_tint = _DIFF_COLORS[idx]
    diff_name = _DIFF_NAMES[idx]

    # 1. Hero panel
    draw_frosted_panel(canvas, (pad, pad, w - pad, pad + hero_h), radius=24, fill=(255, 255, 255, 232))
    d = ImageDraw.Draw(canvas)

    # Cover
    cx, cy, csz = pad + 24, pad + 24, 180
    d.rounded_rectangle((cx - 4, cy - 4, cx + csz + 4, cy + csz + 4), 20, fill=diff_fg)
    if cover is None:
        cover = Image.new("RGB", (csz, csz), _INK)
        ImageDraw.Draw(cover).text((csz // 2, csz // 2), str(data.song_id), "white", get_num_font(28), anchor="mm")
    canvas.alpha_composite(round_clip(cover, (csz, csz), 16), (cx, cy))
    stype = "dx" if str(data.chart_type).upper() == "DX" else "std"
    type_sp = load_game_sprite(_ASSETS_DIR, f"mai/type/{stype}.png")
    if type_sp is not None:
        place_sprite(canvas, type_sp, cx + 6, cy + 6, 70, 28)

    # Logo top-right
    logo = load_game_sprite(_ASSETS_DIR, "mai/logo_2027.png")
    if logo is not None:
        place_sprite(canvas, logo, w - pad - 156, pad + 18, 134, 62)

    tx = cx + csz + 26
    max_tw = w - pad - tx - 165
    d.text((tx, pad + 26), "GLOBAL STATS · 全服统计", fill=_MUTED, font=get_font(16), anchor="lt")
    title = truncate_text(d, data.title, get_font(34), max_tw)
    d.text((tx, pad + 54), title, fill=_INK, font=get_font(34), anchor="lt")

    meta_line = f"{data.artist or '-'}" + (f"  ·  谱师: {data.charter}" if data.charter else "")
    d.text((tx, pad + 102), truncate_text(d, meta_line, get_font(18), max_tw + 140), fill=_MUTED, font=get_font(18), anchor="lt")

    # Pills row 1: diff + level + ID
    px = tx
    py = pad + 136
    px = _pill(d, px, py, f"{diff_name} {data.level_label}", diff_fg, "white", num=True, size=17)
    px = _pill(d, px, py, f"ID {data.song_id}", "#e6eefb", _INK, num=True, size=17)
    px = _pill(d, px, py, f"定数 {data.ds:.1f}", "#e6eefb", _INK, size=17)
    if data.fit_diff is not None and data.fit_diff > 0:
        fdelta = data.fit_diff - data.ds
        fbg = "#ffe4e8" if fdelta >= 0.15 else "#dff3ff" if fdelta <= -0.15 else "#edf2fc"
        ffg = "#c82848" if fdelta >= 0.15 else "#0e6bb8" if fdelta <= -0.15 else _INK
        px = _pill(d, px, py, f"拟合 {data.fit_diff:.2f} ({fdelta:+.2f})", fbg, ffg, size=17)
    if data.jp_ds is not None and data.jp_ds > 0:
        jdelta = data.jp_ds - data.ds
        if abs(jdelta) >= 0.05:
            jbg = "#ffe4e8" if jdelta > 0 else "#dff3ff"
            jfg = "#c82848" if jdelta > 0 else "#0e6bb8"
            arrow = "↑" if jdelta > 0 else "↓"
            _pill(d, px, py, f"JP {data.jp_ds:.1f} {jdelta:+.1f}{arrow}", jbg, jfg, size=17)
        else:
            _pill(d, px, py, f"JP {data.jp_ds:.1f}", "#edf2fc", _MUTED, size=17)

    # Subtitle note
    d.text((tx, pad + 186), "数据来源：水鱼 Diving-Fish 全服样本统计", fill=_MUTED, font=get_font(15), anchor="lt")

    # 2. KPI Strip (4 metric cards)
    ky = pad + hero_h + 18
    gap = 16
    card_w = (w - pad * 2 - gap * 3) // 4
    kpis = [
        ("样本游玩数", f"{data.play_count:,}" if data.play_count else "N/A", "#2563eb"),
        ("平均达成率", f"{data.avg_ach:.2f}%" if data.avg_ach else "N/A", "#059669"),
        ("平均 DX 分", f"{data.avg_dx:.1f}" if data.avg_dx else "N/A", "#9333ea"),
        ("达成率标准差", f"{data.std_dev:.2f}" if data.std_dev else "N/A", "#ea580c"),
    ]
    for i, (label, val, accent) in enumerate(kpis):
        x0 = pad + i * (card_w + gap)
        draw_frosted_panel(canvas, (x0, ky, x0 + card_w, ky + kpi_h), radius=18, fill=(255, 255, 255, 232))
        d = ImageDraw.Draw(canvas)
        d.rounded_rectangle((x0 + 16, ky + 18, x0 + 22, ky + kpi_h - 18), 3, fill=accent)
        d.text((x0 + 36, ky + 22), label, fill=_MUTED, font=get_font(16), anchor="lt")
        d.text((x0 + 36, ky + 50), val, fill=_INK, font=get_num_font(30), anchor="lt")

    # 3. Bottom distribution panels
    by = ky + kpi_h + 18
    left_w = 690
    right_x = pad + left_w + 18
    right_w = w - pad - right_x

    # Left panel: Rank Distribution bars
    draw_frosted_panel(canvas, (pad, by, pad + left_w, by + chart_h), radius=22, fill=(255, 255, 255, 234))
    d = ImageDraw.Draw(canvas)
    d.text((pad + 24, by + 22), "评级分布", fill=_INK, font=get_font(22), anchor="lt")

    max_pct = max((pct for _, pct in rank_rows), default=1.0) or 1.0
    if rank_rows:
        bar_x0 = pad + 112
        bar_max_w = left_w - 220
        for r_i, (r_label, pct) in enumerate(rank_rows):
            ry = by + 68 + r_i * 40
            # Official rank sprite for standard ranks
            rk = _rank_key(r_label)
            sp = load_game_sprite(_ASSETS_DIR, f"mai/rank/{rk}.png") if r_label != "≤BBB" else None
            if sp is not None:
                place_sprite(canvas, sp, pad + 22, ry + 1, 74, 30)
            else:
                d.text((pad + 59, ry + 16), r_label, fill=_INK, font=get_font(16), anchor="mm")
            d = ImageDraw.Draw(canvas)
            d.rounded_rectangle((bar_x0, ry + 6, bar_x0 + bar_max_w, ry + 26), 10, fill="#eaf0f9")
            fill_w = max(8, int(bar_max_w * min(pct / max_pct, 1.0))) if pct > 0 else 0
            if fill_w > 0:
                color = _RANK_BAR_COLORS.get(r_label, "#6366f1")
                d.rounded_rectangle((bar_x0, ry + 6, bar_x0 + fill_w, ry + 26), 10, fill=color)
            d.text((bar_x0 + bar_max_w + 14, ry + 16), f"{pct:5.2f}%", fill=_INK, font=get_num_font(17), anchor="lm")
    else:
        d.text((pad + left_w // 2, by + chart_h // 2), "暂无评级分布数据", fill=_MUTED, font=get_font(20), anchor="mm")

    # Right panel: FC/AP breakdown + cumulative highlights
    draw_frosted_panel(canvas, (right_x, by, right_x + right_w, by + chart_h), radius=22, fill=(255, 255, 255, 234))
    d = ImageDraw.Draw(canvas)
    d.text((right_x + 24, by + 22), "状态达成占比（互斥）", fill=_INK, font=get_font(22), anchor="lt")

    fc_rows = data.fc_dist or []
    icon_map = {"FC": "fc", "FC+": "fcp", "AP": "ap", "AP+": "app"}
    if fc_rows:
        f_bar_x0 = right_x + 84
        f_bar_w = right_w - 184
        fc_scale = max(max((fp for _, fp in fc_rows), default=1.0), 25.0)
        for f_i, (flabel, fpct) in enumerate(fc_rows):
            fy = by + 72 + f_i * 54
            sp = load_game_sprite(_ASSETS_DIR, f"mai/icon/{icon_map.get(flabel, 'fc')}.png")
            if sp is not None:
                place_sprite(canvas, sp, right_x + 22, fy, 46, 40)
            else:
                d.text((right_x + 45, fy + 20), flabel, fill=_INK, font=get_num_font(16), anchor="mm")
            d = ImageDraw.Draw(canvas)
            d.text((f_bar_x0, fy + 2), flabel, fill=_MUTED, font=get_num_font(14), anchor="lt")
            d.rounded_rectangle((f_bar_x0, fy + 21, f_bar_x0 + f_bar_w, fy + 37), 8, fill="#eaf0f9")
            fw = max(8, int(f_bar_w * min(fpct / fc_scale, 1.0))) if fpct > 0 else 0
            if fw > 0:
                d.rounded_rectangle((f_bar_x0, fy + 21, f_bar_x0 + fw, fy + 37), 8, fill=_FC_BAR_COLORS.get(flabel, "#22c55e"))
            d.text((f_bar_x0 + f_bar_w + 10, fy + 29), f"{fpct:5.2f}%", fill=_INK, font=get_num_font(16), anchor="lm")
    else:
        d.text((right_x + right_w // 2, by + 140), "暂无 FC/AP 分布数据", fill=_MUTED, font=get_font(17), anchor="mm")

    # Summary 2x2 grid at bottom of right panel: cumulative SSS+ / SSS / FC / AP rates
    rank_lookup = dict(rank_rows)
    sssp_pct = rank_lookup.get("SSS+", 0.0)
    sss_cum = sssp_pct + rank_lookup.get("SSS", 0.0)
    fc_lookup = dict(fc_rows)
    fc_cum = sum(fc_lookup.values())
    ap_cum = fc_lookup.get("AP", 0.0) + fc_lookup.get("AP+", 0.0)
    sbox_y = by + chart_h - 166
    cell_gap = 12
    cell_w = (right_w - 40 - cell_gap) // 2
    cell_h = 68
    summary_items = [
        ("鸟加率 SSS+", f"{sssp_pct:.2f}%", "#ff5ca8"),
        ("鸟率 ≥SSS", f"{sss_cum:.2f}%", "#f59e0b"),
        ("全连率 ≥FC", f"{fc_cum:.2f}%", "#10b981"),
        ("收歌率 ≥AP", f"{ap_cum:.2f}%", "#f97316"),
    ]
    for si, (slabel, sval, saccent) in enumerate(summary_items):
        col, row = si % 2, si // 2
        sx = right_x + 20 + col * (cell_w + cell_gap)
        sy = sbox_y + row * (cell_h + cell_gap)
        d.rounded_rectangle((sx, sy, sx + cell_w, sy + cell_h), 14, fill=diff_tint)
        d.rounded_rectangle((sx + 10, sy + 14, sx + 15, sy + cell_h - 14), 3, fill=saccent)
        d.text((sx + 24, sy + 14), slabel, fill=_MUTED, font=get_font(14), anchor="lt")
        d.text((sx + 24, sy + 36), sval, fill=_INK, font=get_num_font(22), anchor="lt")

    # Footer
    fy_bar = by + chart_h + 14
    draw_frosted_panel(canvas, (pad, fy_bar, w - pad, fy_bar + footer_h), radius=14, fill=(255, 255, 255, 224))
    d = ImageDraw.Draw(canvas)
    d.text((pad + 22, fy_bar + footer_h // 2), f"maimai DX 2027 · ginfo · {diff_name} {data.level_label}", fill=_MUTED, font=get_font(15), anchor="lm")
    d.text((w - pad - 22, fy_bar + footer_h // 2), "发送「定数历史 <歌名>」查看历代定数变化", fill=_MUTED, font=get_font(15), anchor="rm")

    return canvas.convert("RGB")
