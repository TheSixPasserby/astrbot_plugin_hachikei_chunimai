"""双栏游戏主题帮助图。"""

from PIL import Image, ImageDraw

from .canvas import ASSETS_DIR, build_layered_background, draw_frosted_panel, place_sprite, truncate_text
from .font import get_font
from .sprites import load_game_sprite

_ASSETS_DIR = ASSETS_DIR
clear_cache = load_game_sprite.cache_clear


def render_help(sections: dict, current_game: str = "maimai", group_game: str | None = None,
                width: int = 1360) -> Image.Image:
    dark = current_game == "chunithm"
    w = 1360
    row_h = 36
    # 先将较高的卡片分给较短列，再按帮助文本中的顺序排版。
    groups = list(sections.values())
    heights = [106 + row_h * len(section["commands"]) for section in groups]
    loads = [0, 0]
    sides = {}
    for i in sorted(range(len(groups)), key=heights.__getitem__, reverse=True):
        side = loads.index(min(loads))
        sides[i] = side
        loads[side] += heights[i] + 20
    columns = [286, 286]
    cards = []
    for index, section in enumerate(groups):
        col = sides[index]
        height = heights[index]
        cards.append((32 + col * 658, columns[col], height, index, section))
        columns[col] += height + 20
    h = max(columns) + 88
    bg = "chu/bg_xversex_recents.jpg" if dark else "mai/bg_circle.jpg"
    image = build_layered_background(
        w, h, raw_bg=load_game_sprite(_ASSETS_DIR, bg), raw_banner=None,
        fallback_stops=[(14, 24, 70), (42, 86, 140)] if dark else [(255, 212, 238), (226, 240, 255)],
        veil_rgba=(12, 22, 66, 145) if dark else (255, 248, 255, 122),
    )
    draw = ImageDraw.Draw(image)
    ink, muted, line, cmd = (("#f6f8ff", "#b9c9ec", "#34456c", "#89ebff") if dark else
                             ("#172d50", "#4a627e", "#dbe7f1", "#125f99"))
    colors = ("#64ddff", "#f9ce72", "#c9adff", "#8ceacc", "#ffa6ce") if dark else (
        "#0076ac", "#ab5716", "#6a4ab6", "#007967", "#b93976")

    def panel(box):
        draw_frosted_panel(image, box, radius=23,
                           fill=(13, 24, 57, 232) if dark else (255, 255, 255, 234),
                           outline=(143, 191, 255, 140) if dark else (255, 255, 255, 255))

    def label(x, y, text, size, color, bold=False, limit=None):
        font = get_font(size, bold=bold)
        if limit:
            while size > 14 and draw.textlength(text, font) > limit:
                size -= 1
                font = get_font(size, bold=bold)
            text = truncate_text(draw, text, font, limit)
        draw.text((x, y), text, color, font, anchor="lm")

    panel((32, 28, w-32, 264))
    label(66, 75, "maimai DX & CHUNITHM 综合助手", 42, ink, True)
    for i, (title, game) in enumerate([("当前游戏", current_game), ("群默认", group_game)]):
        if game:
            x = 66 + 286*i
            draw.rounded_rectangle((x, 110, x+270, 148), 19, fill=colors[i])
            label(x+19, 129, title + "   " + ("maimai DX" if game == "maimai" else "CHUNITHM"),
                  20, "#112042" if dark else "white", True)
    for i, hint in enumerate(("首次使用请发送「绑定账号」查看绑定指引。",
                              "发送「scorelist」查看筛选条件，试试「随心配 东方 14」。",
                              "发送「同步数据 水鱼」或「同步数据 落雪」，再发送街机二维码。")):
        label(68, 176 + 29*i, f"0{i+1}", 18, cmd, True)
        label(112, 176 + 29*i, hint, 20, muted)
    logo = load_game_sprite(_ASSETS_DIR, ("chu" if dark else "mai") + "/logo_2027.png")
    place_sprite(image, logo, 916, 48, 376, 190)

    for x, y, height, index, section in cards:
        panel((x, y, x+638, y+height))
        accent = colors[index % len(colors)]
        draw.rounded_rectangle((x+22, y+17, x+29, y+46), 4, fill=accent)
        label(x+43, y+31, section["title"], 27, accent, True, 500)
        label(x+575, y+31, f"{index+1:02}", 23, accent, True)
        offsets = (23, 277, 428)
        limits = (242, 139, 194)
        for pos, title in zip(offsets, ("命令", "别名", "说明")):
            label(x+pos, y+72, title, 18, muted, True)
        for j, entry in enumerate(section["commands"]):
            top = y+90+j*row_h
            draw.line((x+22, top, x+616, top), fill=line)
            for k, key in enumerate(("cmd", "alias", "desc")):
                label(x+offsets[k], top+18, entry.get(key) or "—", 19,
                      (cmd, muted, ink)[k], k == 0, limits[k])
    panel((32, h-86, w-32, h-26))
    label(62, h-56, "参数说明    < > 必填     [ ] 可选     ·     输入时省略括号", 20, muted)
    label(1040, h-56, "管理命令请发送「ahelp」", 20, cmd, True)
    return image if width == w else image.resize((width, round(h*width/w)), Image.Resampling.LANCZOS)
