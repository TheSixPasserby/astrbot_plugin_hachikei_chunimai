"""渲染缓存：按内容 hash 缓存图片，避免重复渲染。"""

from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image

_DEFAULT_CACHE_DIR = Path(__file__).resolve().parent.parent / "static/cache"


def _cache_dir(cache_dir: Path | None = None) -> Path:
    return cache_dir if cache_dir is not None else _DEFAULT_CACHE_DIR


def content_hash(*parts: str) -> str:
    """对渲染输入做稳定 hash。"""
    h = hashlib.md5()
    for p in parts:
        h.update(p.encode("utf-8"))
    return h.hexdigest()[:16]


def cache_path(key: str, suffix: str = "png", *, cache_dir: Path | None = None) -> Path:
    return _cache_dir(cache_dir) / f"{key}.{suffix}"


def load_cached(key: str, *, cache_dir: Path | None = None) -> Image.Image | None:
    p = cache_path(key, cache_dir=cache_dir)
    if p.exists():
        try:
            with Image.open(p) as im:
                return im.convert("RGBA")
        except OSError:
            return None
    return None


def save_cache(img: Image.Image, key: str, *, cache_dir: Path | None = None) -> Path:
    d = _cache_dir(cache_dir)
    d.mkdir(parents=True, exist_ok=True)
    p = cache_path(key, cache_dir=cache_dir)
    img.save(p)
    return p
