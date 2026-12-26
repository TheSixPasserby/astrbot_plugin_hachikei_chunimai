"""PIL 图像处理工具：封面路径、base64 转换、饼图、猜歌 FFT 局部裁切。"""

from __future__ import annotations

import base64
import random
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from .font import get_font


def music_picture_path(music_id: int | str, cover_dir: Path) -> Path:
    """获取歌曲封面图路径，带 DX/SD ID fallback。"""
    mid = int(music_id)
    p = cover_dir / f"{mid}.png"
    if p.exists():
        return p
    if mid > 100000:
        p2 = cover_dir / f"{mid - 100000}.png"
        if p2.exists():
            return p2
    if 1000 < mid < 10000 or 10000 < mid <= 11000:
        for alt in (mid + 10000, mid - 10000):
            p3 = cover_dir / f"{alt}.png"
            if p3.exists():
                return p3
    return cover_dir / "11000.png"


def image_to_base64(img: Image.Image, fmt: str = "PNG") -> str:
    """将 PIL 图片转为**原始** base64 字符串（不含 ``base64://`` 前缀）。

    供 ``MessageEventResult.base64_image()`` 直接使用——该方法内部会自行拼接
    ``base64://`` 前缀。若这里再带前缀会产生重复前缀 bug。
    """
    buf = BytesIO()
    # 大图采用更快的无损压缩，保留原始色彩与透明通道。
    options = {"compress_level": 3} if fmt.upper() == "PNG" and img.width * img.height >= 1_000_000 else {}
    img.save(buf, fmt, **options)
    return base64.b64encode(buf.getbuffer()).decode("ascii")


def card_to_base64(img: Image.Image) -> str:
    """大幅不透明卡片按原尺寸传输，保留彩色细字的完整色度采样。"""
    if (img.mode not in ("RGB", "RGBA") or img.width * img.height < 500_000
            or max(img.size) > 65500 or "transparency" in img.info
            or (img.mode == "RGBA" and img.getchannel("A").getextrema()[0] < 255)):
        return image_to_base64(img)
    try:
        with BytesIO() as buf:
            rgb = img if img.mode == "RGB" else img.convert("RGB")
            rgb.save(buf, "JPEG", quality=90, subsampling=0)
            return base64.b64encode(buf.getbuffer()).decode("ascii")
    except (OSError, ValueError, KeyError):
        return image_to_base64(img)


def pie_chart(
    data: dict[str, float],
    title: str = "",
    width: int = 440,
    height: int = 320,
) -> Image.Image:
    """用 Pillow 绘制成绩分布饼图（支持中文标题）。"""
    total = sum(data.values())
    if total == 0:
        return Image.new("RGB", (width, height), (255, 255, 255))

    colors = [
        (66, 133, 244), (234, 67, 53), (251, 188, 4), (52, 168, 83),
        (156, 39, 176), (255, 87, 34), (0, 188, 212), (139, 195, 74),
        (255, 152, 0), (121, 85, 72), (158, 158, 158), (96, 125, 139),
    ]

    im = Image.new("RGBA", (width, height), (255, 255, 255, 255))
    draw = ImageDraw.Draw(im)

    cx, cy = width // 3, height // 2 + 8
    radius = min(cx, cy - 16) - 18
    start_angle = 0.0

    for i, (_, value) in enumerate(data.items()):
        sweep = 360 * value / total
        color = colors[i % len(colors)]
        draw.pieslice(
            [cx - radius, cy - radius, cx + radius, cy + radius],
            start=start_angle,
            end=start_angle + sweep,
            fill=color,
            outline=(255, 255, 255),
        )
        start_angle += sweep

    legend_x = width * 2 // 3
    legend_y = 32
    font = get_font(13)
    for i, (label, value) in enumerate(data.items()):
        color = colors[i % len(colors)]
        y = legend_y + i * 20
        if y + 16 > height:
            break
        draw.rectangle([legend_x, y, legend_x + 13, y + 13], fill=color)
        pct = f"{value / total * 100:.1f}%"
        draw.text((legend_x + 18, y - 1), f"{label} ({pct})", fill=(33, 33, 33), font=font)

    if title:
        title_font = get_font(15, bold=True)
        draw.text((12, 8), title, fill=(33, 33, 33), font=title_font)

    return im


def crop_cover_fft(cover_path: Path) -> Image.Image:
    """按频谱能量加权随机裁切封面局部（用于猜歌/猜曲绘，同步 CPU 操作，应在线程中调用）。"""
    import numpy as np

    with Image.open(cover_path) as raw:
        im = raw.convert("RGB")

    w, h = im.size
    gray = np.array(im.convert("L"))
    freq = np.fft.fft2(gray)
    magnitude = np.abs(np.fft.fftshift(freq))
    max_mag = float(magnitude.max()) or 1.0
    weights = (magnitude / max_mag) ** 2

    scale = random.uniform(0.15, 0.4)
    w2 = max(16, int(w * scale))
    h2 = max(16, int(h * scale))
    top_p = min(1.3 - scale ** 0.4, 0.95) * 100
    window = weights[: max(1, h - h2 + 1), : max(1, w - w2 + 1)]
    flat = window.flatten()
    threshold = np.percentile(flat, top_p)
    valid = np.where(flat >= threshold)[0]
    if len(valid) == 0 or float(flat[valid].sum()) <= 0:
        x = random.randint(0, max(0, w - w2))
        y = random.randint(0, max(0, h - h2))
    else:
        probs = flat[valid] / flat[valid].sum()
        idx = int(np.random.choice(valid, p=probs))
        y, x = divmod(idx, window.shape[1])

    return im.crop((x, y, min(w, x + w2), min(h, y + h2)))
