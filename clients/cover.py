"""封面缓存：只缓存歌曲封面（永久），不缓存用户 B50/B30 成绩。

复用单一 aiohttp ClientSession，并发限制用 ``asyncio.Semaphore``，
单个封面失败不影响整体，失败时返回灰色占位图。
"""

from __future__ import annotations

import asyncio
import os
import secrets
import time
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageOps

from ..core.http import BaseHTTPClient
from ..core.logging import get_logger
from ..core.utils import df_id_to_lxns

logger = get_logger(__name__)

if TYPE_CHECKING:
    from .lxns import LxnsAPI

_DEFAULT_PLACEHOLDER: Image.Image | None = None


def _placeholder(size: int = 200) -> Image.Image:
    """灰色占位图（覆盖下载失败 / 本地缺失场景）。"""
    global _DEFAULT_PLACEHOLDER
    if _DEFAULT_PLACEHOLDER is None:
        _DEFAULT_PLACEHOLDER = Image.new("RGB", (size, size), (180, 180, 180))
    return _DEFAULT_PLACEHOLDER


def _open_rgba(path: Path) -> Image.Image:
    with Image.open(path) as im:
        return im.convert("RGBA")


def _read_thumbnail(path: Path, size: tuple[int, int], revision: tuple[int, int, int]) -> Image.Image:
    """revision 只参与缓存键，原子替换曲绘后自动失效。"""
    with Image.open(path) as source:
        return ImageOps.fit(source.convert("RGBA"), size, method=Image.Resampling.LANCZOS)


