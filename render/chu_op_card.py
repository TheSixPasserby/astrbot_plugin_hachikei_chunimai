"""2027 X-VERSE-X 卡片。命令层可直接传 ChuOPCardData(**asdict(report))。"""

from __future__ import annotations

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


class ChuOPCardEntry(TypedDict):
    music_id: int
    title: str
    level_index: int
    level_label: str
    ds: float
    score: int
    full_combo: str
    current_op: float
    max_op: float
    potential_gain: float
    op_ratio: float  # 0..1, unlike op_percent.


@dataclass(slots=True)
class ChuOPCardData:
    player_name: str = ""
    mode_label: str = "按曲最佳"
    total_op: float = 0.0
    max_total_op: float = 0.0
    op_percent: float = 0.0
    played_count: int = 0
    catalog_count: int = 0
    top_entries: tuple[ChuOPCardEntry, ...] = ()
    potential_entries: tuple[ChuOPCardEntry, ...] = ()


_INK, _SOFT = "#f0f6ff", "#b4c5e1"
_AQUA, _PINK, _TRACK = "#77efe1", "#ffacde", "#344564"
_DIFF = ("#235b4c", "#74511d", "#80384c", "#633e8c", "#474267")
_WIDTH, _COL_W, _ROW_H, _CAP = 1280, 602, 82, 10


def _single(text: str) -> str:
    # Do not ask Pillow to shape a megabyte-long player or song name.
    return " ".join(text[:512].split())


def _text(d, xy, label, size, *, color=_INK, number=False, width=None, anchor="lm"):
    label = _single(label)
    font = get_num_font(size) if number and label.isascii() else get_font(size, bold=True)
    if width is not None:
        label = truncate_text(d, label, font, width)
    d.text(xy, label, font=font, fill=color, anchor=anchor)


def _pill(d, x, cy, label, *, bg, fg, max_width, right=False, size=16):
    font = get_font(size, bold=True)
    label = truncate_text(d, _single(label), font, max_width - 20)
    width = round(d.textlength(label, font=font)) + 20
    x = x - width if right else x
    d.rounded_rectangle((x, cy - 13, x + width, cy + 13), radius=9, fill=bg)
    d.text((x + width / 2, cy), label, font=font, fill=fg, anchor="mm")


