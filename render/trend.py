"""Rating 历史折线图。"""

from dataclasses import dataclass
import math
from PIL import Image, ImageDraw, ImageChops
from .canvas import ASSETS_DIR, draw_frosted_panel, truncate_text
from .completion import background, INK
from .sprites import load_game_sprite
from .font import get_font

_ASSETS_DIR = ASSETS_DIR
clear_cache = load_game_sprite.cache_clear


@dataclass(slots=True)
class TrendPoint:
    label: str
    rating: float


def render_rating_trend(
    player_name: str, game: str, points: list[TrendPoint], *, current_rating: float = 0.0, subtitle: str = ""
) -> Image.Image:
    chu = game == "chunithm"
    im = background(_ASSETS_DIR, chu, 1280, 680, True)
    for a, b in [(22, 173), (192, 650)]:
        draw_frosted_panel(im, (30, a, 1250, b))
    d = ImageDraw.Draw(im)

    def txt(x, y, s, size=18, anchor="lm", color=INK, width=400):
        f = get_font(size, True)
        d.text((x, y), truncate_text(d, s, f, width), color, f, anchor=anchor)

    values = [p.rating for p in points] or [current_rating]
    n = len(values)
    lo, hi = min(values), max(values)

    def fmt(v):
        return f"{v:.2f}" if chu else f"{v:.0f}"

    d.rounded_rectangle((66, 42, 230, 79), 18, INK)
    txt(148, 60, "CHUNITHM" if chu else "maimai DX", 19, "mm", "white")
    txt(248, 60, player_name, 26, width=300)
    txt(67, 119, subtitle or "底分趋势", 22, width=460)
    txt(555, 61, "RATING", 17)
    txt(551, 116, fmt(current_rating or values[-1]), 45)
    diff = values[-1] - values[0]
    txt(740, 117, ("+" if diff >= 0 else "") + fmt(diff), 25, color="#008769" if diff >= 0 else "#dc4265")
    for i, (k, v) in enumerate([("最高", fmt(hi)), ("最低", fmt(lo)), ("采样", str(len(points)))]):
        txt(922 + i * 112, 63, k, 18, "mm")
        txt(922 + i * 112, 117, v, 24, "mm")
    unit = 0.01 if chu else 1
    step = max(unit, math.ceil((hi - lo) / 4 / unit) * unit)
    base = math.floor(lo / step) * step if hi > lo else lo - 2 * step
    for i in range(6):
        y = 580 - i * 62
        txt(125, y, fmt(base + i * step), 17, "rm")
        d.line((144, y, 1195, y), "#becfe4", 1)
    coords = [
        (round(670 if n == 1 else 150 + i * 1040 / (n - 1)), round(580 - (v - base) * 62 / step))
        for i, v in enumerate(values)
    ]
    for i in sorted({round(j * (n - 1) / 7) for j in range(8)}):
        if points:
            txt(coords[i][0], 612, points[i].label, 16, "mm", width=110)
    if n > 1:
        area = Image.new("L", im.size)
        ImageDraw.Draw(area).polygon([(150, 580), *coords, (1190, 580)], 255)
        fog = Image.new("RGBA", im.size, "#2783ff")
        fog.putalpha(ImageChops.multiply(area, Image.linear_gradient("L").rotate(180).resize(im.size)))
        im.alpha_composite(fog)
        line = Image.new("RGBA", (2560, 1360))
        ImageDraw.Draw(line).line([(x * 2, y * 2) for x, y in coords], "#235ee5", 7, joint="curve")
        im.alpha_composite(line.resize(im.size, Image.Resampling.LANCZOS))
    for x, y in coords:
        d.ellipse((x - 5, y - 5, x + 5, y + 5), "white", "#235ee5", 3)
    badges = []
    for i in dict.fromkeys([n - 1, 0, values.index(hi)]):
        x, y = coords[i]
        x = max(193, x)
        b = y - 32
        while any(abs(x - u) < 96 and abs(b - v) < 37 for u, v in badges):
            b += 38
        badges.append((x, b))
        d.rounded_rectangle((x - 46, b - 16, x + 46, b + 16), 11, INK)
        txt(x, b, fmt(values[i]), 17, "mm", "white")
    return im
