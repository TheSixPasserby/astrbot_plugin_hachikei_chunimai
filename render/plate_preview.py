"""双游戏牌子详情与图鉴。"""

from PIL import Image, ImageDraw, ImageOps
from .canvas import ASSETS_DIR, draw_frosted_panel, place_sprite, round_clip, truncate_text
from .font import get_font
from .sprites import fit_sprite, load_game_sprite

INK = "#182d55"


def draw_plate(canvas, image, x, y, w, h):
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((x-2, y+2, x+w+2, y+h+5), 12, "#bfcee5")
    draw.rounded_rectangle((x-2, y-2, x+w+2, y+h+2), 12, "#e7effb", "#91abd2", 2)
    if image is None:
        draw.text((x+w//2, y+h//2), "暂无图像", "#54729a", get_font(18), anchor="mm")
        return
    pic = fit_sprite(image, w, h)
    canvas.alpha_composite(round_clip(pic, pic.size, 10),
                           (x+(w-pic.width)//2, y+(h-pic.height)//2))


def _label(draw, x, y, text, width, size, color=INK):
    font = get_font(size, True)
    draw.text((x, y), truncate_text(draw, text, font, width), color, font, anchor="lm")


def _panel(canvas, box, dark):
    draw_frosted_panel(canvas, box, fill=(18, 23, 58, 231) if dark else (255, 255, 255, 237),
                       outline=(121, 188, 247, 174) if dark else (255, 255, 255, 255))


def _sheet(width, height, game, title):
    dark = game == "chunithm"
    bg = load_game_sprite(ASSETS_DIR, "chu/bg_xversex_new.jpg" if dark else "mai/bg_circle.jpg")
    size = (width, height)
    canvas = ImageOps.fit(bg, size) if bg else Image.new("RGBA", size, "#15173c" if dark else "#dff5ff")
    draw = ImageDraw.Draw(canvas)
    ink, muted = ("#f6fbff", "#bbc8eb") if dark else (INK, "#4c668c")
    _panel(canvas, (22, 12, width-22, 90), dark)
    _label(draw, 42, 51, title, width-270, 31, ink)
    logo = load_game_sprite(ASSETS_DIR, ("chu" if dark else "mai") + "/logo_2027.png")
    if logo:
        place_sprite(canvas, logo, width-220, 16, 180, 70)
    else:
        draw.text((width-42, 51), "CHUNITHM" if dark else "maimai DX", ink, get_font(23, True), anchor="rm")
    return canvas, draw, ink, muted


def render_plate_card(title: str, plate_id: int, plate_img: Image.Image | None,
                      description: str, genre: str = "", *, game: str = "maimai") -> Image.Image:
    lines = []
    font = get_font(22)
    for paragraph in (description or "暂无获取条件").splitlines():
        line = ""
        for c in paragraph:
            if font.getlength(line+c) > 718:
                lines.append(line)
                line = ""
            line += c
        lines.append(line)
    h = 380 + len(lines)*34
    canvas, draw, ink, _ = _sheet(800, h, game, title)
    _panel(canvas, (22, 100, 778, h-8), game == "chunithm")
    draw_plate(canvas, plate_img, 40, 113, 720, 116)
    _label(draw, 40, 269, f"#{plate_id}    {genre}", 720, 23, "#69f2ff" if game == "chunithm" else "#275bb3")
    for i, line in enumerate(lines):
        draw.text((40, 310+i*34), line, ink, font, anchor="lm")
    draw.rounded_rectangle((40, h-59, 760, h-14), 18, INK)
    mode = "chu" if game == "chunithm" else "mai"
    draw.text((400, h-38), f"设置牌子 {mode} {plate_id}", "white", get_font(21), anchor="mm")
    return canvas


def render_plate_gallery(title: str, entries: list[tuple[int, str, str, Image.Image | None]],
                         *, game: str = "maimai") -> Image.Image:
    entries = entries[:12]
    canvas, draw, ink, muted = _sheet(1140, 115+204*((len(entries)+1)//2), game, title)
    for i, (pid, name, desc, img) in enumerate(entries):
        x, y = 24+554*(i%2), 108+204*(i//2)
        _panel(canvas, (x, y, x+537, y+188), game == "chunithm")
        draw_plate(canvas, img, x+20, y+15, 497, 80)
        _label(draw, x+20, y+124, f"#{pid}   {name}", 497, 22, ink)
        _label(draw, x+20, y+160, desc or "暂无获取条件", 497, 17, muted)
    return canvas


def render_avatar_gallery(title, entries, *, game="maimai"):
    """每行四个头像，保留缺图条目的编号与名称。"""
    entries = entries[:12]
    canvas, draw, ink, muted = _sheet(1140, 116 + 284*((len(entries)+3)//4), game, title)
    for i, (ident, name, image) in enumerate(entries):
        x, y = 24 + 277*(i%4), 106 + 284*(i//4)
        _panel(canvas, (x, y, x+261, y+268), game == "chunithm")
        draw_plate(canvas, image, x+41, y+14, 180, 180)
        _label(draw, x+16, y+218, f"#{ident}", 229, 17, muted)
        _label(draw, x+16, y+245, name, 229, 21, ink)
    return canvas


def render_plate_progress_card(
    plate_name: str, plate_id: int | None, plate_img: Image.Image | None, *,
    total_songs: int, diff_stats: list[tuple[str, int, int]],
    remaining_examples: list[str] | None = None, player_name: str = "",
) -> Image.Image:
    """绘制版牌进度，各难度依次传入名称、已完成谱面数、总谱面数。"""
    examples = (remaining_examples or [])[:5]
    bottom = 330 + 54 * len(diff_stats)
    height = bottom + (72 + 36 * len(examples) if examples else 0) + 24
    canvas, draw, ink, muted = _sheet(800, height, "maimai", f"{plate_name}进度  {player_name}")
    _panel(canvas, (22, 102, 778, bottom), False)
    draw_plate(canvas, plate_img, 40, 120, 720, 116)
    done = sum(row[1] for row in diff_stats)
    total = sum(row[2] for row in diff_stats)
    ident = f"#{plate_id}    " if plate_id is not None else ""
    _label(draw, 44, 282, f"{ident}{total_songs} 首  ·  已完成 {done}/{total} 谱面", 550, 23)
    pct = done / total if total else 0
    draw.text((754, 282), f"{pct:.1%}", "#275bb3", get_font(30, True), anchor="rm")
    colors = ("#37b56d", "#ee9b19", "#ea4761", "#9652cf", "#d489e7")
    for i, (label, completed, count) in enumerate(diff_stats):
        y = 342 + 54 * i
        _label(draw, 44, y, label, 118, 21)
        draw.rounded_rectangle((168, y-10, 604, y+10), 10, "#dce6f4")
        if count and completed:
            width = max(1, round(436 * min(1, completed / count)))
            draw.rounded_rectangle((168, y-10, 168+width, y+10), min(10, width//2), colors[i % 5])
        draw.text((754, y), f"{completed}/{count}", ink, get_font(21, True), anchor="rm")
    if examples:
        _panel(canvas, (22, bottom+12, 778, height-16), False)
        _label(draw, 44, bottom+44, "未完成谱面", 710, 22)
        for i, name in enumerate(examples):
            _label(draw, 44, bottom+82+36*i, name, 710, 20, muted)
    return canvas