def _bar(d, x, y, w, h, ratio, color):
    d.rounded_rectangle((x, y, x + w, y + h), h // 2, fill=_TRACK)
    span = round(w * max(0., min(1., ratio)))
    if span:
        d.rounded_rectangle((x, y, x + span, y + h), min(h, span) // 2, fill=color)


def _op(value: float) -> str:
    """Preserve the SSS-region 0.0015 increments rather than show +0.00."""
    whole, fraction = f"{value:,.4f}".split(".")
    return whole + "." + fraction.rstrip("0").ljust(2, "0")


def _jacket(canvas, d, x, y, cover, accent):
    if cover is not None:
        canvas.alpha_composite(round_clip(cover, (56, 56), 10), (x, y))
        return
    d.rounded_rectangle((x, y, x + 55, y + 55), 10, fill="#1b2942", outline="#435978")
    for r, color in ((15, "#526c8a"), (8, accent)):
        cx, cy = x + 28, y + 28
        d.line([(cx, cy-r), (cx+r, cy), (cx, cy+r), (cx-r, cy), (cx, cy-r)],
               fill=color, width=2)


def _row(canvas, d, x, y, rank, entry, covers, potential):
    right = x + _COL_W - 20
    accent = _PINK if potential else _AQUA
    d.line((x + 20, y, right, y), fill=_TRACK)
    _text(d, (x + 34, y + 40), f"{rank:02d}", 16, color=_SOFT, number=True, anchor="mm")
    _jacket(canvas, d, x + 55, y + 13,
            covers.get(entry["music_id"]) if covers is not None else None, accent)
    start = x + 125
    _text(d, (start, y + 25), entry["title"] or f"ID {entry['music_id']}", 21,
          width=right - start - 134)
    idx = entry["level_index"]
    shade = _DIFF[idx] if 0 <= idx < len(_DIFF) else _TRACK
    _pill(d, start, y + 56, f"{entry['level_label']} {entry['ds']:.1f}",
          bg=shade, fg=_INK, max_width=136, size=14)
    _text(d, (x + 270, y + 56), f"{entry['score']:,}", 17, number=True, width=113)
    if entry["full_combo"]:
        _pill(d, x + 385, y + 56, entry["full_combo"], bg="#264252", fg=_AQUA,
              max_width=65, size=14)
    if potential:
        _pill(d, right, y + 25, f"+{_op(entry['potential_gain'])} OP", bg="#563653",
              fg=accent, max_width=132, right=True)
    else:
        _text(d, (right, y + 25), f"{_op(entry['current_op'])} OP", 19,
              color=accent, number=True, anchor="rm", width=132)
        _bar(d, right - 100, y + 54, 100, 6, entry["op_ratio"], accent)


def render_chu_op_card(
    data: ChuOPCardData,
    covers: Mapping[int, Image.Image] | None = None,
    avatar: Image.Image | None = None,
) -> Image.Image:
    """按报告已有顺序绘制，每栏最多十行；不修改输入、曲绘或缓存素材。"""
    top, potential = data.top_entries[:_CAP], data.potential_entries[:_CAP]
    body_top, first = 278, 368
    bottom = first + max(1, len(top), len(potential)) * _ROW_H + 18
    h = bottom + 51
    canvas = build_layered_background(
        _WIDTH, h, raw_bg=load_game_sprite(_ASSETS_DIR, "chu/bg_xversex_new.jpg"),
        raw_banner=None, fallback_stops=[(17, 29, 69), (42, 64, 99), (44, 27, 84)],
        veil_rgba=(14, 20, 49, 149),
    )
    d = ImageDraw.Draw(canvas)

    def panel(box):
        draw_frosted_panel(canvas, box, radius=23, fill=(20, 30, 59, 238),
                           outline=(125, 161, 212, 167), shadow_alpha=60)

    panel((28, 24, 1252, 260))
    if avatar is not None:
        canvas.alpha_composite(round_clip(avatar, (76, 76), 17), (55, 47))
    else:
        d.rounded_rectangle((55, 47, 131, 123), 17, fill="#263b55", outline="#54758d")
        _text(d, (93, 85), _single(data.player_name)[:1] or "OP", 27, color=_AQUA, anchor="mm")
    _text(d, (152, 62), "CHUNITHM   /   OVER POWER", 16, color=_AQUA, number=True)
    _text(d, (150, 99), data.player_name or "玩家", 34, width=616)
    _pill(d, 785, 86, data.mode_label, bg="#273f58", fg=_AQUA, max_width=190)
    logo = load_game_sprite(_ASSETS_DIR, "chu/logo_2027.png")
    if logo is not None:
        place_sprite(canvas, logo, 1020, 40, 199, 84)
    else:
        _text(d, (1217, 82), "X-VERSE-X", 24, color=_AQUA, number=True, anchor="rm")

    d.line((56, 140, 1224, 140), fill=_TRACK)
    _text(d, (56, 167), "总 OP  /  理论满 OP", 17, color=_SOFT)
    totals = f"{_op(data.total_op)} / {_op(data.max_total_op)}"
    _text(d, (54, 213), totals, 34 if len(totals) < 26 else 26, number=True, width=540)
    _text(d, (630, 167), "OP 完成度", 17, color=_SOFT)
    _text(d, (925, 167), f"{data.op_percent:.2f}%", 23, color=_AQUA, number=True, anchor="rm")
    _bar(d, 630, 206, 295, 12, data.op_percent / 100, _AQUA)
    _text(d, (992, 167), "已玩  /  收录", 17, color=_SOFT)
    _text(d, (990, 213), f"{data.played_count:,} / {data.catalog_count:,}", 25,
          number=True, width=233)

    for x, rows, rhs in ((28, top, False), (650, potential, True)):
        panel((x, body_top, x + _COL_W, bottom))
        accent = _PINK if rhs else _AQUA
        heading = "02  /  POTENTIAL GAIN" if rhs else "01  /  TOP OVER POWER"
        _text(d, (x + 24, body_top + 26), heading, 14, number=True, color=accent)
        _text(d, (x + 22, body_top + 59), "补分潜力榜" if rhs else "最高 OP 榜", 27)
        _text(d, (x + _COL_W - 21, body_top + 61),
              "已玩谱面 · 距满 OP" if rhs else "实得 OP · 单谱完成度", 15, color=_SOFT, anchor="rm")
        if not rows:
            msg = ("暂无可补分谱面" if rhs else
                   "本次未列出成绩" if data.played_count else "暂无有效游玩成绩")
            _text(d, (x + _COL_W // 2, (first + bottom) // 2 - 3), msg, 21,
                  color=_SOFT, anchor="mm")
        for n, entry in enumerate(rows, 1):
            _row(canvas, d, x, first + (n - 1) * _ROW_H, n, entry, covers, rhs)

    _text(d, (30, h - 25), "X-VERSE-X   /   OP REPORT", 14, number=True)
    _text(d, (1249, h - 25), "补分值为谱面理论缺口，不等于总 OP 净增。", 15,
          color=_INK, anchor="rm")
    return canvas.convert("RGB")
