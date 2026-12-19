"""maimai 歌曲数据管理：加载、O(1) 索引查询、别名管理、猜歌状态与任务生命周期。"""

from __future__ import annotations

import asyncio
import math
import secrets
from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..clients.lxns import full_song_list
from ..core.logging import get_logger
from ..core.models import Alias, GuessData, Music, RaMusic, Stats
from ..core.storage import async_read_json, async_write_json
from ..core.utils import DIFF_INDEX_TO_LABEL, DIFF_LABEL_TO_INDEX, lxns_id_to_df, secure_choice

if TYPE_CHECKING:
    from ..clients.divingfish import MaimaiAPI
    from ..clients.lxns import LxnsAPI

logger = get_logger(__name__)

# --- 常量 ---

LEVEL_LIST = [
    "1", "2", "3", "4", "5", "6", "7", "7+", "8", "8+",
    "9", "9+", "10", "10+", "11", "11+", "12", "12+", "13", "13+", "14", "14+", "15",
]

achievements_list = [
    (100.5, "SSS+"), (100.0, "SSS"), (99.5, "SS+"), (99.0, "SS"),
    (98.0, "S+"), (97.0, "S"), (94.0, "AAA"), (90.0, "AA"),
    (80.0, "A"), (75.0, "BBB"), (70.0, "BB"), (60.0, "B"), (50.0, "C"), (0.0, "D"),
]


def achievements_label(achievements: float) -> str:
    for threshold, label in achievements_list:
        if achievements >= threshold:
            return label
    return "D"


# --- 索引列表 ---

def maimai_constants(data: dict) -> dict[tuple[int, int], float]:
    """使用水鱼 ID 区分同曲的标准谱与 DX 谱。"""
    result = {}
    for song in data.get("songs") or []:
        for kind in ("standard", "dx"):
            sid = lxns_id_to_df(int(song["id"]), kind)
            for diff in (song.get("difficulties") or {}).get(kind) or []:
                if diff.get("level_value") is not None and diff.get("difficulty") is not None:
                    result[sid, int(diff["difficulty"])] = float(diff["level_value"])
    return result


class MusicList(list):
    """歌曲列表，维护按 ID/标题的 O(1) 索引。"""

    def __init__(self, items: list[Music] | tuple[Music, ...] = ()) -> None:
        super().__init__(items)
        self._id_index: dict[str, Music] = {}
        self._title_index: dict[str, Music] = {}
        self._indexed_len: int = 0
        self._rebuild_index()

    def _rebuild_index(self) -> None:
        self._id_index.clear()
        self._title_index.clear()
        for m in self:
            self._index_item(m)
        self._indexed_len = len(self)

    def _index_item(self, m: Music) -> None:
        self._id_index.setdefault(str(m.id), m)
        self._title_index.setdefault(m.title, m)

    def append(self, item: Music) -> None:
        super().append(item)
        self._index_item(item)
        self._indexed_len = len(self)

    def extend(self, items) -> None:
        super().extend(items)
        self._rebuild_index()

    def clear(self) -> None:
        super().clear()
        self._id_index.clear()
        self._title_index.clear()
        self._indexed_len = 0

    def by_id(self, music_id: int | str) -> Music | None:
        key = str(music_id).strip()
        if not key:
            return None
        if self._indexed_len != len(self):
            self._rebuild_index()
        return self._id_index.get(key)

    def by_title(self, title: str) -> Music | None:
        if self._indexed_len != len(self):
            self._rebuild_index()
        return self._title_index.get(title)


class AliasList(list):
    """别名列表，支持 O(1) 按 ID 查询（对非数字输入安全）。"""

    def __init__(self, items: list[Alias] | tuple[Alias, ...] = ()) -> None:
        super().__init__(items)
        self._by_id: dict[int, list[Alias]] = defaultdict(list)
        self._rebuild_index()

    def _rebuild_index(self) -> None:
        self._by_id.clear()
        for a in self:
            self._by_id[int(a.SongID)].append(a)

    def append(self, item: Alias) -> None:
        super().append(item)
        self._by_id[int(item.SongID)].append(item)

    def extend(self, items) -> None:
        super().extend(items)
        self._rebuild_index()

    def clear(self) -> None:
        super().clear()
        self._by_id.clear()

    def by_id(self, music_id: int | str) -> list[Alias]:
        try:
            mid = int(music_id)
        except (ValueError, TypeError):
            return []
        return list(self._by_id.get(mid, ()))

    def by_alias(self, alias_name: str) -> list[Alias]:
        return [a for a in self if alias_name in a.Alias]