class CoverCache(BaseHTTPClient):
    """封面下载 + 永久本地缓存。

    - ``game="maimai"``：DivingFish 5 位 ID 封面（``static/cover``）。
    - ``game="chunithm"``：Lxns CHUNITHM jacket（4 位 ID，``static/cover_chu``）。
    """

    def __init__(
        self,
        cover_dir: Path,
        *,
        game: str = "maimai",
        lxns: LxnsAPI | None = None,
        concurrency: int = 8,
        timeout: int = 15,
        http_proxy: str | None = None,
    ) -> None:
        super().__init__(timeout=timeout, http_proxy=http_proxy)
        self.game = game if game in ("maimai", "chunithm") else "maimai"
        self.cover_dir = Path(cover_dir)
        self.cover_dir.mkdir(parents=True, exist_ok=True)
        self._lxns = lxns
        self._semaphore = asyncio.Semaphore(max(1, concurrency))
        self._inflight: dict[int, asyncio.Task[Path]] = {}
        # 仅限公共曲绘，每个游戏最多 128 张约 100px 的小图，约 4.7 MiB。
        self._thumbnail = lru_cache(maxsize=128)(_read_thumbnail)

    def path(self, song_id: int) -> Path:
        return self.cover_dir / f"{song_id}.png"

    async def get(self, song_id: int) -> Image.Image:
        """获取封面（本地优先，缺失时下载）。失败返回占位图，绝不抛异常。"""
        p = self.path(song_id)
        refresh = False
        if p.exists():
            try:
                return await asyncio.to_thread(_open_rgba, p)
            except OSError:
                refresh = True
        try:
            await self.download(song_id, refresh=refresh)
            if p.exists():
                return await asyncio.to_thread(_open_rgba, p)
        except Exception as e:
            msg = str(e)
            level = (
                logger.debug
                if any(code in msg for code in ("701", "451"))
                else logger.warning
            )
            level(f"封面下载失败 ({song_id}): {msg}")
        return _placeholder()

    async def get_many(self, song_ids: list[int]) -> list[Image.Image]:
        """并发获取多个封面，顺序与输入一致。"""
        unique_ids = list(dict.fromkeys(song_ids))
        imgs = await asyncio.gather(*(self.get(mid) for mid in unique_ids))
        img_map = dict(zip(unique_ids, imgs))
        return [img_map[mid] for mid in song_ids]

    async def get_thumbnails(self, song_ids: list[int], *, completion: bool = False,
                             timeout: float = 4.0) -> list[Image.Image]:
        """批量准备分表曲绘。慢下载可继续填充磁盘缓存，不阻塞本次出图。"""
        size = (96, 96) if completion else (102, 94) if self.game == "chunithm" else (99, 94)

        def read(path: Path) -> Image.Image:
            st = path.stat()
            return self._thumbnail(path, size, (st.st_ino, st.st_mtime_ns, st.st_size)).copy()

        async def fetch(mid: int) -> Image.Image:
            path = self.path(mid)
            try:
                return await asyncio.to_thread(read, path)
            except OSError as exc:
                refresh = not isinstance(exc, FileNotFoundError)
            try:
                await self.download(mid, refresh=refresh)
                return await asyncio.to_thread(read, path)
            except (OSError, RuntimeError, ValueError):
                return _placeholder()

        async def bounded(mid: int) -> Image.Image:
            try:
                return await asyncio.wait_for(fetch(mid), timeout)
            except asyncio.TimeoutError:
                return _placeholder()

        unique = list(dict.fromkeys(song_ids))
        results = await asyncio.gather(*(bounded(mid) for mid in unique))
        by_id = dict(zip(unique, results))
        return [by_id[mid] for mid in song_ids]

    async def _download_once(self, song_id: int) -> Path:
        async with self._semaphore:
            p = self.path(song_id)
            for url in self._candidate_urls(song_id):
                try:
                    data = await self._fetch(url)
                except Exception:
                    continue
                if data:
                    tmp = p.with_name(f".{p.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")

                    def _atomic_write() -> None:
                        with Image.open(BytesIO(data)) as image:
                            image.load()
                        try:
                            tmp.write_bytes(data)
                            tmp.replace(p)
                        finally:
                            tmp.unlink(missing_ok=True)

                    try:
                        await asyncio.to_thread(_atomic_write)
                    except OSError:
                        continue
                    return p
            raise RuntimeError(f"封面下载失败: {song_id}")

    async def download(self, song_id: int, *, refresh: bool = False) -> Path:
        """下载封面到本地缓存（同 song_id 并发去重 + 原子落盘）。返回路径，失败抛异常。"""
        p = self.path(song_id)
        if not refresh and p.exists():
            return p
        task = self._inflight.get(song_id)
        if task is None or task.done():
            task = asyncio.create_task(self._download_once(song_id))
            self._inflight[song_id] = task

            def finished(done: asyncio.Task[Path]) -> None:
                if self._inflight.get(song_id) is done:
                    self._inflight.pop(song_id, None)
                if not done.cancelled():
                    done.exception()  # 等待方可能已取消

            task.add_done_callback(finished)
        return await asyncio.shield(task)

    async def close(self) -> None:
        tasks = list(self._inflight.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._thumbnail.cache_clear()
        await super().close()

    def _candidate_urls(self, song_id: int) -> list[str]:
        """封面 URL 候选（按 game 区分数据源，水鱼封面支持 5 位补零与 .png/.jpg 兜底）。"""
        if self.game == "chunithm":
            if self._lxns is not None:
                return [self._lxns.chu_jacket_url(song_id)]
            return [f"https://assets2.lxns.net/chunithm/jacket/{song_id}.png"]

        ids = [song_id]
        if song_id >= 10000:
            ids.append(song_id - 10000)

        urls: list[str] = []
        for ext in ("png", "jpg"):
            for cid in ids:
                urls.append(f"https://www.diving-fish.com/covers/{cid:05d}.{ext}")
        if self._lxns is not None:
            urls.append(self._lxns.mai_jacket_url(df_id_to_lxns(song_id)))
        return list(dict.fromkeys(urls))

    async def _fetch(self, url: str, *, timeout: float | None = None) -> bytes | None:
        session = await self._get_session()
        kw: dict = {"proxy": self._http_proxy}
        if timeout is not None:
            from aiohttp import ClientTimeout
            kw["timeout"] = ClientTimeout(total=timeout)
        async with session.get(url, **kw) as res:
            if res.status == 200:
                return await res.read()
            return None

    async def get_image_url(
        self,
        url: str,
        cache_key: str | None = None,
        *,
        timeout: float = 3.0,
        ttl_seconds: float = 86400.0,
    ) -> Image.Image | None:
        """获取通用远程图片（如玩家头像）并可选缓存至 ``avatars/``，超时或失败返回 None。"""
        if not url:
            return None
        cache_path: Path | None = None
        if cache_key:
            avatar_dir = self.cover_dir.parent / "avatars"
            avatar_dir.mkdir(parents=True, exist_ok=True)
            safe_key = "".join(c if c.isalnum() or c in "-_" else "_" for c in cache_key)
            cache_path = avatar_dir / f"{safe_key}.png"
            if cache_path.exists():
                try:
                    age = time.time() - cache_path.stat().st_mtime
                    if ttl_seconds <= 0 or age < ttl_seconds:
                        return await asyncio.to_thread(_open_rgba, cache_path)
                except OSError:
                    pass
        try:
            data = await self._fetch(url, timeout=timeout)
            if not data:
                return None

            def _decode_and_save() -> Image.Image:
                with Image.open(BytesIO(data)) as im:
                    rgba = im.convert("RGBA")
                if cache_path is not None:
                    tmp = cache_path.with_name(f".{cache_path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
                    try:
                        rgba.save(tmp, format="PNG")
                        tmp.replace(cache_path)
                    finally:
                        tmp.unlink(missing_ok=True)
                return rgba

            return await asyncio.to_thread(_decode_and_save)
        except Exception as e:
            logger.debug(f"头像/图片获取失败 ({url}): {e}")
            return None
