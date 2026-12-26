"""image_to_base64 返回原始 base64（不含 base64:// 前缀）测试。"""

import base64

from PIL import Image

from astrbot_plugin_hachikei_chunimai.render.image_utils import image_to_base64


def test_returns_raw_base64_without_prefix():
    img = Image.new("RGB", (1, 1), (255, 0, 0))
    out = image_to_base64(img)
    assert not out.startswith("base64://"), f"不应带前缀，实际: {out[:20]}"
    decoded = base64.b64decode(out)
    assert len(decoded) > 0
    assert decoded[:8] == b"\x89PNG\r\n\x1a\n"


def test_card_encoding_preserves_alpha_and_jpeg_resolution():
    from io import BytesIO
    from PIL.JpegImagePlugin import get_sampling
    from astrbot_plugin_hachikei_chunimai.render.image_utils import card_to_base64

    image = Image.new("RGBA", (1200, 800), "#f4f8ff")
    with Image.open(BytesIO(base64.b64decode(card_to_base64(image)))) as sent:
        assert sent.format == "JPEG" and sent.size == image.size
        assert get_sampling(sent) == 0
    image.putpixel((0, 0), (0, 0, 0, 128))
    with Image.open(BytesIO(base64.b64decode(card_to_base64(image)))) as sent:
        assert sent.format == "PNG" and sent.tobytes() == image.tobytes()
