"""双游戏 PK 海报。命令层以 CompareCardData(**asdict(result)) 传入展示快照。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypedDict

from PIL import Image, ImageDraw

from .canvas import (
    ASSETS_DIR, build_layered_background, draw_frosted_panel, place_sprite, round_clip, truncate_text,
)
from .font import get_font, get_num_font
from .sprites import load_game_sprite

_ASSETS_DIR = ASSETS_DIR
clear_cache = load_game_sprite.cache_clear


class _Chart(TypedDict):
    music_id: int
    title: str
    level_index: int
    level_label: str
    chart_type: str
    ds: float | None
    left_score: int | float
    right_score: int | float
    delta: int | float
    left_lamp: str
    right_lamp: str


class _Level(TypedDict):
    level: str
    common_count: int
    left_wins: int
    draws: int
    right_wins: int
    mean_delta: float


@dataclass(slots=True)
class CompareCardData:
    """字段与 asdict 生成的原生标量、元组、字典匹配，无业务对象依赖。"""

    game: str = "maimai"
    left_name: str = ""
    right_name: str = ""
    left_rating: float = 0.0
    right_rating: float = 0.0
    rating_delta: float = 0.0
    left_played: int = 0
    right_played: int = 0
    common_count: int = 0
    left_wins: int = 0
    draws: int = 0
    right_wins: int = 0
    win_rate: float = 0.0
    mean_delta: float = 0.0
    level_duels: tuple[_Level, ...] = ()
    biggest_wins: tuple[_Chart, ...] = ()
    biggest_losses: tuple[_Chart, ...] = ()


def render_compare_card(data: CompareCardData, left_avatar: Image.Image | None = None,
                        right_avatar: Image.Image | None = None) -> Image.Image:
    """渲染高清 RGB 海报。数字和图像均不写回调用方。"""
    if data.game not in ("maimai", "chunithm"):
        raise ValueError("game 必须是 maimai 或 chunithm")
    dark = data.game == "chunithm"
    prefix = "chu" if dark else "mai"
    wins, losses = data.biggest_wins[:5], data.biggest_losses[:5]
    w, list_y = 1280, 698
    rows = max(1, len(wins), len(losses))
    bottom = list_y + 94 + rows * 96
    h = bottom + 53
    canvas = build_layered_background(w, h,
        raw_bg=load_game_sprite(_ASSETS_DIR, f"{prefix}/" + ("bg_xversex_new.jpg" if dark else "bg_circle.jpg")),
        raw_banner=None, fallback_stops=((20, 27, 66), (35, 64, 98)) if dark else ((255, 215, 237), (194, 237, 255)),
        veil_rgba=(13, 20, 52, 130) if dark else (249, 248, 255, 115))
    d = ImageDraw.Draw(canvas)
    ink, muted, track = ("#f4f8ff", "#b6c8e5", "#354969") if dark else ("#152e4e", "#4e657d", "#dce5ef")
    left, right = ("#54dfbf", "#ff96b0") if dark else ("#09765d", "#ad3256")
    left_bg, right_bg = ("#244c50", "#572f47") if dark else ("#daf6eb", "#ffe5ed")
    neutral = "#96a5bc"
    fill = (18, 30, 62, 239) if dark else (255, 255, 255, 236)
    edge = (112, 161, 211, 170) if dark else (255, 255, 255, 249)

    def panel(box):
        draw_frosted_panel(canvas, box, radius=23, fill=fill, outline=edge)

    def text(x, y, value, size, color=ink, *, width=None, anchor="lm", numeric=False, bold=False):
        line = " ".join(str(value)[:512].split())
        font = get_num_font(size) if numeric and line.isascii() else get_font(size, bold)
        if width is not None:
            line = truncate_text(d, line, font, width)
        d.text((x, y), line, fill=color, font=font, anchor=anchor)

    def pill(x, y, width, label, bg, fg, size=16):
        d.rounded_rectangle((x, y - 16, x + width, y + 16), radius=15, fill=bg)
        text(x + width / 2, y, label, size, fg, anchor="mm", width=width - 14, bold=True)

    def diff(value, *, average=False):
        if dark:
            return f"{value:+,.1f}" if average else f"{value:+,.0f}"
        return f"{value:+.4f}"

    def score(value):
        return f"{value:,.0f}" if dark else f"{value:.4f}%"

    panel((24, 22, 1256, 278))
    # 左右两侧色带延续到总比分、分级胜率和曲目榜。
    d.polygon([(26, 45), (516, 45), (463, 182), (26, 182)], fill=left_bg)
    d.polygon([(1254, 45), (764, 45), (817, 182), (1254, 182)], fill=right_bg)
    for x, color, step in ((516, left, -53), (764, right, 53)):
        d.line((x, 45, x+step, 182), fill=color, width=6)
    for a, name, rating, played, x, side, side_color, bg in (
        (left_avatar, data.left_name, data.left_rating, data.left_played, 52, "LEFT", left, left_bg),
        (right_avatar, data.right_name, data.right_rating, data.right_played, 1118, "RIGHT", right, right_bg),
    ):
        is_left = side == "LEFT"
        d.rounded_rectangle((x, 55, x + 110, 165), radius=25, fill=bg, outline=side_color, width=2)
        if a is not None:
            canvas.alpha_composite(round_clip(a, (102, 102), 21), (x + 4, 59))
        else:
            text(x + 55, 110, (name.strip() or side)[:1], 42, side_color, anchor="mm", bold=True)
        tx, anchor = (186, "lm") if is_left else (1094, "rm")
        text(tx, 64, f"{side}   /   PLAYER", 15, side_color, anchor=anchor, numeric=True)
        text(tx, 99, name or ("左方玩家" if is_left else "右方玩家"), 32,
             anchor=anchor, width=286, bold=True)
        rating_text = f"{rating:.2f}" if dark else f"{rating:g}"
        text(tx, 138, f"Rating {rating_text}", 24, side_color, anchor=anchor, width=275, numeric=True)
        text(tx, 166, f"已玩 {played:,} 谱", 16, ink, anchor=anchor, width=322)
    logo = load_game_sprite(_ASSETS_DIR, f"{prefix}/logo_2027.png")
    if logo is not None:
        place_sprite(canvas, logo, 542, 26, 196, 76)
    else:
        text(640, 50, "X-VERSE-X" if dark else "CiRCLE", 19, muted, anchor="mm", numeric=True)
    text(640, 119, "VS", 31, anchor="mm", numeric=True)
    rating_delta = f"{data.rating_delta:+.2f}" if dark else f"{data.rating_delta:+g}"
    pill(545, 160, 190, f"Rating 差 {rating_delta}", track, ink)
    text(52, 211, f"左胜  {data.left_wins:,}", 28, left, bold=True)
    text(640, 211, f"共同 {data.common_count:,} 谱    ·    平局 {data.draws:,}", 20, muted, anchor="mm")
    text(1228, 211, f"{data.right_wins:,}  右胜", 28, right, bold=True, anchor="rm")
    width = 1176
    d.rounded_rectangle((52, 240, 1228, 253), 6, fill=track)
    if data.common_count:
        done = 0
        for count, col in ((data.left_wins, left), (data.draws, neutral), (data.right_wins, right)):
            x0 = 52 + round(width * done / data.common_count)
            done += count
            x1 = 52 + round(width * done / data.common_count)
            if x1 > x0:
                d.rectangle((x0, 240, x1 - 1, 253), fill=col)

    panel((24, 296, 1256, 682))
    text(52, 327, "01   /   LEVEL HEAD-TO-HEAD", 15, left, numeric=True)
    text(52, 364, "各等级交锋", 29, bold=True)
    text(1228, 363, "平均差 = 左方 − 右方" + ("（分）" if dark else "（百分点）"), 17, muted, anchor="rm")
    d.rounded_rectangle((42, 390, 1238, 429), 12, fill=track)
    for x, label in ((53, "等级"), (164, "共同谱"), (321, "左胜"), (640, "胜负分布"),
                     (958, "右胜"), (1061, "平局"), (1190, "平均差")):
        text(x, 410, label, 17, ink, anchor="lm" if x==53 else "mm")
    levels = {r["level"]: r for r in data.level_duels}
    for i, lv in enumerate(("12", "12+", "13", "13+", "14", "14+", "15")):
        y = 447 + i * 35
        r = levels.get(lv)
        n, lw, rw, ties = ((r["common_count"], r["left_wins"], r["right_wins"], r["draws"])
                           if r else (0, 0, 0, 0))
        text(52, y, lv, 21, numeric=True)
        for x, v, col in ((164, n, ink), (321, lw, left), (958, rw, right), (1061, ties, muted)):
            text(x, y, str(v) if n else "-", 17, col, numeric=True, anchor="mm")
        d.rounded_rectangle((366, y-6, 914, y+6), 4, fill=track)
        if n:
            for span, direction, col in ((lw, -1, left), (rw, 1, right)):
                if span:
                    end = 640 + direction * max(1, round(274 * span / n))
                    d.rounded_rectangle((min(end,640), y-6, max(end,640), y+6), 4, fill=col)
        d.line((640, y-7, 640, y+7), fill=muted)
        text(1228, y, diff(r["mean_delta"], average=True) if n else "-", 17, anchor="rm", numeric=True)

    diff_colors = ("#197a57", "#956400", "#ac3552", "#7341a9", "#414c70" if dark else "#94498c")
    for x, rows_data, kicker, heading, color, tint in (
        (24, wins, "02   /   BIGGEST WINS", "最大优势曲", left, left_bg),
        (648, losses, "03   /   REVENGE LIST", "复仇名单", right, right_bg),
    ):
        panel((x, list_y, x + 608, bottom))
        d.rounded_rectangle((x+22, list_y+20, x+29, list_y+73), 3, fill=color)
        text(x+43, list_y+28, kicker, 15, color, numeric=True)
        text(x+43, list_y+64, heading, 28, bold=True)
        if not rows_data:
            message = "暂无共同谱面" if not data.common_count else "此榜暂无曲目"
            text(x+304, list_y+128, message, 21, muted, anchor="mm")
        for i, row in enumerate(rows_data):
            y = list_y + 96 + i*96
            d.line((x+24, y-8, x+582, y-8), fill=track)
            text(x+26, y+17, f"{i+1:02}", 17, color, numeric=True)
            text(x+67, y+17, row["title"], 23, width=505, bold=True)
            idx = row["level_index"]
            meta = " ".join(filter(None, (row["chart_type"], row["level_label"],
                        f'{row["ds"]:.1f}' if row["ds"] is not None else "")))
            pill(x+26, y+58, 149, meta, diff_colors[idx] if 0 <= idx < 5 else neutral, "white", 14)
            scores = f'{score(row["left_score"])} : {score(row["right_score"])}'
            text(x+187, y+58, scores, 17, width=268, numeric=True)
            pill(x+464, y+58, 119, diff(row["delta"]), tint, color, size=17)
    text(32, h-23, "X-VERSE-X   /   CHUNITHM" if dark else "CiRCLE   /   maimai DX", 15, bold=True)
    text(1248, h-23, "共同谱面对决   /   PLAYER DUEL", 15, anchor="rm", bold=True)
    return canvas.convert("RGB")
