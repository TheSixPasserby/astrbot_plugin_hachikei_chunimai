"""Best 分池诊断双主题卡。适配：BestAnalysisCardData(**asdict(result))。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypedDict

from PIL import Image, ImageDraw

from .canvas import ASSETS_DIR, build_layered_background, draw_frosted_panel, draw_player_banner, truncate_text
from .font import get_font, get_num_font
from .sprites import load_game_sprite

_ASSETS_DIR = ASSETS_DIR
clear_cache = load_game_sprite.cache_clear


class PoolCardMetrics(TypedDict):
    name: str
    count: int
    total_rating: float
    mean_rating: float
    min_rating: float
    max_rating: float
    spread: float
    mean_ds: float
    mean_fit_ds: float | None
    sss_plus_count: int
    ap_count: int


class ChartCardRow(TypedDict):
    pool: str
    music_id: int
    title: str
    level_index: int
    level_label: str
    chart_type: str
    ds: float
    fit_diff: float | None
    fit_delta: float
    score: float | int | None
    rating: float


@dataclass(slots=True)
class BestAnalysisCardData:
    game: str = "maimai"
    mode: str = "b50"
    player_name: str = ""
    total_rating: float = 0.
    pools: tuple[PoolCardMetrics, ...] = ()
    diff_distribution: dict[str, int] = field(default_factory=dict)
    mean_fit_delta: float | None = None
    easiest_boosters: tuple[ChartCardRow, ...] = ()
    hardest_flexes: tuple[ChartCardRow, ...] = ()
    drop_candidates: tuple[ChartCardRow, ...] = ()
    tags: tuple[str, ...] = ()
    summary_comment: str = ""


def render_best_analysis_card(data: BestAnalysisCardData, avatar: Image.Image | None = None) -> Image.Image:
    """渲染 1280px 双主题诊断图，不修改数据或头像。"""
    if data.game not in ("maimai", "chunithm"):
        raise ValueError("game 必须是 maimai 或 chunithm")
    dark = data.game == "chunithm"
    width, height = 1280, 1040
    canvas = build_layered_background(
        width, height,
        raw_bg=load_game_sprite(_ASSETS_DIR, "chu/bg_xversex_new.jpg" if dark else "mai/bg_circle.jpg"),
        raw_banner=None,
        fallback_stops=[(26, 22, 61), (20, 62, 89)] if dark else [(255, 218, 239), (205, 239, 255)],
        veil_rgba=(12, 16, 42, 112) if dark else (249, 245, 255, 104),
    )
    d = ImageDraw.Draw(canvas)
    ink, muted = ("#f3f8ff", "#bbcae4") if dark else ("#1c3050", "#526681")
    track, accent = ("#33415f", "#74e6df") if dark else ("#e9eff8", "#0a7481")
    accents = ("#f5a6d4", "#74e6df", "#a7bfff") if dark else ("#a93d79", "#097c73", "#416bbc")
    diff_colors = {
        "BASIC": "#299b6e", "ADVANCED": "#efab37", "EXPERT": "#e35e78",
        "MASTER": "#9868dc", "RE:MASTER": "#cf72d4", "ULTIMA": "#eb7390",
    }
    fmt = ".2f" if dark else "g"

    def panel(box):
        draw_frosted_panel(canvas, box, radius=23,
                           fill=(24, 29, 59, 239) if dark else (255, 255, 255, 239),
                           outline=(138, 173, 225, 150) if dark else (255, 255, 255, 255))

    def draw_text(x, y, value, size=18, *, color=ink, num=False, anchor="lm", limit=None):
        font = get_num_font(size) if num else get_font(size, True)
        value = " ".join(str(value).splitlines())
        if limit is not None:
            value = truncate_text(d, value, font, limit)
        d.text((x, y), value, font=font, fill=color, anchor=anchor)

    mode = {"o30": "O30", "chub50": "B50 · B30 + N20", "b50": "B50 · B35 + B15"}
    draw_player_banner(canvas, _ASSETS_DIR, dark=dark, avatar=avatar, name=data.player_name,
                       rating=data.total_rating, title="分池诊断   /   BEST POOL ANALYSIS",
                       tags=data.tags[:4], caption=mode.get(data.mode, data.mode.upper()))

    panel((28, 228, 1252, 492))
    draw_text(55, 262, "分池表现", 25)
    paired_delta = "拟合差无数据" if data.mean_fit_delta is None else f"平均拟合差 {data.mean_fit_delta:+.2f}"
    draw_text(205, 262, data.summary_comment or "暂无诊断数据", 17, color=muted, limit=785)
    draw_text(1225, 262, paired_delta, 16, color=muted, anchor="rm")
    blocks = data.pools[:2]
    if not blocks:
        draw_text(640, 375, "暂无分池成绩", 22, color=muted, anchor="mm")
    for i, p in enumerate(blocks):
        bw = 568 if len(blocks) > 1 else 1168
        x = 55 + i * 607
        d.rounded_rectangle((x, 297, x + bw, 464), 16, fill=track)
        color = accents[2] if i else accent
        d.rounded_rectangle((x + 15, 307, x + 108, 340), 10, fill=color)
        draw_text(x + 62, 323, p["name"], 20, num=True, color="#152040" if dark else "white", anchor="mm")
        draw_text(x + bw - 16, 322, f"{p['count']} 谱", 18, anchor="rm")
        count = p["count"]
        metrics = (
            ("最低", f"{p['min_rating']:{fmt}}"), ("均值", f"{p['mean_rating']:.2f}"),
            ("最高", f"{p['max_rating']:{fmt}}"), ("分差", f"{p['spread']:{fmt}}"),
        )
        for k, (name, value) in enumerate(metrics):
            tx = x + 19 + k * (bw - 28) / 4
            draw_text(tx, 359, name, 16, color=muted)
            draw_text(tx, 389, value if count else "-", 27, num=True, color=color if k == 0 else ink)
        fit = "-" if p["mean_fit_ds"] is None else f"{p['mean_fit_ds']:.2f}"
        ds = f"{p['mean_ds']:.2f}" if p["mean_ds"] > 0 else "-"
        draw_text(x + 18, 435,
                  f"定数 {ds} · 拟合 {fit} · SSS+ {p['sss_plus_count']} · {'AJ' if dark else 'AP'} {p['ap_count']}",
                  17, limit=bw - 34)

    panel((28, 509, 1252, 608))
    draw_text(55, 555, "难度分布", 23)
    entries = [(label, count) for label, count in data.diff_distribution.items() if count > 0][:5]
    if not entries:
        draw_text(260, 555, "暂无入池难度数据", 17, color=muted)
    else:
        total = sum(count for _, count in entries)
        width_per = 956 / len(entries)
        for i, (label, count) in enumerate(entries):
            x = 261 + i * width_per
            bar_w = int(width_per) - 16
            short = {"ADVANCED": "ADV", "RE:MASTER": "Re:MAS"}.get(label.upper(), label) if len(entries) == 5 else label
            draw_text(x, 543, short, 16, limit=bar_w - 85)
            draw_text(x + bar_w, 543, f"{count} · {count/total:.0%}", 16, anchor="rm", color=muted)
            d.rounded_rectangle((x, 566, x + bar_w, 579), 6, fill=track)
            seg = max(1, round(bar_w * count / total))
            d.rounded_rectangle((x, 566, x + seg, 579), min(6, seg // 2),
                                fill=diff_colors.get(label.upper(), accent))

    lists = (
        ("高难主力" if dark and data.mean_fit_delta is None else "偏难代表",
         "按定数降序" if dark and data.mean_fit_delta is None else "定数低于拟合",
         data.hardest_flexes, accents[0]),
        ("偏水谱面", "定数高于拟合", data.easiest_boosters, accents[1]),
        ("替换候选", "按当前 Rating 从低到高", data.drop_candidates, accents[2]),
    )
    # 无拟合数据时让可用榜单占满整行，避免同一个缺失提示占去两栏。
    lists = [group for group in lists if group[2]] or [lists[-1]]
    col_w = (1224 - 18 * (len(lists) - 1)) // len(lists)
    for i, (title, hint, items, emphasis) in enumerate(lists):
        x = 28 + i * (col_w + 18)
        panel((x, 625, x + col_w, 989))
        d.rounded_rectangle((x + 19, 642, x + 25, 693), 3, fill=emphasis)
        draw_text(x + 39, 655, title, 23, color=emphasis)
        draw_text(x + 39, 683, hint, 15, color=muted)
        if len(lists) == 1 and items:
            for tx, label in ((605, "分池"), (804, "难度 / 定数"), (1050, "分数" if dark else "达成率"), (1216, "Rating")):
                draw_text(tx, 672, label, 17, color=muted, anchor="rm")
        if not items:
            message = "暂无符合条件的谱面"
            draw_text(x + col_w // 2, 808, message, 19, color=muted, anchor="mm")
        for j, c in enumerate(items[:5]):
            y = 714 + j * 52
            d.line((x + 18, y - 5, x + col_w - 20, y - 5), fill=track)
            ds = f"{c['ds']:.1f}" if c["ds"] > 0 else "-"
            if len(lists) == 1:
                cy = y + 19
                score = c["score"]
                result = "-" if score is None else f"{score:,.0f}" if dark else f"{score:.4f}%"
                draw_text(50, cy, f"{j + 1:02d}", 18, num=True, color=emphasis)
                draw_text(99, cy, c["title"] or str(c["music_id"]), 21, limit=420)
                draw_text(605, cy, c["pool"], 18, anchor="rm", color=emphasis)
                draw_text(804, cy, f"{c['level_label']} {ds}", 18, anchor="rm", limit=182)
                draw_text(1050, cy, result, 20, anchor="rm", num=True)
                draw_text(1216, cy, f"{c['rating']:{fmt}}", 23, anchor="rm", num=True, color=emphasis)
                continue
            draw_text(x + 19, y + 9, f"{j + 1:02d}", 14, color=emphasis, num=True)
            draw_text(x + 52, y + 8, c["title"] or str(c["music_id"]), 19, limit=col_w - 150)
            draw_text(x + col_w - 20, y + 9, f"{c['rating']:{fmt}}", 18, num=True, anchor="rm", limit=76)
            fit = f" · 拟合差 {c['fit_delta']:+.2f}" if c["fit_diff"] is not None and c["ds"] > 0 else ""
            draw_text(x + 52, y + 31, f"{c['pool']} · {c['level_label']} {ds}{fit}", 14, color=muted, limit=col_w - 72)
    draw_text(33, 1015, "X-VERSE-X   /   CHUNITHM" if dark else "CiRCLE   /   maimai DX", 16)
    draw_text(1248, 1015, "仅分析已入池成绩 · 不预测换谱收益", 16, anchor="rm")
    return canvas.convert("RGB")
