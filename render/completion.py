"""按定数分组的双游戏曲绘表。"""

from dataclasses import dataclass
from PIL import Image, ImageDraw, ImageEnhance
from .canvas import (
    ASSETS_DIR,
    build_layered_background,
    draw_frosted_panel,
    place_sprite,
    round_clip,
    truncate_text,
)
from .sprites import load_game_sprite, chu_trophy_index
from .plate_preview import draw_plate
from .font import get_font
from ..data.unified import chu_rank_label

_ASSETS_DIR = ASSETS_DIR
clear_cache = load_game_sprite.cache_clear
COLORS = ["#20ba82", "#ffa820", "#ef4766", "#914ce0", "#db85de", "#3fc4e6"]
INK = "#172e58"


@dataclass(slots=True)
class CompletionItem:
    music_id: int
    title: str
    level_index: int
    ds: float
    chart_type: str = "dx"
    completed: bool = False
    played: bool = False
    rate: str = ""
    fc: str = ""
    fs: str = ""
    clear: str = ""
    achievements: float | None = None
    score: int | None = None


def background(root, chu, w, h, wide=False):
    path = ("chu/bg_xversex_new.jpg" if wide else "chu/bg_xversex_recents.jpg") if chu else "mai/bg_circle.jpg"
    raw = load_game_sprite(root, path)
    if raw is None:
        fallback_path = ("chu/bg_verse_wide.jpg" if wide else "chu/bg_verse_portrait.jpg") if chu else "mai/bg_prism.jpg"
        raw = load_game_sprite(root, fallback_path)
    return build_layered_background(
        w,
        h,
        raw_bg=raw,
        raw_banner=None,
        fallback_stops=[(14, 24, 70), (42, 86, 140)] if chu else [(255, 212, 238), (226, 240, 255)],
        veil_rgba=(12, 26, 73, 138) if chu else (255, 248, 255, 118),
    )


