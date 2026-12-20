"""双游戏推分路线卡。调用方传入展示数据和已加载的曲绘，渲染层不计算推分方案。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from PIL import Image, ImageDraw

from .canvas import (
    ASSETS_DIR, build_layered_background, draw_frosted_panel, place_sprite,
    round_clip, truncate_text,
)
from .font import get_font, get_num_font
from .sprites import load_game_sprite

_ASSETS_DIR = ASSETS_DIR
clear_cache = load_game_sprite.cache_clear


@dataclass(slots=True)
class RatingPlanCardStep:
    step_no: int
    pool: str
    music_id: int
    title: str
    level_index: int
    level_label: str
    chart_type: str
    ds: float
    fit_diff: float | None
    current_score: int | float | None
    target_score: int | float
    target_grade: str
    net_gain: int | float
    rating_after: int | float


@dataclass(slots=True)
class RatingPlanCardData:
    game: str
    mode: str
    player_name: str
    current_rating: int | float
    target_rating: int | float
    final_rating: int | float
    reached: bool
    initial_floors: dict[str, int | float] = field(default_factory=dict)
    final_floors: dict[str, int | float] = field(default_factory=dict)
    steps: list[RatingPlanCardStep] = field(default_factory=list)


def _rating(value: int | float, chu: bool) -> str:
    if not chu:
        return f"{value:.0f}"
    # 均值的净增可能远小于 0.01；不要把有效的一步显示为 +0.00。
    whole, fraction = f"{value:.6f}".split(".")
    return whole + "." + fraction.rstrip("0").ljust(2, "0")


def _score(value: int | float | None, chu: bool) -> str:
    if value is None:
        return "未游玩"
    return f"{int(value):,}" if chu else f"{value:.4f}%"


def _single_line(value: str) -> str:
    # 长标题先设合理上限，避免把整段曲名直接交给字体引擎测量。
    return " ".join(value[:512].split())


def _text(draw, x, y, text, size, color, *, width=None, anchor="lm", num=False):
    text = _single_line(text)
    # 玩家名、ID 旁的标记、曲名和成绩文案都可能含 CJK；仅纯数字/英文用街机字体。
    ascii_label = all(ch.isascii() or ch in "→·" for ch in text)
    font = get_num_font(size) if num and ascii_label else get_font(size, bold=True)
    if width is not None:
        text = truncate_text(draw, text, font, width)
    draw.text((x, y), text, font=font, fill=color, anchor=anchor)


def _pill(draw, x, cy, text, bg, ink, *, limit=240, size=17):
    font = get_font(size, bold=True)
    text = truncate_text(draw, _single_line(text), font, limit - 26)
    w = round(draw.textlength(text, font=font)) + 26
    draw.rounded_rectangle((x, cy - 16, x + w, cy + 16), 16, fill=bg)
    draw.text((x + w / 2, cy), text, font=font, fill=ink, anchor="mm")
    return x + w + 9


def _difficulty(step: RatingPlanCardStep, chu: bool) -> tuple[str, str]:
    names = ("BASIC", "ADVANCED", "EXPERT", "MASTER", "ULTIMA" if chu else "Re:MASTER")
    colors = ("#087345", "#926305", "#b8304c", "#7740b4", "#373963" if chu else "#943a94")
    idx = step.level_index
    name = names[idx] if 0 <= idx < len(names) else "EX"
    text = step.level_label or name
    # 两种常见输入：谱面名（MASTER）或已知显示等级（14+）。
    if text[:1].isdigit():
        text = f"{name} {text}"
    elif text.casefold() == name.casefold() and step.ds > 0:
        # 与仓库的国服显示等级区间一致；上层若传入显示等级则以其为准。
        level = int(step.ds)
        suffix = "+" if step.ds >= level + (0.5 if chu else 0.6) else ""
        text = f"{text} {level}{suffix}"
    return text, colors[idx] if 0 <= idx < len(colors) else "#475569"


_WIDTH, _START, _PITCH, _LIMIT = 1120, 316, 158, 10
_Covers = Mapping[int, Image.Image] | Sequence[Image.Image | None]


def render_rating_plan_card(
    data: RatingPlanCardData, covers: _Covers | None = None,
) -> Image.Image:
    """生成不透明 RGBA 卡片。曲绘可按曲目 ID 映射，或按步骤顺序传入；不修改输入。"""
    chu = data.game.lower() in {"chunithm", "chu"}
    game_dir = "chu" if chu else "mai"
    mode = data.mode.upper() if chu else "B35+B15"
    rows = data.steps[:_LIMIT]
    h = _START + max(1, len(rows)) * _PITCH + 34
    canvas = build_layered_background(
        _WIDTH, h,
        raw_bg=load_game_sprite(_ASSETS_DIR, f"{game_dir}/" + ("bg_xversex_new.jpg" if chu else "bg_circle.jpg")),
        raw_banner=None,
        fallback_stops=((20, 35, 81), (66, 44, 114)) if chu else ((164, 231, 251), (254, 204, 227)),
        veil_rgba=(12, 17, 51, 125) if chu else (255, 247, 255, 110),
    )
    draw = ImageDraw.Draw(canvas)
    ink, muted = ("#f5f9ff", "#c1cee6") if chu else ("#1e3254", "#4f637f")
    accent, tint = ("#8af0ff", "#263f62") if chu else ("#155b8a", "#e1f1fb")
    line = "#475873" if chu else "#d9e4f0"
    panel = (18, 25, 58, 237) if chu else (255, 255, 255, 235)
    border = (111, 162, 218, 165) if chu else (255, 255, 255, 250)

    def frame(y1, y2, radius=22):
        draw_frosted_panel(canvas, (24, y1, _WIDTH - 24, y2), radius=radius, fill=panel, outline=border)

    # 总览：大数字保留独立列，标题、玩家名、状态及最终模拟值不会挤占分数。
    frame(24, 253, 26)
    _text(draw, 52, 61, "推分路线", 33, ink)
    _text(draw, 216, 61, data.player_name or "玩家", 25, muted, width=480)
    _pill(draw, 727, 61, mode, tint, accent)
    logo = load_game_sprite(_ASSETS_DIR, f"{game_dir}/logo_2027.png")
    if logo is not None:
        place_sprite(canvas, logo, 890, 36, 172, 54)
    else:
        _text(draw, 1064, 60, "X-VERSE-X" if chu else "CiRCLE", 20, accent, anchor="rm", num=True)

    for x, label, value in ((52, "当前 Rating", data.current_rating), (367, "目标 Rating", data.target_rating)):
        _text(draw, x, 114, label, 17, muted)
        value = _rating(value, chu)
        size = 45 if len(value) <= 6 else 34
        _text(draw, x, 154, value, size, ink, num=True, width=250)
    _text(draw, 315, 151, "→", 36, accent, anchor="mm")
    gap = max(0, data.target_rating - data.current_rating)
    _pill(draw, 625, 153, f"差值 {_rating(gap, chu)}", tint, accent, limit=177)

    already = data.current_rating >= data.target_rating
    status, badge = (
        ("已达标", "#13734e") if already else
        ("可达标", "#155fa6") if data.reached else
        ("当前步数上限", "#975318")
    )
    _pill(draw, 846, 117, status, badge, "white")
    _text(draw, 846, 165, "模拟后 " + _rating(data.final_rating, chu), 20, ink, width=220)

    draw.line((52, 192, 1064, 192), fill=line, width=1)
    _text(draw, 52, 219, "池地板", 18, muted)
    pools = ("B30", "N20") if chu and mode == "B50" else ("O30",) if chu else ("B35", "B15")
    for i, pool in enumerate(pools):
        before = _rating(data.initial_floors[pool], chu) if pool in data.initial_floors else "—"
        after = _rating(data.final_floors[pool], chu) if pool in data.final_floors else "—"
        _text(draw, 155 + 396 * i, 219, f"{pool}   {before} → {after}", 20, ink, width=375, num=True)

    _text(draw, 42, 286, "路线明细", 24, ink)
    _text(draw, 178, 286, "按模拟顺序", 17, muted)
    count = len(data.steps)
    caption = f"显示前 {_LIMIT} 步 / 共 {count} 步" if count > _LIMIT else f"共 {count} 步"
    _text(draw, 1076, 286, caption, 19, ink, anchor="rm")

    if not rows:
        frame(_START, _START + 142)
        _text(draw, 560, _START + 56, "目标已完成" if already else "暂无推荐步骤",
              30, ink, anchor="mm")
        _text(draw, 560, _START + 102, "当前 Rating 已达到目标，无需推分。" if already else
              "可增加候选谱面、放宽步数上限，或调整目标 Rating。", 19, muted, anchor="mm")

    for i, step in enumerate(rows):
        y = _START + i * _PITCH
        frame(y, y + 143)
        diff, diff_bg = _difficulty(step, chu)
        _text(draw, 72, y + 35, "STEP", 14, muted, anchor="mm", num=True)
        _text(draw, 72, y + 70, f"{step.step_no:02d}", 34, ink, anchor="mm", num=True)
        _pill(draw, 42, y + 112, step.pool, tint, accent, limit=71, size=15)

        cover = None
        if isinstance(covers, Mapping):
            cover = covers.get(step.music_id)
        elif covers is not None and i < len(covers):
            cover = covers[i]
        if cover is not None:
            canvas.alpha_composite(round_clip(cover, (110, 110), 14), (126, y + 16))
        else:
            draw.rounded_rectangle((126, y + 16, 236, y + 126), 14, fill=tint)
            draw.ellipse((159, y + 38, 203, y + 82), outline=accent, width=3)
            draw.ellipse((176, y + 55, 186, y + 65), fill=accent)
            _text(draw, 181, y + 101, "NO COVER", 12, accent, anchor="mm", num=True)

        _text(draw, 259, y + 31, step.title or "未命名曲目", 28, ink, width=544)
        px = _pill(draw, 259, y + 74, diff, diff_bg, "white", limit=154, size=15)
        meta = f"#{step.music_id}   {step.chart_type.upper()}   定数 {step.ds:.1f}"
        if step.fit_diff is not None and step.fit_diff > 0:
            meta += f"   拟合 {step.fit_diff:.2f}"
        _text(draw, px, y + 74, meta, 16, muted, width=806-px)
        goals = f"{_score(step.current_score, chu)}  →  {_score(step.target_score, chu)}   {step.target_grade}"
        _text(draw, 259, y + 114, goals, 21, ink, width=547, num=True)
        draw.line((824, y + 18, 824, y + 125), fill=line, width=2)
        _text(draw, 848, y + 31, "净增 Rating", 16, muted)
        gain = "+" + _rating(step.net_gain, chu) + ("" if chu else " Ra")
        _pill(draw, 846, y + 72, gain, tint, accent, size=20, limit=212)
        _text(draw, 848, y + 111, "模拟后 " + _rating(step.rating_after, chu), 18, ink, width=218)

    _text(draw, 1076, h - 21, "CHUNITHM  /  X-VERSE-X" if chu else "maimai DX  /  CiRCLE",
          14, muted, anchor="rm", num=True)
    return canvas
