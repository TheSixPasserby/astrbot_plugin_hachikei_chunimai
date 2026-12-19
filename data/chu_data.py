"""CHUNITHM 数据管理：歌曲数据加载、查询、定数表缓存、Rating 计算。"""

from __future__ import annotations

import asyncio
import secrets
from pathlib import Path
from typing import TYPE_CHECKING

from ..clients.lxns import full_song_list
from ..core.logging import get_logger
from ..core.storage import async_read_json, async_write_json
from .unified import (
    CHU_CHAIN_LABELS,
    CHU_CLEAR_LABELS,
    CHU_DIFF_LABELS,
    CHU_FC_LABELS,
    CHU_RANK_THRESHOLDS,
    chu_rank_label,
    chu_rating,
)

if TYPE_CHECKING:
    from ..clients.lxns import LxnsAPI

logger = get_logger(__name__)

# --- CHUNITHM 常量 ---

CHU_LEVEL_LIST = [
    "1", "2", "3", "4", "5", "6", "7", "7+", "8", "8+",
    "9", "9+", "10", "10+", "11", "11+", "12", "12+", "13", "13+",
    "14", "14+", "15",
]

CHU_DIFF_INDEX = {label: i for i, label in enumerate(CHU_DIFF_LABELS)}


class ChuSong:
    """CHUNITHM 歌曲数据。"""

    __slots__ = ("id", "title", "artist", "genre", "bpm", "version", "difficulties", "disabled")

    def __init__(self, data: dict) -> None:
        self.id: int = int(data.get("id", 0))
        self.title: str = data.get("title", "")
        self.artist: str = data.get("artist", "")
        self.genre: str = data.get("genre", "")
        self.bpm: int = data.get("bpm", 0)
        self.version: int | str = data.get("version", 0)
        self.disabled: bool = data.get("disabled", False)
        self.difficulties: list[dict] = data.get("difficulties") or []

    def get_level(self, idx: int) -> str | None:
        for d in self.difficulties:
            if d.get("difficulty") == idx:
                return d.get("level")
        return None

    def get_level_value(self, idx: int) -> float | None:
        for d in self.difficulties:
            if d.get("difficulty") == idx:
                return d.get("level_value")
        return None


class ChuDataManager:
    """CHUNITHM 数据管理器。"""

    def __init__(self, lxns: LxnsAPI, data_dir: Path) -> None:
        self.lxns = lxns
        self._dir = data_dir / "chunithm"
        self._dir.mkdir(parents=True, exist_ok=True)
        self.songs: dict[int, ChuSong] = {}
        self.aliases: dict[int, list[str]] = {}
        self._ds_cache: dict[tuple[int, int], float] = {}

    @property
    def cover_dir(self) -> Path:
        """CHUNITHM 封面缓存目录。"""
        return self._dir / "cover_chu"

    async def load_songs(self) -> None:
        """从 Lxns 加载歌曲数据（带本地缓存兜底）。"""
        data = None
        try:
            raw_data = await full_song_list(self.lxns.chu_song_list)
            await async_write_json(self._dir / "songs.json", raw_data)
            data = raw_data
        except Exception as e:
            logger.warning(f"从 Lxns 获取 CHUNITHM 歌曲失败 ({e})，尝试本地缓存")
            data = await async_read_json(self._dir / "songs.json", default=None)

        if not data:
            logger.error("无 CHUNITHM 歌曲数据缓存可加载。")
            return

        song_list = data.get("data", data.get("songs", [])) if isinstance(data, dict) else data

        songs = {}
        ds_map: dict[tuple[int, int], float] = {}
        versions = (
            {
                v["version"]: v["title"]
                for v in (data.get("versions") or [])
                if isinstance(v, dict) and "version" in v and "title" in v
            }
            if isinstance(data, dict)
            else {}
        )
        for s in song_list:
            song = ChuSong(s)
            song.version = versions.get(song.version, song.version)
            songs[song.id] = song
            for diff in song.difficulties:
                d_idx = diff.get("difficulty")
                lv = diff.get("level_value")
                if d_idx is not None and lv is not None:
                    ds_map[(song.id, int(d_idx))] = float(lv)
        self.songs = songs
        self._ds_cache = ds_map
        logger.info(f"CHUNITHM: 加载了 {len(self.songs)} 首歌曲")

    async def load_aliases(self) -> None:
        """从 Lxns 加载别名数据（带本地缓存兜底）。"""
        data = None
        try:
            raw_data = await self.lxns.chu_alias_list()
            await async_write_json(self._dir / "aliases.json", raw_data)
            data = raw_data
            logger.info("从落雪获取 CHUNITHM 别名成功")
        except Exception as e:
            logger.warning(f"从落雪获取 CHUNITHM 别名失败: {e}，尝试本地缓存")
            data = await async_read_json(self._dir / "aliases.json", default=None)

        if not data:
            return

        alias_list = data.get("data", data.get("aliases", [])) if isinstance(data, dict) else data

        self.aliases = {}
        for a in alias_list:
            song_id = int(a.get("song_id", a.get("id", 0)))
            if song_id:
                self.aliases[song_id] = a.get("aliases", [])
        logger.info(f"CHUNITHM: 加载了 {len(self.aliases)} 条别名")

    async def load_all(self) -> None:
        await asyncio.gather(self.load_songs(), self.load_aliases())

    def get_ds_map(self) -> dict[tuple[int, int], float]:
        """返回已加载的 CHUNITHM 定数查找表 ``{(song_id, diff_idx): level_value}``。"""
        if not self._ds_cache and self.songs:
            ds_map: dict[tuple[int, int], float] = {}
            for song in self.songs.values():
                for diff in song.difficulties:
                    d_idx = diff.get("difficulty")
                    lv = diff.get("level_value")
                    if d_idx is not None and lv is not None:
                        ds_map[(song.id, int(d_idx))] = float(lv)
            self._ds_cache = ds_map
        return self._ds_cache

    def find_by_keyword(self, keyword: str) -> list[ChuSong]:
        """按关键词搜索歌曲（标题、曲师、别名），按 ID 去重。"""
        kw = keyword.lower()
        results: dict[int, ChuSong] = {}

        for song in self.songs.values():
            if kw in song.title.lower() or kw in song.artist.lower():
                results[song.id] = song

        for sid, aliases in self.aliases.items():
            if sid in results:
                continue
            if any(kw in a.lower() for a in aliases):
                song = self.songs.get(sid)
                if song:
                    results[song.id] = song

        return list(results.values())

    def find_by_id(self, song_id: int | str) -> ChuSong | None:
        try:
            return self.songs.get(int(song_id))
        except (ValueError, TypeError):
            return None

    def resolve_song(self, query: str) -> ChuSong | None:
        """按 ID 或关键词查找单首 CHUNITHM 歌曲。"""
        song = self.find_by_id(query)
        if song:
            return song
        results = self.find_by_keyword(query)
        return results[0] if results else None

    def random_song(self, level: str | None = None) -> ChuSong | None:
        candidates = [s for s in self.songs.values() if not s.disabled]
        if level:
            candidates = [s for s in candidates if any(d.get("level") == level for d in s.difficulties)]
        return secrets.choice(candidates) if candidates else None

    def get_aliases(self, song_id: int) -> list[str]:
        return self.aliases.get(song_id, [])