def _tile(canvas, x, y, item, cover, chu, mode):
    d = ImageDraw.Draw(canvas)

    def sprite(path, x0, y0, w, h):
        img = load_game_sprite(_ASSETS_DIR, ("chu/" if chu else "mai/") + path + ".png")
        place_sprite(canvas, img, x0, y0, w, h)
        if img is None:
            d.text(
                (x0 + w // 2, y0 + h // 2),
                path.split("/")[-1].upper()[:5],
                "white",
                get_font(11),
                anchor="mm",
            )

    color = COLORS[item.level_index % 6]
    d.rounded_rectangle((x - 3, y - 3, x + 98, y + 98), 12, color)
    if cover is None:
        cover = Image.new("RGB", (96, 96), INK)
        ImageDraw.Draw(cover).text((48, 45), str(item.music_id), "white", get_font(19), anchor="mm")
    pic = round_clip(cover, (96, 96), 10)
    if mode != "ds_table" and not item.completed:
        if not item.played:
            pic = ImageEnhance.Color(pic).enhance(0.28)
        pic = ImageEnhance.Brightness(pic).enhance(0.77 if item.played else 0.55)
    canvas.alpha_composite(pic, (x, y))
    if mode == "ds_table":
        if chu:
            d.polygon([(x, y), (x + 27, y), (x, y + 27)], color)
        else:
            sprite("type/" + ("dx" if item.chart_type.lower() == "dx" else "std"), x + 1, y + 2, 45, 19)
    elif item.played or item.completed:
        canvas.alpha_composite(Image.new("RGBA", (94, 30), (5, 14, 38, 189)), (x + 1, y + 63))
        rank = (item.rate or (chu_rank_label(item.score or 0) if chu else "")).lower().replace("+", "p")
        if rank:
            sprite("rank/" + rank, x + 3, y + 66, 58, 24)
        if item.completed:
            if item.fc:
                sprite("icon/" + item.fc.lower(), x + 61, y + 63, 34, 30)
            d.ellipse((x + 67, y + 2, x + 93, y + 28), "#00ab76", "white", 2)
            d.line([(x + 73, y + 14), (x + 78, y + 20), (x + 87, y + 10)], "white", 3)
    elif mode == "unfinished":
        d.rounded_rectangle((x + 15, y + 37, x + 81, y + 60), 8, INK)
        d.text((x + 48, y + 48), "未游玩", "white", get_font(15), anchor="mm")
    label = f"{item.music_id} {item.title}"
    if mode == "unfinished" and item.played:
        label = str(item.score) if chu else f"{item.achievements or 0:.4f}%"
    d.text((x + 48, y + 111), truncate_text(d, label, get_font(14), 105), INK, get_font(14), anchor="mm")


def render_completion_table(
    title: str,
    subtitle: str,
    groups: list[tuple[str, list[CompletionItem]]],
    covers: dict[int, Image.Image],
    *,
    game: str = "maimai",
    mode: str = "completion",
    total_count: int = 0,
    completed_count: int = 0,
    plate_image: Image.Image | None = None,
    trophy_banner: tuple[str, str] | None = None,
    extra_pills: list[tuple[str, str]] | None = None,
) -> Image.Image:
    chu = game == "chunithm"
    rows = []
    for label, items in sorted(groups, key=lambda pair: pair[1][0].ds if pair[1] else 0, reverse=True):
        visible = [t for t in items if not t.completed or mode != "unfinished"]
        for i in range(0, len(visible), 12):
            rows.append((label, visible[i : i + 12]))
    h = 174 + 136 * len(rows) + 48
    canvas = background(_ASSETS_DIR, chu, 1560, h)
    draw_frosted_panel(canvas, (30, 15, 1530, 156))
    d = ImageDraw.Draw(canvas)

    def label(x, y, s, size, width, color=INK):
        font = get_font(size, True)
        d.text((x, y), truncate_text(d, s, font, width), color, font, anchor="lm")

    if mode != "ds_table" and (plate_image is not None or trophy_banner):
        label(64, 47, title, 30, 665)
        if trophy_banner:
            text, tier = trophy_banner
            idx = chu_trophy_index("bronze" if tier == "copper" else tier)
            sprite = load_game_sprite(_ASSETS_DIR, f"chu/trophy/{idx}.png")
            if sprite is None:
                d.rounded_rectangle((64, 79, 484, 132), 14, "#ffe5a4")
            else:
                place_sprite(canvas, sprite, 64, 76, 420, 60)
            font = get_font(19, True)
            d.text((274, 105), truncate_text(d, text, font, 365), INK, font,
                   anchor="mm", stroke_width=1, stroke_fill="white")
        else:
            draw_plate(canvas, plate_image, 64, 73, 420, 68)
        label(504, 105, subtitle, 19, 224, "#455e88")
    else:
        label(64, 57, title, 38, 680)
        label(65, 111, subtitle, 21, 670, "#455e88")
    place_sprite(
        canvas,
        load_game_sprite(_ASSETS_DIR, ("chu" if chu else "mai") + "/logo_2027.png"),
        1302,
        21,
        219,
        129,
    )
    if mode != "ds_table":
        p = completed_count / max(total_count, 1)
        label(755, 45, f"已完成 {completed_count} / {total_count}   ·   {p:.1%}", 24, 545)
        d.rounded_rectangle((755, 70, 1295, 81), 5, "#d3e1f4")
        if p:
            d.rounded_rectangle((755, 70, 755 + int(540 * p), 81), 5, "#09b496")
    for i, (k, v) in enumerate((extra_pills or [])[:4]):
        x = 755 + 137 * i
        d.rounded_rectangle((x, 97, x + 128, 134), 16, "#29477a")
        label(x + 13, 115, f"{k}  {v}", 17, 106, "white")
    for j, (ds, items) in enumerate(rows):
        y = 174 + j * 136
        d.rounded_rectangle((30, y, 1530, y + 130), 16, "#f6faff")
        d.rounded_rectangle((43, y + 8, 131, y + 122), 14, ["#3266c3", "#5a50ba", "#146e92"][j % 3])
        count = f"{len(items)}曲" if mode == "ds_table" else f"{sum(t.completed for t in items)}/{len(items)}"
        for dy, txt, size in [(47, ds, 27), (86, count, 17)]:
            d.text((87, y + dy), txt, "white", get_font(size, True), anchor="mm")
        for i, t in enumerate(items):
            _tile(canvas, 161 + i * 114, y + 8, t, covers.get(t.music_id), chu, mode)
    d.text(
        (780, h - 24),
        ("CHUNITHM" if chu else "maimai DX") + "    /    CHUNIMAI     ·     " + str(len(rows)) + " ROWS",
        "white" if chu else INK,
        get_font(16),
        anchor="mm",
    )
    return canvas
