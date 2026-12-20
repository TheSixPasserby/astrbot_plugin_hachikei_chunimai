"""2027 双主题玩家画像。适配示例：ProfileCardData(**asdict(summary))。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypedDict

from PIL import Image, ImageDraw

from .canvas import ASSETS_DIR, build_layered_background, draw_frosted_panel, place_sprite, round_clip, truncate_text
from .font import get_font, get_num_font
from .sprites import load_game_sprite

_ASSETS_DIR = ASSETS_DIR
clear_cache = load_game_sprite.cache_clear


class ProfileLevel(TypedDict):
    level: str
    played: int
    mean_score: float | None
    sss: int
    sss_plus: int
    fc: int
    perfect: int


class ProfileGenre(TypedDict):
    genre: str
    played: int
    mean_rating: float
    sss_plus_rate: float


@dataclass(slots=True)
class ProfileCardData:
    """纯展示数据；levels、genres 是原生标量字典，比例取 0～1。"""

    game: str = "maimai"
    player_name: str = ""
    rating: float = 0.0
    played_count: int = 0
    levels: tuple[ProfileLevel, ...] = ()
    genres: tuple[ProfileGenre, ...] = ()
    dx_stars: dict[int, int] = field(default_factory=dict)
    combo_counts: dict[str, int] = field(default_factory=dict)
    sync_counts: dict[str, int] = field(default_factory=dict)
    rank_counts: dict[str, int] = field(default_factory=dict)
    tags: tuple[str, ...] = ()


def render_profile_card(data: ProfileCardData, avatar: Image.Image | None = None) -> Image.Image:
    """返回 RGB 高清卡片；输入图片和展示数据不被修改。"""
    if data.game not in ("maimai", "chunithm"):
        raise ValueError("game 必须是 maimai 或 chunithm")
    dark = data.game == "chunithm"
    prefix = "chu" if dark else "mai"
    w, h = 1280, 910
    canvas = build_layered_background(
        w, h, raw_bg=load_game_sprite(_ASSETS_DIR, "chu/bg_xversex_new.jpg" if dark else "mai/bg_circle.jpg"),
        raw_banner=None, fallback_stops=[(26, 26, 62), (27, 64, 94)] if dark else [(255, 218, 240), (207, 242, 255)],
        veil_rgba=(12, 16, 42, 125) if dark else (249, 245, 255, 105),
    )
    ink, muted = ("#f3f8ff", "#bbcae4") if dark else ("#1c3050", "#526681")
    accent, track = ("#74e6df", "#354260") if dark else ("#0a7481", "#e6eef5")
    colors = ("#6a9afa", "#ef78a7", "#27b8a1") if dark else ("#4678d5", "#d9508b", "#179580")
    panel_fill = (24, 29, 59, 239) if dark else (255, 255, 255, 239)
    panel_edge = (138, 173, 225, 150) if dark else (255, 255, 255, 255)
    d = ImageDraw.Draw(canvas)

    def panel(box):
        draw_frosted_panel(canvas, box, radius=23, fill=panel_fill, outline=panel_edge)

    def text(x, y, value, size=18, *, color=ink, bold=False, num=False, anchor="lm", width=None):
        font = get_num_font(size) if num else get_font(size, bold)
        line = " ".join(str(value).splitlines())
        if width is not None:
            line = truncate_text(d, line, font, width)
        d.text((x, y), line, fill=color, font=font, anchor=anchor)

    def heading(x, y, kicker, title):
        text(x, y, kicker, 14, color=accent, num=True)
        text(x, y + 35, title, 29, bold=True)

    def bar(x, y, width, ratio, color, height=7):
        d.rounded_rectangle((x, y, x + width, y + height), height // 2, fill=track)
        filled = round(width * max(0.0, min(1.0, ratio)))
        if filled:
            d.rounded_rectangle((x, y, x + filled, y + height), min(height, filled) // 2, fill=color)

    # Hero: identity and two independent KPIs. All flat fills below are opaque.
    panel((28, 24, 1252, 212))
    avatar_box = (52, 50, 186, 184)
    d.rounded_rectangle(avatar_box, 27, fill=track)
    if avatar is not None:
        canvas.alpha_composite(round_clip(avatar, (128, 128), 24), (55, 53))
    else:
        text(119, 117, (data.player_name.strip()[:1] or "♪"), 50, bold=True, color=accent, anchor="mm")
    text(214, 59, "PLAYER PROFILE   /   玩家画像", 16, color=accent, bold=True)
    text(212, 110, data.player_name or "玩家", 41, bold=True, width=470)
    x = 214
    for raw in data.tags[:4]:
        label = truncate_text(d, str(raw), get_font(17, True), 101)
        length = int(d.textlength(label, font=get_font(17, True))) + 22
        if x + length > 702:
            break
        d.rounded_rectangle((x, 151, x + length, 184), 15, fill=track)
        text(x + length / 2, 167, label, 17, bold=True, anchor="mm")
        x += length + 8
    d.line((720, 57, 720, 177), fill=track, width=2)
    text(746, 80, "RATING", 15, color=muted, num=True)
    text(744, 130, f"{data.rating:.2f}" if dark else f"{data.rating:g}", 42, num=True, width=178)
    text(934, 80, "已玩谱面", 16, color=muted)
    text(932, 130, f"{data.played_count:,}", 34, num=True, width=130)
    logo = load_game_sprite(_ASSETS_DIR, f"{prefix}/logo_2027.png")
    if logo is not None:
        place_sprite(canvas, logo, 1072, 68, 153, 80)
    else:
        text(1152, 112, "X-VERSE-X" if dark else "CiRCLE", 24, color=accent, anchor="mm", num=True)

    # Independent tracks are intentional: SSS+ is a subset of SSS, AP/AJ is a lamp.
    panel((28, 230, 732, 850))
    heading(56, 264, "01   /   LEVEL BREAKDOWN", "高难熟练度")
    columns = [(215, "≥SSS"), (359, "SSS+"), (503, "≥AJ" if dark else "≥AP")]
    text(56, 354, "等级 / 已玩", 16, color=muted)
    text(704, 354, "均分" if dark else "均达成率", 16, color=muted, anchor="rm")
    for cx, label in columns:
        text(cx, 354, label, 16, color=muted)
    rows = {r["level"]: r for r in data.levels}
    for i, lv in enumerate(("12", "12+", "13", "13+", "14", "14+", "15")):
        y = 400 + 59 * i
        r = rows.get(lv)
        count = r["played"] if r else 0
        mean = r["mean_score"] if r else None
        d.line((56, y - 24, 704, y - 24), fill=track, width=1)
        text(56, y + 2, lv, 25, bold=True, num=True)
        text(119, y + 2, f"{count} 谱", 15, color=muted, width=84)
        for j, (cx, _) in enumerate(columns):
            hit = (r["sss"], r["sss_plus"], r["perfect"])[j] if r else 0
            rate = hit / count if count else 0
            text(cx, y - 4, f"{rate:.0%}" if count else "-", 15, color=ink if count else muted, num=True)
            bar(cx, y + 12, 86, rate, colors[j])
        avg = "-" if mean is None else f"{mean:,.0f}" if dark else f"{mean:.2f}%"
        text(704, y + 2, avg, 17, num=True, anchor="rm")
    text(56, 813, "按已玩谱面统计 · 三列独立计数，不相加", 16, color=muted)

    panel((748, 230, 1252, 570))
    heading(776, 263, "02   /   GENRE INDEX", "擅长分类")
    text(1225, 299, "均 Rating  /  鸟加率", 16, color=muted, anchor="rm")
    genres = data.genres[:6]
    if not genres:
        text(1000, 423, "暂无分类数据", 22, color=muted, anchor="mm")
    scale = max((r["mean_rating"] for r in genres), default=0.) or 1.
    for i, row in enumerate(genres):
        y = 343 + i * 38
        text(778, y, f"{i+1:02}", 16, num=True, color=accent)
        text(818, y, row["genre"], 18, bold=True, width=235)
        bar(818, y + 13, 236, row["mean_rating"] / scale, colors[0], 4)
        text(1224, y, f"{row['mean_rating']:.2f}   /   {row['sss_plus_rate']:.0%}",
             16, num=True, anchor="rm")

    panel((748, 586, 1252, 850))
    heading(776, 617, "03   /   ACHIEVEMENTS", "达成徽章")
    if dark:
        groups = [("连击", ("AJC", "AJ", "FC"), data.combo_counts), ("评级", ("SSS+", "SSS", "SS+"), data.rank_counts)]
    else:
        groups = [("连击", ("AP+", "AP", "FC+", "FC"), data.combo_counts),
                  ("同步", ("FDX+", "FDX", "FS+", "FS"), data.sync_counts),
                  ("DX 星", tuple(range(6)), data.dx_stars)]
    for i, (label, keys, dist) in enumerate(groups):
        y = 701 + i * (65 if dark else 51)
        text(776, y, label, 17, color=muted, bold=True)
        cell_w = 383 / len(keys)
        for j, key in enumerate(keys):
            cx = 845 + (j + .5) * cell_w
            text(cx, y - 9, f"{key}★" if isinstance(key, int) else key, 15, color=muted, anchor="mm")
            text(cx, y + 13, str(dist.get(key, 0)), 20, num=True, anchor="mm")
    text(34, 878, "X-VERSE-X   /   CHUNITHM" if dark else "CiRCLE   /   maimai DX", 16, color=ink, bold=True)
    text(1248, 878, "个人最佳成绩统计 · 非游玩次数" if dark else "DX 星仅统计已知分数及满分的谱面",
         16, color=ink, anchor="rm")
    return canvas.convert("RGB")
