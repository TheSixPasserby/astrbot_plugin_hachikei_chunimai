"""歌曲定数历史卡，输入仅含展示数据和曲绘。"""

from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageOps

from .canvas import ASSETS_DIR, draw_frosted_panel, round_clip, truncate_text
from .font import get_font, get_num_font
from .sprites import fit_sprite, load_game_sprite


@dataclass
class HistoryColumn:
    name: str
    short_name: str
    is_cn_current: bool
    is_jp_ahead: bool


@dataclass
class HistoryRow:
    diff_index: int
    diff_label: str
    values: list[float | None]
    deltas: list[float | None]
    cn_ds: float | None
    jp_ds: float | None


@dataclass
class DSHistoryCardData:
    game: str
    song_id: str
    title: str
    artist: str
    category: str
    bpm: str
    chart_type: str
    columns: list[HistoryColumn]
    rows: list[HistoryRow]
    source_note: str


def render_ds_history_card(
    data: DSHistoryCardData, cover=None, *, assets_dir=ASSETS_DIR
):
    dark = data.game == "chunithm"
    bottom = 420 + 80 * len(data.rows)
    size = (1160, bottom + 116)
    bg = load_game_sprite(
        assets_dir, "chu/bg_xversex_new.jpg" if dark else "mai/bg_circle.jpg"
    )
    canvas = (
        ImageOps.fit(bg, size)
        if bg
        else Image.new("RGBA", size, "#15173c" if dark else "#dff5ff")
    )
    ink, muted = ("#f6fbff", "#bbc8eb") if dark else ("#213556", "#516887")
    neutral = "#36416a" if dark else "#e9f0fc"
    cn, jp = "#047e99", "#c33972"
    for top, end in [(26, 292), (312, bottom), (bottom + 16, bottom + 90)]:
        draw_frosted_panel(
            canvas,
            (28, top, 1132, end),
            radius=26,
            fill=(18, 23, 58, 231) if dark else (255, 255, 255, 237),
            outline=(121, 188, 247, 174) if dark else (255, 255, 255, 255),
        )
    draw = ImageDraw.Draw(canvas)

    def label(x, y, text, sz, color=ink, anchor="mm", numeric=False):
        draw.text(
            (x, y),
            text,
            font=get_num_font(sz) if numeric else get_font(sz, True),
            fill=color,
            anchor=anchor,
        )

    def pill(x, y, text, bg, fg="white", sz=17, h=32):
        w = int(draw.textlength(text, font=get_font(sz, True))) + 26
        draw.rounded_rectangle((x, y - h // 2, x + w, y + h // 2), h // 2, bg)
        label(x + w / 2, y, text, sz, fg)
        return x + w + 9

    draw_frosted_panel(canvas, (52, 51, 246, 245), radius=23, shadow_alpha=70)
    if cover:
        canvas.alpha_composite(round_clip(cover, (184, 184), 19), (57, 56))
    else:
        draw.rounded_rectangle((57, 56, 241, 240), 19, neutral)
        label(149, 148, "♪", 70, muted)
    if data.chart_type:
        badge = load_game_sprite(assets_dir, f"mai/type/{data.chart_type.lower()}.png")
        if badge:
            badge = fit_sprite(badge, 108, 34)
            canvas.alpha_composite(
                badge, (149 - badge.width // 2, 240 - badge.height // 2)
            )
        else:
            pill(110, 240, data.chart_type, cn)
    else:
        label(149, 264, "CHUNITHM", 18, muted)
    label(276, 58, "定数历史    /    CHART CONSTANTS", 17, muted, "lm")
    title = data.title
    for sz in range(39, 23, -1):
        if draw.textlength(title, font=get_font(sz, True)) <= 820:
            break
    if draw.textlength(title, font=get_font(sz, True)) > 820:
        line = truncate_text(draw, title, get_font(sz, True), 820)[:-3]
        label(276, 89, line, sz, anchor="lm")
        label(
            276,
            118,
            truncate_text(draw, title[len(line) :], get_font(sz, True), 820),
            sz,
            anchor="lm",
        )
    else:
        label(276, 102, title, sz, anchor="lm")
    label(
        276,
        150,
        truncate_text(draw, data.artist or "—", get_font(19, True), 810),
        19,
        muted,
        "lm",
    )
    current = next(c.name for c in data.columns if c.is_cn_current)
    x = 276
    for text in [
        f"ID: {data.song_id}",
        data.category or "分类 —",
        f"BPM {data.bpm or '—'}",
    ]:
        x = pill(
            x, 194, truncate_text(draw, text, get_font(17, True), 145), neutral, ink
        )
    x = pill(x, 194, "国服当前: " + current.removeprefix("maimai DX "), cn)
    pill(
        x,
        194,
        "日服最新: " + data.columns[-1].name.removeprefix("maimai でらっくす "),
        jp,
    )
    x = 276
    for row in data.rows[3:]:
        a, b = row.cn_ds, row.jp_ds
        if a is None and b is None:
            continue
        summary = f"CN {a:.1f}" if a is not None else "CN —"
        if a == b:
            summary += "   与日服一致"
        else:
            summary += f" → JP {b:.1f}" if b is not None else " → JP —"
            if a and b:
                summary += " ↑" if b > a else " ↓"
        x = pill(x, 247, row.diff_label + "   " + summary, neutral, ink, 19, 38)

    label(116, 360, "难度", 22)
    step = 920 / len(data.columns)
    for j, col in enumerate(data.columns):
        x = 188 + (j + 0.5) * step
        tagged = col.is_cn_current or col.is_jp_ahead
        if tagged:
            color = cn if col.is_cn_current else jp
            tint = (
                ("#153955" if dark else "#ddf8fc")
                if col.is_cn_current
                else ("#42284e" if dark else "#ffeaf2")
            )
            draw.rounded_rectangle(
                (x - step / 2 + 3, 325, x + step / 2 - 3, bottom - 14), 15, tint
            )
            pill(x - 23, 345, "CN" if col.is_cn_current else "JP", color, sz=14, h=24)
        label(x, 376 if tagged else 361, col.short_name, 21)
    colors = [
        "#20ba82",
        "#ffa820",
        "#ef4766",
        "#914ce0",
        "#2b1e3a" if dark else "#d47ee0",
    ]
    for i, row in enumerate(data.rows):
        y = 440 + 80 * i
        draw.line(
            (55, y - 40, 1105, y - 40), fill="#495478" if dark else "#dce4f1", width=1
        )
        draw.rounded_rectangle(
            (56, y - 22, 176, y + 22),
            14,
            colors[row.diff_index],
            outline="#ff456b" if row.diff_label == "ULT" else None,
            width=3,
        )
        label(116, y, row.diff_label, 20, "#432804" if i == 1 else "white")
        seen = False
        for j, (v, delta) in enumerate(zip(row.values, row.deltas)):
            x = 188 + (j + 0.5) * step
            if v is None:
                label(x, y, "-", 23, muted, numeric=True)
                continue
            if delta:
                up = delta > 0
                box = (x - step / 2 + 5, y - 33, x + step / 2 - 5, y + 33)
                if dark:
                    tint = (120, 38, 62) if up else (28, 76, 128)
                    cell = Image.new("RGBA", (int(step)-9, 67))
                    ImageDraw.Draw(cell).rounded_rectangle((0, 0, cell.width-1, 66), 13, (*tint, 220))
                    canvas.alpha_composite(cell, (int(box[0]), int(box[1])))
                    change_color = "#ffafba" if up else "#a5deff"
                else:
                    draw.rounded_rectangle(box, 13, "#ffe3e5" if up else "#dcf0ff")
                    change_color = "#e03e52" if up else "#1b7fd4"
                label(
                    x,
                    y + 16,
                    f"{delta:+.1f} " + ("↑" if up else "↓"),
                    16,
                    change_color,
                )
            elif not seen:
                label(x, y + 16, "NEW", 14, muted)
            label(
                x,
                y - 11 if delta or not seen else y,
                f"{v:.1f}",
                26,
                ("white" if dark else "#233958") if delta else ink,
                numeric=True,
            )
            seen = True
    y = bottom + 53
    x = pill(53, y, "↑ 升定数", "#78263e" if dark else "#ffe3e5", "#ffafba" if dark else "#c93349")
    x = pill(x, y, "↓ 降定数", "#1c4c80" if dark else "#dcf0ff", "#a5deff" if dark else "#1266ad")
    x = pill(x, y, "CN 国服当前", cn)
    pill(x, y, "JP 日服 · 最右为最新", jp)
    label(1104, y, "数据源  " + data.source_note, 16, muted, "rm")
    return canvas.convert("RGB")
