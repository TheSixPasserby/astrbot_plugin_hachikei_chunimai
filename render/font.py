"""统一字体加载：优先项目自带字体，其次系统常见中文字体与圆体数字字体。"""

from __future__ import annotations

from pathlib import Path

from PIL import ImageFont

_PKG_ROOT = Path(__file__).resolve().parent.parent

# 常见中文字体候选路径（跨平台）。元素为 (path, index)。依次尝试，命中即用。
_CANDIDATE_FONTS: list[tuple[str, int]] = [
    (str(_PKG_ROOT / "static/fonts/NotoSansCJK-Regular.ttc"), 0),
    (str(_PKG_ROOT / "static/fonts/NotoSansCJKsc-Regular.otf"), 0),
    (str(_PKG_ROOT / "static/fonts/NotoSansSC-Regular.ttf"), 0),
    ("static/fonts/NotoSansCJK-Regular.ttc", 0),
    ("static/fonts/NotoSansCJKsc-Regular.otf", 0),
    ("static/fonts/NotoSansSC-Regular.ttf", 0),
    # Linux（AstrBot Docker 容器常见）
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf", 0),
    ("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc", 0),
    ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", 0),
    ("/usr/share/fonts/wqy-zenhei/wqy-zenhei.ttc", 0),
    # macOS（Hiragino Sans GB W3 / STHeiti Light 简体）
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
    ("/System/Library/Fonts/STHeiti Light.ttc", 1),
    ("/Library/Fonts/Arial Unicode.ttf", 0),
    # Windows
    ("C:/Windows/Fonts/msyh.ttc", 0),
    ("C:/Windows/Fonts/msyh.ttf", 0),
    ("C:/Windows/Fonts/simhei.ttf", 0),
]

_BOLD_FONTS: list[tuple[str, int]] = [
    (str(_PKG_ROOT / "static/fonts/NotoSansCJK-Bold.ttc"), 0),
    (str(_PKG_ROOT / "static/fonts/NotoSansCJKsc-Bold.otf"), 0),
    (str(_PKG_ROOT / "static/fonts/NotoSansSC-Bold.ttf"), 0),
    ("static/fonts/NotoSansCJK-Bold.ttc", 0),
    ("static/fonts/NotoSansCJKsc-Bold.otf", 0),
    ("static/fonts/NotoSansSC-Bold.ttf", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0),
    ("/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc", 0),
    # macOS（Hiragino Sans GB W6 / STHeiti Medium 简体）
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 2),
    ("/System/Library/Fonts/STHeiti Medium.ttc", 1),
    ("C:/Windows/Fonts/msyhbd.ttc", 0),
]

# 数字与英文徽章字体（优先现代圆润几何粗体）
_NUM_BOLD_FONTS: list[tuple[str, int]] = [
    ("/AstrBot/data/plugins/astrbot_plugin_help/DouyinSansBold.otf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
    ("/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf", 0),
    ("/System/Library/Fonts/Avenir Next.ttc", 0),
    ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0),
    ("C:/Windows/Fonts/arialbd.ttf", 0),
]

_NUM_REG_FONTS: list[tuple[str, int]] = [
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
    ("/System/Library/Fonts/Avenir Next.ttc", 1),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", 0),
    ("C:/Windows/Fonts/arial.ttf", 0),
]

_cache: dict[tuple[str, int, bool], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def _load_first(candidates: list[tuple[str, int]], size: int):
    for path, index in candidates:
        if not Path(path).exists():
            continue
        try:
            return ImageFont.truetype(path, size, index=index)
        except OSError:
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return None


def get_font(size: int = 20, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """获取中文字体。找不到任何候选时回退到 Pillow 默认字体。"""
    key = ("cjk", size, bold)
    if key in _cache:
        return _cache[key]

    font = _load_first(_BOLD_FONTS if bold else _CANDIDATE_FONTS, size)
    if font is None and bold:
        font = _load_first(_CANDIDATE_FONTS, size)
    if font is None:
        font = ImageFont.load_default()

    _cache[key] = font
    return font


def get_num_font(size: int = 20, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """获取圆润粗体数字/英文徽章字体，缺失时平滑回退到 CJK 字体。"""
    key = ("num", size, bold)
    if key in _cache:
        return _cache[key]

    font = _load_first(_NUM_BOLD_FONTS if bold else _NUM_REG_FONTS, size)
    if font is None:
        font = get_font(size, bold=bold)

    _cache[key] = font
    return font