# --- 辅助函数 ---

def cross(
    checker: list[str] | list[float],
    elem: str | float | list[str] | list[float] | tuple[float, float] | None,
    diff: list[int],
) -> tuple[bool, list[int]]:
    ret = False
    diff_ret = []
    if not elem or elem is Ellipsis:
        return True, diff
    indices = range(len(checker)) if diff is Ellipsis else diff
    if isinstance(elem, list):
        for j in indices:
            if j < len(checker) and checker[j] in elem:
                diff_ret.append(j)
                ret = True
    elif isinstance(elem, tuple):
        for j in indices:
            if j < len(checker) and elem[0] <= checker[j] <= elem[1]:
                diff_ret.append(j)
                ret = True
    else:
        for j in indices:
            if j < len(checker) and checker[j] == elem:
                diff_ret.append(j)
                ret = True
    return ret, diff_ret


def in_or_equal(checker: Any, elem: Any) -> bool:
    if elem is Ellipsis:
        return True
    if isinstance(elem, list):
        return checker in elem
    if isinstance(elem, tuple):
        return elem[0] <= checker <= elem[1]
    return checker == elem


def music_by_plan(music_list: MusicList, level: str) -> dict[str, dict]:
    lv: dict = defaultdict(dict)

    def create_ra_music(music: Music, index: int) -> RaMusic:
        return RaMusic(
            id=music.id, ds=music.ds[index],
            lv=str(index), lvp=music.level[index], type=music.type,
        )

    for music in music_list:
        if level not in music.level or int(music.id) >= 100000:
            continue
        if music.level.count(level) > 1:
            lv[music.id] = {
                i: create_ra_music(music, i)
                for i, _lv in enumerate(music.level) if _lv == level
            }
        else:
            index = music.level.index(level)
            lv[music.id] = create_ra_music(music, index)
    return dict(lv)


def music_by_level_list(music_list: MusicList) -> dict[str, dict[str, list[RaMusic]]]:
    def level_range(lv: str) -> range:
        if lv == "15":
            return range(1)
        if lv.endswith("+"):
            return range(9, 5, -1)
        return range(9, -1, -1) if int(lv) <= 5 else range(5, -1, -1)

    level_data = {
        lv: {f"{lv.rstrip('+')}.{i}": [] for i in level_range(lv)}
        for lv in LEVEL_LIST
    }
    for music in music_list:
        if int(music.id) >= 100000:
            continue
        for index, ds in enumerate(music.ds):
            if ds < 7:
                continue
            ra = RaMusic(
                id=music.id, ds=ds, lv=str(index),
                lvp=music.level[index], type=music.type,
            )
            level_data[music.level[index]][str(ds)].append(ra)
    return level_data


# --- 猜歌状态管理 ---

class GuessManager:
    """管理猜歌游戏状态及对应后台定时器任务，防多轮并发串线。"""

    def __init__(self) -> None:
        self.active: dict[str, GuessData] = {}
        self._tasks: dict[str, asyncio.Task] = {}

    def is_active(self, group_id: str) -> bool:
        return group_id in self.active

    def is_round_active(self, group_id: str, round_id: str) -> bool:
        data = self.active.get(group_id)
        return data is not None and data.round_id == round_id

    def get(self, group_id: str) -> GuessData | None:
        return self.active.get(group_id)

    def set(self, group_id: str, data: GuessData) -> str:
        """开启新猜歌轮次，自动取消该群旧轮次后台任务并返回 round_id。"""
        self._cancel_task(group_id)
        if not data.round_id:
            data.round_id = secrets.token_hex(8)
        self.active[group_id] = data
        return data.round_id

    def attach_task(self, group_id: str, task: asyncio.Task) -> None:
        """绑定当前群的猜歌后台任务（提示/超时自动结束）。"""
        self._cancel_task(group_id)
        self._tasks[group_id] = task

    def _cancel_task(self, group_id: str) -> None:
        task = self._tasks.pop(group_id, None)
        if task is not None and not task.done():
            task.cancel()

    def end(self, group_id: str) -> None:
        self.active.pop(group_id, None)
        self._cancel_task(group_id)

    def cancel_all(self) -> None:
        """插件卸载时取消所有活跃猜歌任务。"""
        self.active.clear()
        for task in self._tasks.values():
            if not task.done():
                task.cancel()
        self._tasks.clear()


