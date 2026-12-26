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


def test_thumbnail_isolation_replacement_and_cleanup(tmp_path):
    async def check():
        cache = _make_cache(tmp_path)
        path = cache.path(1)
        Image.new("RGB", (512, 512), "blue").save(path)
        first, = await cache.get_thumbnails([1])
        assert first.size == (99, 94)
        first.close()
        second, = await cache.get_thumbnails([1])
        assert second.getpixel((0, 0)) == (0, 0, 255, 255)
        assert cache._thumbnail.cache_info().hits == 1
        replacement = tmp_path / "new.png"
        Image.new("RGB", (512, 512), "red").save(replacement)
        replacement.replace(path)
        third, = await cache.get_thumbnails([1])
        assert third.getpixel((0, 0)) == (255, 0, 0, 255)
        assert (await cache.get_thumbnails([1], completion=True))[0].size == (96, 96)
        assert (await cache.get(1)).size == (512, 512)
        await cache.close()
        assert cache._thumbnail.cache_info().currsize == 0

    asyncio.run(check())


def test_slow_thumbnail_preserves_ready_images_and_shared_download(tmp_path):
    async def check():
        cache = CoverCache(tmp_path, game="chunithm")
        release = asyncio.Event()
        Image.new("RGB", (128, 128), "green").save(cache.path(2))

        async def delayed(mid):
            await release.wait()
            Image.new("RGB", (128, 128), "blue").save(cache.path(mid))
            return cache.path(mid)

        cache._download_once = delayed
        a, b, c = await cache.get_thumbnails([1, 2, 2], timeout=0.15)
        assert a.size == (200, 200) and b.size == c.size == (102, 94)
        assert not cache._inflight[1].cancelled()
        release.set()
        await cache.download(1)
        assert (await cache.get_thumbnails([1]))[0].size == (102, 94)
        await cache.close()

    asyncio.run(check())
