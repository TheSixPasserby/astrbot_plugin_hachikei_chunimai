"""单曲谱面与个人成绩卡。"""

from dataclasses import dataclass, field

from PIL import Image, ImageDraw

from ..data.unified import UnifiedScore, chu_rank_label, compute_dx_stars
from .badges import render_dx_stars, render_rank_badge
from .canvas import (ASSETS_DIR, build_layered_background, draw_frosted_panel,
                     place_sprite, round_clip, truncate_text)
from .font import fit_score_font, get_font
from .sprites import compose_dx_stars_sprite, load_game_sprite


@dataclass
class SongCardDifficulty:
    diff_index: int
    level_label: str
    ds: float | None
    fit_diff: float | None = None
    jp_ds: float | None = None
    charter: str = ""
    notes: dict[str, int] = field(default_factory=dict)
    score: UnifiedScore | None = None


@dataclass
class SongCardData:
    game: str
    song_id: int | str
    title: str
    artist: str = ""
    genre: str = ""
    bpm: int | str = ""
    version: str = ""
    chart_type: str = ""
    aliases: list[str] = field(default_factory=list)
    difficulties: list[SongCardDifficulty] = field(default_factory=list)


def render_song_card(data: SongCardData, cover: Image.Image | None = None) -> Image.Image:
    chu = data.game in ("chunithm", "chu")
    tag = "chu" if chu else "mai"

    def sprite(path):
        return load_game_sprite(ASSETS_DIR, f"{tag}/{path}")

    canvas = build_layered_background(
        1120, 320 + 157 * len(data.difficulties),
        raw_bg=sprite("bg_xversex_new.jpg" if chu else "bg_circle.jpg"), raw_banner=None,
        fallback_stops=((26, 36, 94), (64, 48, 134)) if chu else ((107, 217, 249), (251, 185, 219)),
        veil_rgba=(10, 16, 60, 135) if chu else (238, 253, 255, 124))
    draw = ImageDraw.Draw(canvas)
    ink, muted = ("#f5faff", "#b6caef") if chu else ("#1d3158", "#516989")
    accent = "#69f2ff" if chu else "#006bad"
    fill = (17, 28, 66, 239) if chu else (255, 255, 255, 241)

    def label(x, y, value, size, width, color=ink, anchor="lm", bold=True):
        font = get_font(size, bold=bold)
        text = truncate_text(draw, " ".join(str(value).splitlines()), font, width)
        draw.text((x, y), text, font=font, fill=color, anchor=anchor)

    draw_frosted_panel(canvas, (24, 24, 1096, 282), radius=28, fill=fill)
    if cover is not None:
        canvas.alpha_composite(round_clip(cover, (210, 210), 20), (48, 48))
    else:
        draw.rounded_rectangle((48, 48, 258, 258), 20, "#263d6a")
        label(153, 153, "NO JACKET", 22, 190, "white", "mm")
    logo = sprite("logo_2027.png")
    if logo is not None:
        place_sprite(canvas, logo, 893, 39, 181, 123)
    ident = f"{data.chart_type}  #{data.song_id}".strip()
    edition = "CHUNITHM   /   X-VERSE-X" if chu else "maimai DX   /   CiRCLE"
    label(284, 61, f"{edition}     ·     {ident}", 19, 590, accent)
    title = " ".join(data.title.split())
    for size in (39, 35, 31, 27):
        if draw.textlength(title, font=get_font(size, True)) <= 590:
            break
    label(284, 106, title, size, 590)
    label(285, 148, data.artist, 23, 590, muted, bold=False)
    x = 284
    for text, limit in [(data.genre, 230), (f"BPM  {data.bpm}", 140), (data.version, 296)]:
        font = get_font(18, bold=True)
        text = truncate_text(draw, str(text), font, limit)
        if text:
            w = int(draw.textlength(text, font)) + 28
            draw.rounded_rectangle((x, 179, x+w, 215), 14, "#344c82" if chu else "#def2ff")
            label(x+14, 196, text, 18, w-24)
            x += w+10
    label(285, 242, "别名   " + ("  /  ".join(data.aliases) or "—"), 18, 774, muted, bold=False)

    keys = ("tap", "hold", "slide") + (("air", "flick") if chu else ("touch", "break")) + ("total",)
    names = ["BAS", "ADV", "EXP", "MAS", "ULT" if chu else "Re:MAS"]
    personal = any(row.score for row in data.difficulties)
    tones = ("#19b5cc", "#ffb531", "#8766ed", "#46c98a", "#ff5474")
    for n, row in enumerate(data.difficulties):
        y = 300 + 157*n
        i = row.diff_index
        color = ("#109767", "#c1770a", "#dc405e", "#8551d0", "#364269" if chu else "#bb55b0")[min(i, 4)]
        draw_frosted_panel(canvas, (24, y, 1096, y+142), fill=fill, outline=color, border_width=2)
        draw.line((718, y+18, 718, y+124), "#43567c" if chu else "#d8e3ef", 2)
        draw.rounded_rectangle((40, y+14, 167, y+128), 16, color)
        draw.line((57, y+62, 150, y+62), "white", 1)
        label(104, y+39, names[i] if 0 <= i < 5 else "EX", 20, 118, "white", "mm")
        label(104, y+88, row.level_label, 40, 116, "white", "mm")
        ds = "—" if row.ds is None else f"{row.ds:.1f}"
        label(190, y+32, f"CN  {ds}", 23, 147)
        if row.fit_diff is not None:
            label(338, y+32, f"拟合  {row.fit_diff:.2f}", 20, 165, accent)
        if row.jp_ds is not None:
            diff = round(row.jp_ds - row.ds, 6) if row.ds is not None else 0
            bg, fg = ("#354778" if chu else "#f0ecff"), ink
            value = f"JP  {row.jp_ds:.1f}"
            if abs(diff) >= 0.05:
                if diff > 0:
                    bg, fg = ("#78263e", "#ffafba") if chu else ("#ffe3e5", "#b32740")
                else:
                    bg, fg = ("#1c4c80", "#a5deff") if chu else ("#dcf0ff", "#1064aa")
                value += f"  {diff:+.1f} " + ("↑" if diff > 0 else "↓")
            draw.rounded_rectangle((503, y+15, 685, y+49), 12, bg)
            label(594, y+32, value, 18, 176, fg, "mm")
        label(190, y+70, "谱师   " + (row.charter or "—"), 18, 505, muted, bold=False)
        for k, key in enumerate(keys):
            x = 224 + k*86
            if k < 5:
                draw.rounded_rectangle((x-34, y+86, x+34, y+89), 1, tones[k])
            label(x, y+102, key.upper(), 14, 81, muted, "mm")
            label(x, y+121, row.notes.get(key, "—"), 19, 81, accent if k == 5 else ink, "mm")
        s = row.score
        if not s:
            total = row.notes.get("total", 0)
            counts = [max(0, row.notes.get(key, 0)) for key in keys[:-1]]
            if total:
                label(745, y+43, f"{total:,}   NOTES", 23, 196)
                if personal:
                    label(1064, y+43, "暂无成绩", 17, 102, muted, "rm")
                # 分项可能缺失，也可能包含重叠统计。限制累计宽度，保留未知部分的底色。
                scale = max(total, sum(counts))
                draw.rectangle((746, y+69, 1063, y+82), "#455475" if chu else "#e2eaf5")
                used = 0
                for count, tone in zip(counts, tones):
                    start = round(318 * used / scale)
                    used += count
                    end = round(318 * used / scale)
                    if end > start:
                        draw.rectangle((746+start, y+69, 745+end, y+82), tone)
                label(746, y+105, "物量分布", 16, 300, muted)
            else:
                label(900, y+71, "暂无成绩" if personal else "暂无物量数据", 18, 300, muted, "mm")
            continue
        value = f"{s.score or 0:,}" if chu else f"{s.achievements or 0:.4f}%"
        font = fit_score_font(value, 36, 215)
        draw.text((740, y+36), value, font=font, fill=ink, anchor="lm")
        rank = (s.rate or (chu_rank_label(s.score or 0) if chu else "")).lower().replace("+", "p")
        if rank:
            place_sprite(canvas, sprite(f"rank/{rank}.png") or render_rank_badge(rank), 964, y+15, 110, 43)
        label(741, y+81, f"Rating   {s.rating:.2f}" if chu else f"Rating   {s.rating:.0f}", 21, 193, accent)
        lamps = (s.clear, s.full_combo, s.full_chain) if chu else (s.fc, s.fs)
        for j, lamp in enumerate(lamps):
            if lamp:
                icon = sprite("icon/" + lamp.lower().replace("+", "p") + ".png")
                x, top, width = (740+j*112, y+102, 106) if chu else (964+j*53, y+67, 46)
                if icon:
                    place_sprite(canvas, icon, x, top, width, 25 if chu else 46)
                else:
                    label(x, top+12, lamp.upper(), 13, width)
        if not chu and s.max_dx_score:
            label(741, y+114, f"DX  {s.dx_score or 0}/{s.max_dx_score}", 16, 150, muted)
            stars = compute_dx_stars(s.dx_score, s.max_dx_score)
            if stars:
                place_sprite(canvas, compose_dx_stars_sprite(ASSETS_DIR, stars) or render_dx_stars(stars),
                             889, y+102, 72, 23)
    return canvas