# --- 数据管理器 ---

class MusicDataManager:
    """集中管理 maimai 歌曲、别名、猜歌数据及本地缓存。"""

    def __init__(self, api: MaimaiAPI, data_dir: Path) -> None:
        self.api = api
        self._lxns: LxnsAPI | None = None
        self._alias_source: str = "yuzuchan"  # yuzuchan | lxns
        self._data_dir = data_dir
        self._static_dir = data_dir / "static"
        self._static_dir.mkdir(parents=True, exist_ok=True)

        self.music_list: MusicList = MusicList()
        self.chart_stats: dict = {}
        self.alias_list: AliasList = AliasList()
        self.plate_data: dict[str, list[int]] = {}
        self.level_data: dict[str, dict[str, list[RaMusic]]] = {}
        self.guess_data: list[Music] = []
        self.guess_manager = GuessManager()
        self._lxns_ds_cache: dict[tuple[int, int], float] = {}
        self._alias_lock = asyncio.Lock()

    @property
    def cover_dir(self) -> Path:
        """封面缓存目录。"""
        return self._static_dir / "cover"

    @property
    def lxns(self) -> LxnsAPI | None:
        """关联的 LxnsAPI（可能为 None）。"""
        return self._lxns

    @property
    def data_dir(self) -> Path:
        """插件数据目录。"""
        return self._data_dir

    async def _read_json(self, filename: str) -> Any:
        return await async_read_json(self._static_dir / filename, default=None)

    async def _write_json(self, filename: str, data: Any) -> None:
        await async_write_json(self._static_dir / filename, data)

    async def load_music_data(self) -> None:
        """加载歌曲数据和谱面统计。"""
        try:
            music_data = await self.api.music_data()
            await self._write_json("music_data.json", music_data)
        except Exception:
            logger.warning("从 API 获取歌曲数据失败，尝试本地缓存")
            music_data = await self._read_json("music_data.json")
            if music_data is None:
                logger.error("无本地歌曲数据缓存，请手动下载 music_data.json")
                return

        try:
            self.chart_stats = await self.api.chart_stats()
            await self._write_json("music_chart.json", self.chart_stats)
        except Exception:
            logger.warning("从 API 获取谱面统计失败，尝试本地缓存")
            self.chart_stats = await self._read_json("music_chart.json") or {}

        charts = self.chart_stats.get("charts", {})
        songs = MusicList()
        for m in music_data:
            stats_raw = charts.get(m["id"])
            stats = None
            if stats_raw:
                stats = (
                    [Stats.model_validate(s) if s and s != {} else None for s in stats_raw]
                    if isinstance(stats_raw, list) and {} in stats_raw
                    else stats_raw
                )
            songs.append(Music(stats=stats, **m))

        self.level_data = music_by_level_list(songs)
        self.music_list = songs
        # 重建 Lxns ID 映射的本地定数表兜底
        self._lxns_ds_cache = self._build_local_lxns_ds_map()
        logger.info(f"加载了 {len(self.music_list)} 首歌曲")

    def configure_alias(self, source: str = "yuzuchan", lxns: LxnsAPI | None = None) -> None:
        """设置别名数据源。"""
        self._alias_source = source
        self._lxns = lxns

    async def load_alias_data(self) -> None:
        """加载别名数据，并合并本地自定义别名。"""
        local_alias = await self._read_json("local_alias.json") or {}

        raw_alias: list = []
        if self._alias_source == "lxns" and self._lxns:
            try:
                data = await self._lxns.mai_alias_list()
                for entry in data.get("aliases", []):
                    lxns_id = int(entry.get("song_id", 0))
                    aliases = entry.get("aliases", [])
                    candidate_ids = [lxns_id]
                    if lxns_id < 10000:
                        candidate_ids.append(lxns_id + 10000)
                    matched = False
                    for df_id in candidate_ids:
                        music = self.music_list.by_id(str(df_id))
                        if music:
                            raw_alias.append({"SongID": df_id, "Name": music.title, "Alias": list(aliases)})
                            matched = True
                    if not matched and lxns_id:
                        raw_alias.append({"SongID": lxns_id, "Name": "", "Alias": list(aliases)})
                await self._write_json("music_alias.json", raw_alias)
                logger.info(f"从落雪获取舞萌别名成功: {len(raw_alias)} 条")
            except Exception as e:
                logger.warning(f"从落雪获取舞萌别名失败: {e}，尝试本地缓存")
                raw_alias = await self._read_json("music_alias.json") or []
        else:
            try:
                raw_alias = await self.api.get_alias()
                await self._write_json("music_alias.json", raw_alias)
            except Exception:
                logger.warning("从柚子获取别名失败，尝试本地缓存")
                raw_alias = await self._read_json("music_alias.json") or []

        self.alias_list = AliasList()
        seen_ids: set[str] = set()
        for a in raw_alias:
            if not self.music_list.by_id(a["SongID"]):
                continue
            song_id_str = str(a["SongID"])
            seen_ids.add(song_id_str)
            aliases = list(a.get("Alias", []))
            if song_id_str in local_alias:
                existing_lower = {al.lower() for al in aliases}
                for loc in local_alias[song_id_str]:
                    if loc.lower() not in existing_lower:
                        aliases.append(loc)
                        existing_lower.add(loc.lower())
            self.alias_list.append(Alias(SongID=a["SongID"], Name=a.get("Name", ""), Alias=aliases))

        # 补充只有本地别名、远端列表尚无条目的歌曲
        for song_id_str, locs in local_alias.items():
            if song_id_str not in seen_ids and locs:
                music = self.music_list.by_id(song_id_str)
                if music:
                    self.alias_list.append(Alias(SongID=int(music.id), Name=music.title, Alias=list(locs)))

        logger.info(f"加载了 {len(self.alias_list)} 条别名")

    async def add_local_alias(self, music: Music, alias_name: str) -> bool:
        """添加本地别名并持久化（持锁保护读-改-写）。返回 True 表示新增成功，False 表示已存在。"""
        alias_norm = alias_name.strip().lower()
        async with self._alias_lock:
            local_alias = await self._read_json("local_alias.json") or {}
            song_id_str = str(music.id)
            entries = local_alias.setdefault(song_id_str, [])
            if alias_norm in (a.lower() for a in entries):
                return False

            entries.append(alias_norm)
            await self._write_json("local_alias.json", local_alias)

            existing = self.alias_list.by_id(music.id)
            if existing:
                if alias_norm not in (a.lower() for a in existing[0].Alias):
                    existing[0].Alias.append(alias_norm)
            else:
                self.alias_list.append(Alias(SongID=int(music.id), Name=music.title, Alias=[alias_norm]))
            return True

    async def load_plate_data(self) -> None:
        """加载牌子数据。"""
        try:
            self.plate_data = await self.api.get_plate_json()
        except Exception:
            logger.warning("获取牌子数据失败")

    def _build_local_lxns_ds_map(self) -> dict[tuple[int, int], float]:
        ds_map: dict[tuple[int, int], float] = {}
        for m in self.music_list:
            song_id = int(m.id)
            for i, d in enumerate(m.ds):
                ds_map.setdefault((song_id, i), d)
        return ds_map

    async def refresh_lxns_ds_map(self) -> dict[tuple[int, int], float]:
        """从落雪拉取权威 maimai 定数表并缓存到本地字典，失败时保留/回退本地定数。"""
        ds_map = self._build_local_lxns_ds_map()
        if self._lxns:
            try:
                song_data = await full_song_list(self._lxns.mai_song_list)
                remote = maimai_constants(song_data)
                remote.update({k: v for k, v in ds_map.items() if k not in remote})
                self._lxns_ds_cache = remote
                logger.info(f"落雪 maimai 定数缓存已更新: {len(self._lxns_ds_cache)} 条")
                return self._lxns_ds_cache
            except Exception as e:
                logger.warning(f"落雪 maimai 定数加载失败，将使用本地兜底: {e}")
        self._lxns_ds_cache = ds_map
        return self._lxns_ds_cache

    async def get_lxns_ds_map(self) -> dict[tuple[int, int], float]:
        """获取缓存的落雪 maimai 定数查找表；未初始化时懒加载一次。"""
        if not self._lxns_ds_cache:
            await self.refresh_lxns_ds_map()
        return self._lxns_ds_cache

    async def load_all(self) -> None:
        """加载所有数据（基础曲库就绪后并发拉取别名、牌子与落雪定数）。"""
        await self.load_music_data()
        await asyncio.gather(
            self.load_alias_data(),
            self.load_plate_data(),
            self.refresh_lxns_ds_map(),
        )
        self._init_guess_data()

    def _init_guess_data(self) -> None:
        """初始化猜歌数据（播放次数 > 10000 的热门歌曲）。"""
        hot_ids: set[str] = set()
        for music in self.music_list:
            if music.stats:
                total = sum(s.cnt for s in music.stats if s and s.cnt)
                if total > 10000:
                    hot_ids.add(music.id)
        self.guess_data = [m for m in self.music_list if m.id in hot_ids]
        logger.info(f"猜歌数据：{len(self.guess_data)} 首热门歌曲")

    def find_music_by_keyword(self, keyword: str) -> MusicList:
        """按关键词搜索歌曲（标题、别名），O(1) 去重。"""
        result = MusicList()
        seen_ids: set[str] = set()
        keyword_lower = keyword.lower()

        for m in self.music_list:
            if keyword_lower in m.title.lower():
                result.append(m)
                seen_ids.add(m.id)

        for a in self.alias_list:
            if any(keyword_lower in al.lower() for al in a.Alias):
                music = self.music_list.by_id(a.SongID)
                if music and music.id not in seen_ids:
                    result.append(music)
                    seen_ids.add(music.id)

        return result

    def find_music_by_alias(self, alias_name: str) -> MusicList:
        """按别名精确匹配歌曲。"""
        result = MusicList()
        seen_ids: set[str] = set()
        alias_lower = alias_name.lower()
        for a in self.alias_list:
            if any(alias_lower == al.lower() for al in a.Alias):
                music = self.music_list.by_id(a.SongID)
                if music and music.id not in seen_ids:
                    result.append(music)
                    seen_ids.add(music.id)
        return result

    def resolve_music(self, query: str) -> tuple[Music | None, MusicList]:
        """统一解析歌曲：精确 ID → 关键词唯一匹配 → 别名精确匹配。

        返回 ``(唯一命中歌曲或 None, 候选列表)``。
        """
        q = query.strip()
        by_id = self.music_list.by_id(q)
        if by_id:
            return by_id, MusicList([by_id])

        results = self.find_music_by_keyword(q)
        if len(results) == 1:
            return results[0], results
        if len(results) > 1:
            return None, results

        alias_hits = self.find_music_by_alias(q)
        if len(alias_hits) == 1:
            return alias_hits[0], alias_hits
        return (alias_hits[0] if alias_hits else None), alias_hits

    def get_aliases_for_music(self, music_id: int | str) -> list[str]:
        """获取歌曲的所有别名。"""
        for a in self.alias_list.by_id(music_id):
            return a.Alias
        return []

    def random_music(
        self,
        *,
        level: str | None = None,
        diff: int | None = None,
        type: str | None = None,
    ) -> Music | None:
        """随机选歌。"""
        candidates = list(self.music_list)
        if level:
            candidates = [m for m in candidates if level in m.level]
        if diff is not None:
            candidates = [m for m in candidates if diff < len(m.level)]
        if type:
            candidates = [m for m in candidates if m.type == type]
        return secure_choice(candidates) if candidates else None

    @staticmethod
    def compute_ra(ds: float, achievements: float, *, is_ap: bool = False) -> int:
        """计算单曲 maimai DX Rating (Ra)。

        采用现行 maimai DX 系数表：
        ``floor(ds * min(achievements, 100.5) / 100 * factor) + (1 if is_ap else 0)``。
        """
        if ds <= 0 or achievements < 10.0:
            return 0
        factors = (
            (100.5, 22.4), (100.4999, 22.2), (100.0, 21.6), (99.9999, 21.4),
            (99.5, 21.1), (99.0, 20.8), (98.9999, 20.6), (98.0, 20.3),
            (97.0, 20.0), (96.9999, 17.6), (94.0, 16.8), (90.0, 15.2),
            (80.0, 13.6), (79.9999, 12.8), (75.0, 12.0), (70.0, 11.2),
            (60.0, 9.6), (50.0, 8.0), (40.0, 6.4), (30.0, 4.8),
            (20.0, 3.2), (10.0, 1.6),
        )
        factor = 0.0
        for threshold, coef in factors:
            if achievements >= threshold:
                factor = coef
                break
        if factor <= 0.0:
            return 0
        capped_ach = min(achievements, 100.5)
        ra = math.floor(ds * (capped_ach / 100.0) * factor + 1e-9)
        if is_ap:
            ra += 1
        return max(ra, 0)
