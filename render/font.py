"""统一字体加载：优先项目自带字体，其次系统常见中文字体与圆体数字字体。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

_PKG_ROOT = Path(__file__).resolve().parent.parent

# 常见中文字体候选路径（跨平台）。元素为 (path, index)。优先使用内置圆体街机字体。
_CANDIDATE_FONTS: list[tuple[str, int]] = [
    (str(_PKG_ROOT / "static/fonts/ResourceHanRoundedCN-Medium.ttf"), 0),
    (str(_PKG_ROOT / "static/fonts/ResourceHanRoundedCN-Bold.ttf"), 0),
    (str(_PKG_ROOT / "static/fonts/NotoSansCJK-Regular.ttc"), 0),
    (str(_PKG_ROOT / "static/fonts/NotoSansCJKsc-Regular.otf"), 0),
    (str(_PKG_ROOT / "static/fonts/NotoSansSC-Regular.ttf"), 0),
    ("static/fonts/ResourceHanRoundedCN-Medium.ttf", 0),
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
    (str(_PKG_ROOT / "static/fonts/ResourceHanRoundedCN-Bold.ttf"), 0),
    (str(_PKG_ROOT / "static/fonts/NotoSansCJK-Bold.ttc"), 0),
    (str(_PKG_ROOT / "static/fonts/NotoSansCJKsc-Bold.otf"), 0),
    (str(_PKG_ROOT / "static/fonts/NotoSansSC-Bold.ttf"), 0),
    ("static/fonts/ResourceHanRoundedCN-Bold.ttf", 0),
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

# 数字与英文徽章字体（优先原版 SEGA 街机数字体 FOT-RodinNTLGPro-EB）
_NUM_BOLD_FONTS: list[tuple[str, int]] = [
    (str(_PKG_ROOT / "static/fonts/FOT-RodinNTLGPro-EB.otf"), 0),
    (str(_PKG_ROOT / "static/fonts/ResourceHanRoundedCN-Bold.ttf"), 0),
    ("static/fonts/FOT-RodinNTLGPro-EB.otf", 0),
    ("/AstrBot/data/plugins/astrbot_plugin_help/DouyinSansBold.otf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
    ("/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf", 0),
    ("/System/Library/Fonts/Avenir Next.ttc", 0),
    ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0),
    ("C:/Windows/Fonts/arialbd.ttf", 0),
]

_NUM_REG_FONTS: list[tuple[str, int]] = [
    (str(_PKG_ROOT / "static/fonts/FOT-RodinNTLGPro-EB.otf"), 0),
    (str(_PKG_ROOT / "static/fonts/ResourceHanRoundedCN-Medium.ttf"), 0),
    ("static/fonts/FOT-RodinNTLGPro-EB.otf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
    ("/System/Library/Fonts/Avenir Next.ttc", 1),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", 0),
    ("C:/Windows/Fonts/arial.ttf", 0),
]

_cache: dict[tuple[str, int, bool], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
_resolved_paths: dict[tuple[str, bool], tuple[str, int] | None] = {}


def _resolve_font_path(family: str, bold: bool, candidates: list[tuple[str, int]]) -> tuple[str, int] | None:
    key = (family, bold)
    if key in _resolved_paths:
        return _resolved_paths[key]
    for path, index in candidates:
        if not Path(path).exists():
            continue
        try:
            ImageFont.truetype(path, 16, index=index)
            _resolved_paths[key] = (path, index)
            return _resolved_paths[key]
        except OSError:
            try:
                ImageFont.truetype(path, 16)
                _resolved_paths[key] = (path, 0)
                return _resolved_paths[key]
            except OSError:
                continue
    _resolved_paths[key] = None
    return None


def _load_first(family: str, bold: bool, candidates: list[tuple[str, int]], size: int):
    resolved = _resolve_font_path(family, bold, candidates)
    if resolved is None:
        return None
    path, index = resolved
    try:
        return ImageFont.truetype(path, size, index=index)
    except OSError:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            return None


def get_font(size: int = 20, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """获取中文字体。找不到任何候选时回退到 Pillow 默认字体。"""
    key = ("cjk", size, bold)
    if key in _cache:
        return _cache[key]

    font = _load_first("cjk", bold, _BOLD_FONTS if bold else _CANDIDATE_FONTS, size)
    if font is None and bold:
        font = _load_first("cjk", False, _CANDIDATE_FONTS, size)
    if font is None:
        font = ImageFont.load_default()

    _cache[key] = font
    return font


def get_num_font(size: int = 20, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """获取圆润粗体数字/英文徽章字体，缺失时平滑回退到 CJK 字体。"""
    key = ("num", size, bold)
    if key in _cache:
        return _cache[key]

    font = _load_first("num", bold, _NUM_BOLD_FONTS if bold else _NUM_REG_FONTS, size)
    if font is None:
        font = get_font(size, bold=bold)

    _cache[key] = font
    return font

_SCORE_FONTS = [(str(_PKG_ROOT / "static/fonts/ChakraPetch-Bold.ttf"), 0)]


@lru_cache(maxsize=48)
def get_score_font(size: int):
    """英文和分数用窄身街机数字，缺少字体时沿用原有的 Rodin 回退链。"""
    return _load_first("score", True, _SCORE_FONTS, size) or get_num_font(size)


def fit_score_font(text: str, size: int, width: int):
    """保持成绩的全部有效位数，按实际字宽适配不同平台的回退字体。"""
    font = get_score_font(size)
    length = font.getlength(text)
    if length > width:
        size = max(1, int(size * width / length))
        font = get_score_font(size)
        while size > 1 and font.getlength(text) > width:
            size -= 1
            font = get_score_font(size)
    return font
