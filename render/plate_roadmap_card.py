"""2027 双游戏清牌路线图；调用方可用 PlateRoadmapCardData(**asdict(result))。"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TypedDict

from PIL import Image, ImageDraw

from .canvas import (
    ASSETS_DIR, build_layered_background, draw_frosted_panel, place_sprite,
    round_clip, truncate_text,
)
from .font import get_font, get_num_font
from .sprites import load_game_sprite

_ASSETS_DIR = ASSETS_DIR
clear_cache = load_game_sprite.cache_clear


class PlateRoadmapCardItem(TypedDict):
    music_id: int
    title: str
    level_index: int
    level_label: str
    chart_type: str
    ds: float
    fit_diff: float | None
    current_score: float | int | None
    current_lamp: str
    gap_text: str
    tier: str
    effort_score: float


@dataclass(slots=True)
class PlateRoadmapCardData:
    """纯展示数据。all_remaining 可选，仅用来标出各梯队实际剩余数量。"""

    game: str = "maimai"
    player_name: str = ""
    plate_name: str = ""
    goal: str = "sss"
    total_charts: int = 0
    completed_charts: int = 0
    remaining_charts: int = 0
    completion_rate: float = 0.0  # 0..100
    quick_wins: tuple[PlateRoadmapCardItem, ...] = ()
    steady_picks: tuple[PlateRoadmapCardItem, ...] = ()
    boss_charts: tuple[PlateRoadmapCardItem, ...] = ()
    all_remaining: tuple[PlateRoadmapCardItem, ...] = ()


@dataclass(frozen=True, slots=True)
class _Theme:
    ink: str
    muted: str
    track: str
    accent: str
    row: str
    outline: str
    panel: tuple[int, int, int, int]
    edge: tuple[int, int, int, int]
    tiers: tuple[tuple[str, str], ...]  # Foreground and pill background.


_LIGHT = _Theme("#183059", "#456181", "#dfedf8", "#106f94", "#f5faff", "#d5e5f1",
                (255, 255, 255, 235), (255, 255, 255, 250),
                (("#8a4d08", "#fff0cb"), ("#0d637f", "#d9f6ff"), ("#8f3e89", "#fae1f4")))
_DARK = _Theme("#f2f8ff", "#b7c9e6", "#334766", "#7ef3e4", "#202f51", "#405476",
               (20, 29, 58, 237), (121, 155, 211, 158),
               (("#ffdb90", "#504124"), ("#7df1ed", "#234557"), ("#ffc0ff", "#503655")))
_TITLES = ("临门一脚", "稳健推进", "高难攻坚")
_ENGLISH = ("QUICK WINS", "STEADY PROGRESS", "BOSS CHARTS")
_DIFF = ("#167650", "#85570b", "#9d3953", "#6c3c9d", "#8a3f91")
_WIDTH, _ROW_W, _ROW_H, _PITCH, _LIMIT = 1280, 578, 104, 114, 6


def _single(value: str) -> str:
    # Bound text before sending to Pillow's shaper, including hostile-length labels.
    return " ".join(value[:512].split())


def _text(d, x, y, label, size, color, *, number=False, width=None, anchor="lm"):
    label = _single(label)
    if number and all(ch.isascii() or ch in "→·" for ch in label):
        font = get_num_font(size)
    else:
        font = get_font(size, bold=True)
    if width is not None:
        label = truncate_text(d, label, font, width)
    d.text((x, y), label, fill=color, font=font, anchor=anchor)


def _pill(d, x, y, label, fg, bg, *, limit, right=False, size=16):
    font = get_font(size, bold=True)
    label = truncate_text(d, _single(label), font, limit - 18)
    w = round(d.textlength(label, font=font)) + 18
    x = x - w if right else x
    d.rounded_rectangle((x, y - 13, x + w, y + 13), 9, fill=bg)
    d.text((x + w / 2, y), label, font=font, fill=fg, anchor="mm")
    return x + w


def _score(value: int | float | None, dark: bool) -> str:
    if value is None:
        return "未游玩"
    return f"{value:,.0f}" if dark else f"{value:.4f}%"


def _row(canvas, d, x, y, item, colors, tone, cover, dark):
    fg, tint = tone
    d.rounded_rectangle((x, y, x + _ROW_W, y + _ROW_H), 15,
                        fill=colors.row, outline=colors.outline)
    cx, cy = x + 12, y + 18
    if cover is not None:
        canvas.alpha_composite(round_clip(cover, (66, 66), 10), (cx, cy))
    else:
        d.rounded_rectangle((cx, cy, cx + 65, cy + 65), 10, fill=colors.track)
        d.ellipse((cx + 18, cy + 18, cx + 48, cy + 48), outline=colors.muted, width=2)
        d.ellipse((cx + 30, cy + 30, cx + 36, cy + 36), fill=fg)

    start = x + 92
    right = x + _ROW_W - 15
    _text(d, start, y + 23, item["title"] or f"ID {item['music_id']}",
          21, colors.ink, width=right - start)
    idx = item["level_index"]
    diff_bg = ("#48446d" if dark and idx == 4 else _DIFF[idx]
               if 0 <= idx < len(_DIFF) else "#465974")
    kind = item["chart_type"] if not dark else ""
    difficulty = " ".join(v for v in (item["level_label"] or "?", kind) if v)
    metax = _pill(d, start, y + 53, difficulty, "#ffffff", diff_bg, limit=171, size=14) + 10
    ds = f"{item['ds']:.1f}" if item["ds"] > 0 else "—"
    chart_details = f"定数 {ds}"
    if item["fit_diff"] is not None and item["fit_diff"] > 0:
        chart_details += f" · 拟合 {item['fit_diff']:.2f}"
    _text(d, metax, y + 53, chart_details, 15, colors.muted, width=right - metax)

    # Only the gap pill occupies the final 154 px; score and lamp never enter it.
    current = item["current_score"]
    gap = item["gap_text"] or "待达成"
    # Missing score alone does not mean unplayed: a lamp may exist with no score.
    value = ("缺少分数" if current is None and gap != "未游玩" else _score(current, dark))
    _text(d, start, y + 82, value, 17, colors.ink, width=123, number=True)
    if item["current_lamp"]:
        _pill(d, start + 131, y + 82, item["current_lamp"], colors.muted, colors.track,
              size=13, limit=124)
    _pill(d, right, y + 82, gap, fg, tint, limit=154, right=True, size=15)


def render_plate_roadmap_card(
    data: PlateRoadmapCardData,
    *,
    covers: Mapping[int, Image.Image] | None = None,
    plate_image: Image.Image | None = None,
) -> Image.Image:
    """按梯队保留上层顺序，每组最多显示六谱；不修改任何输入。"""
    if data.game not in ("maimai", "chunithm"):
        raise ValueError("game 必须是 maimai 或 chunithm")
    dark = data.game == "chunithm"
    colors = _DARK if dark else _LIGHT
    art = "chu" if dark else "mai"
    bg = "bg_xversex_new.jpg" if dark else "bg_circle.jpg"
    edition = "X-VERSE-X" if dark else "CiRCLE"
    shelves = (data.quick_wins, data.steady_picks, data.boss_charts)
    header_end = 285
    body_top = header_end + 19
    complete = data.total_charts > 0 and data.remaining_charts == 0
    empty = data.total_charts == 0
    heights = [81 + ((min(_LIMIT, len(picks)) + 1) // 2) * _PITCH if picks else 119
               for picks in shelves]
    body_h = 160 if complete or empty else sum(heights) + 18 * (len(heights) - 1)
    h = body_top + body_h + 51
    canvas = build_layered_background(
        _WIDTH, h, raw_bg=load_game_sprite(_ASSETS_DIR, f"{art}/{bg}"), raw_banner=None,
        fallback_stops=((22, 36, 81), (58, 38, 99)) if dark else ((254, 213, 237), (215, 242, 255)),
        veil_rgba=(13, 18, 50, 128) if dark else (255, 247, 255, 102),
    )
    d = ImageDraw.Draw(canvas)

    def panel(y1, y2):
        draw_frosted_panel(canvas, (28, y1, 1252, y2), radius=24, fill=colors.panel,
                           outline=colors.edge, shadow_alpha=56)

    panel(24, header_end)
    _text(d, 55, 57, f"{edition}  /  PLATE ROADMAP", 16, colors.accent, number=True)
    name_width = 535 if plate_image is not None else 885
    _text(d, 53, 98, data.plate_name or "清牌路线图", 37, colors.ink, width=name_width)
    goal_right = _pill(d, 54, 139, f"目标 {data.goal.upper()}", colors.accent, colors.track, limit=166)
    _text(d, goal_right + 13, 139, data.player_name or "玩家", 18, colors.muted,
          width=55 + name_width - goal_right - 13)
    if plate_image is not None:
        place_sprite(canvas, plate_image.convert("RGBA"), 604, 50, 404, 101)
    logo = load_game_sprite(_ASSETS_DIR, f"{art}/logo_2027.png")
    if logo is not None:
        place_sprite(canvas, logo, 1018, 32, 218, 126)
    else:
        _text(d, 1214, 81, edition, 22, colors.accent, number=True, anchor="rm")

    d.line((54, 167, 1225, 167), fill=colors.outline)
    _text(d, 54, 194, "完成进度", 18, colors.muted)
    _text(d, 161, 193, f"{data.completed_charts:,} / {data.total_charts:,}",
          27, colors.ink, number=True, width=350)
    _text(d, 705, 194, f"{data.completion_rate:.2f}%", 24, colors.accent,
          number=True, width=185, anchor="mm")
    _text(d, 1225, 194, f"还剩 {data.remaining_charts:,} 张谱面", 18, colors.muted,
          width=340, anchor="rm")
    d.rounded_rectangle((54, 231, 1225, 246), 7, fill=colors.track)
    span = round(1171 * max(0.0, min(1.0, data.completion_rate / 100.0)))
    if span:
        d.rounded_rectangle((54, 231, 54 + span, 246), min(7, span // 2), fill=colors.accent)

    if complete or empty:
        panel(body_top, body_top + body_h)
        title = "清牌完成！" if complete else "暂无目标谱面"
        note = "全部目标谱面已达成，无需继续补分。" if complete else "目标集合为空，请先选定需要完成的谱面。"
        _text(d, 640, body_top + 59, title, 32, colors.accent, anchor="mm")
        _text(d, 640, body_top + 108, note, 19, colors.muted, anchor="mm")
    else:
        counts = Counter(item["tier"] for item in data.all_remaining)
        y = body_top
        for index, (name, en, picks, section_h, tone) in enumerate(
            zip(_TITLES, _ENGLISH, shelves, heights, colors.tiers), 1
        ):
            panel(y, y + section_h)
            rows = picks[:_LIMIT]
            fg, tint = tone
            _pill(d, 53, y + 34, f"{index:02}", fg, tint, limit=58)
            _text(d, 102, y + 33, name, 27, colors.ink)
            _text(d, 250, y + 35, en, 15, fg, number=True)
            count = max(len(picks), counts[name])
            qty = f"显示 {len(rows)} / 共 {count} 张" if len(rows) < count else f"{count} 张谱面"
            _text(d, 1225, y + 34, qty, 16, colors.muted, anchor="rm")
            if not rows:
                _text(d, 640, y + 83, "本次未列出该梯队谱面" if count else "此梯队暂无谱面",
                      18, colors.muted, anchor="mm")
            for i, item in enumerate(rows):
                cover = covers.get(item["music_id"]) if covers is not None else None
                _row(canvas, d, 52 + 598 * (i % 2), y + 67 + _PITCH * (i // 2),
                     item, colors, tone, cover, dark)
            y += section_h + 18

    _text(d, 30, h - 24, "CHUNITHM / X-VERSE-X" if dark else "maimai DX / CiRCLE",
          14, colors.ink, number=True)
    _text(d, 1250, h - 24, "推荐顺序仅作练习参考", 15, colors.ink, anchor="rm")
    return canvas.convert("RGB")
