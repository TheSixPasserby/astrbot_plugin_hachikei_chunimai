"""CoverCache 封面缓存测试（不真正联网）。"""

import asyncio
from io import BytesIO

from PIL import Image

from astrbot_plugin_hachikei_chunimai.clients.cover import CoverCache


def _make_cache(tmp_path, fetch_ok=True):
    cache = CoverCache(tmp_path, concurrency=2, timeout=3)

    async def _fake_fetch(url):
        if fetch_ok:
            buf = BytesIO()
            Image.new("RGB", (10, 10), (255, 0, 0)).save(buf, "PNG")
            return buf.getvalue()
        return None

    cache._fetch = _fake_fetch
    return cache


def test_get_downloads_and_caches(tmp_path):
    cache = _make_cache(tmp_path)
    img = asyncio.run(cache.get(1234))
    assert img.size == (10, 10)
    assert cache.path(1234).exists()


def test_get_returns_placeholder_on_failure(tmp_path):
    cache = _make_cache(tmp_path, fetch_ok=False)
    img = asyncio.run(cache.get(9999))
    assert img.size == (200, 200)


def test_get_many_preserves_order(tmp_path):
    cache = _make_cache(tmp_path)
    ids = [100, 200, 300, 400, 500]
    imgs = asyncio.run(cache.get_many(ids))
    assert len(imgs) == 5
    for mid in ids:
        assert cache.path(mid).exists()


def test_candidate_urls_dx_fallback(tmp_path):
    cache = _make_cache(tmp_path)
    urls = cache._candidate_urls(10123)
    assert urls == [
        "https://www.diving-fish.com/covers/10123.png",
        "https://www.diving-fish.com/covers/00123.png",
        "https://www.diving-fish.com/covers/10123.jpg",
        "https://www.diving-fish.com/covers/00123.jpg",
    ]


def test_candidate_urls_std(tmp_path):
    cache = _make_cache(tmp_path)
    urls = cache._candidate_urls(834)
    assert urls == [
        "https://www.diving-fish.com/covers/00834.png",
        "https://www.diving-fish.com/covers/00834.jpg",
    ]


def test_chunithm_candidate_urls(tmp_path):
    cache = CoverCache(tmp_path, game="chunithm")
    urls = cache._candidate_urls(800)
    assert urls == ["https://assets2.lxns.net/chunithm/jacket/800.png"]


def test_corrupt_file_and_non_image_response_retry(tmp_path):
    cache = _make_cache(tmp_path)
    cache.path(42).write_bytes(b"broken")
    fetch = cache._fetch
    urls = []

    async def retry(url):
        urls.append(url)
        return b"<html>" if len(urls) == 1 else await fetch(url)

    cache._fetch = retry
    assert asyncio.run(cache.get(42)).size == (10, 10)
    assert len(urls) == 2
    assert asyncio.run(cache.get(42)).size == (10, 10)
    assert len(urls) == 2
