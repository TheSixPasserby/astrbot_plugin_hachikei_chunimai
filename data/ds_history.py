"""双游戏定数快照。国服在线数据只覆盖当前列，不向日服传播。"""

from __future__ import annotations

import asyncio
import json
import unicodedata
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

from ..clients.ds_history import DSHistoryClient
from ..core.logging import get_logger
from ..core.storage import atomic_write_text, read_json
from ..core.utils import df_id_to_lxns, lxns_id_to_df

MAI, CHU = "maimai", "chunithm"
VERSION_SHORT_NAMES = {
    "maimai": "初代",
    "maimai PLUS": "真+",
    "maimai GreeN": "超",
    "maimai GreeN PLUS": "檄",
    "maimai ORANGE": "橙",
    "maimai ORANGE PLUS": "暁",
    "maimai PiNK": "桃",
    "maimai PiNK PLUS": "櫻",
    "maimai MURASAKi": "紫",
    "maimai MURASAKi PLUS": "菫",
    "maimai MiLK": "白",
    "maimai MiLK PLUS": "雪",
    "maimai FiNALE": "輝",
    "maimai DX": "DX",
    "maimai DX PLUS": "DX+",
    "maimai DX Splash": "Spl",
    "maimai DX Splash PLUS": "Spl+",
    "maimai DX UNiVERSE": "UNi",
    "maimai DX UNiVERSE PLUS": "UNi+",
    "maimai DX FESTiVAL": "FEST",
    "maimai DX FESTiVAL PLUS": "FEST+",
    "maimai DX BUDDiES": "BUD",
    "maimai DX BUDDiES PLUS": "BUD+",
    "maimai DX PRiSM": "PRi",
    "maimai DX PRiSM PLUS": "PRi+",
    "maimai DX CiRCLE": "CiR",
    "maimai DX CiRCLE PLUS": "CiR+",
    "maimai でらっくす MAGiCAL": "MAGi",
    "LUMINOUS": "LUM",
    "LUMINOUS PLUS": "LUM+",
    "VERSE": "VER",
    "X-VERSE": "X-V",
    "X-VERSE-X": "X-VX",
    "Mate": "Mate",
    "Mate Plus": "Mate+",
}
logger = get_logger(__name__)


def version_label(name):
    if name == "maimai DX PLUS":
        return "DX PLUS"
    return (
        name.removeprefix("maimai DX ")
        .removeprefix("maimai でらっくす ")
        .removeprefix("maimai ")
    )


def normalize(title):
    return "".join(unicodedata.normalize("NFKC", title).casefold().split())


@dataclass
class VersionColumn:
    name: str
    short_name: str
    is_cn_current: bool
    is_jp_ahead: bool


@dataclass
class ChartHistoryRow:
    diff_index: int
    diff_label: str
    values: list[float | None]
    deltas: list[float | None]
    cn_ds: float | None
    jp_ds: float | None


@dataclass
class SongDSHistory:
    game: str
    song_id: str
    title: str
    artist: str
    category: str
    bpm: str
    chart_type: str
    columns: list[VersionColumn]
    rows: list[ChartHistoryRow]
    source_note: str


def compact_columns(full_versions, rows, cn_idx, max_cols=10):
    """返回显示列的原始下标，保留首发和地区锚点。"""
    n = len(full_versions)
    start = min(
        [cn_idx]
        + [i for row in rows for i, v in enumerate(row.values) if v is not None]
    )
    if n - start <= max_cols:
        return list(range(start, n))
    keep = {start, *range(cn_idx, n)}
    for i in range(cn_idx - 1, start, -1):
        if len(keep) >= max_cols:
            break
        if any(r.values[i] != r.values[i - 1] for r in rows):
            keep.add(i)
    return sorted(keep)


def _game(game):
    return {"mai": MAI, "chu": CHU}.get(game, game)


def _lookup(songs, game, sid, title=""):
    if sid in songs:
        return sid
    if game == MAI and sid.isdecimal():
        num = int(sid)
        alt = str(df_id_to_lxns(num) if num >= 10000 else lxns_id_to_df(num))
        if alt in songs and (
            not title or normalize(title) == normalize(songs[alt]["t"])
        ):
            return alt
    key = normalize(title or sid)
    return next((k for k, s in songs.items() if normalize(s["t"]) == key), None)


def _point(points, idx, ds):
    if points and points[-1][0] == idx:
        points.pop()
    if not points or points[-1][1] != ds:
        points.append([idx, ds])


def _convert(game, base, raw):
    """舞萌提供逐版本数据，中二仅提供最新快照。"""
    versions = base["versions"]
    last = len(versions) - 1
    songs = deepcopy(base["songs"])
    count = 0
    if game == MAI:
        for sid, item in raw.items():
            charts = [[] for _ in item["ds"]]
            end = -1
            for i, chart in enumerate(item["ds"]):
                for j, name in enumerate(versions):
                    ds = chart.get(name)
                    if ds and 0 < ds < 20:
                        _point(charts[i], j, ds)
                        end = max(end, j)
            if end >= 0 and sid.isdecimal():
                songs[sid] = {"t": item["name"], "l": end, "c": charts}
                count += end == last
    else:
        for item in raw:
            sid = str(item["id"])
            if not sid.isdecimal() or item.get("we_kanji"):
                continue
            song = songs.get(
                sid, {"t": item["title"], "l": last, "c": [[] for _ in range(5)]}
            )
            found = False
            for i, key in enumerate(("bas", "adv", "exp", "mas", "ult")):
                ds = float(item.get(f"lev_{key}_i") or 0)
                if 0 < ds < 20:
                    _point(song["c"][i], last, ds)
                    found = True
            if found:
                song["l"] = last
                songs[sid] = song
                count += 1
    if not count:
        raise ValueError("缺少最新定数")
    return dict(base, songs=songs)


def _save(path, data):
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, separators=(",", ":")))


class DSHistoryManager:
    def __init__(self, data_dir):
        self.cache = Path(data_dir) / "ds_history_cache"
        self._data = {}
        self._lock = asyncio.Lock()

    def load(self, game):
        game = _game(game)
        if game not in self._data:
            path = Path(__file__).with_name(
                {MAI: "mai", CHU: "chu"}[game] + "_ds_history.json"
            )
            base = read_json(path, {})
            cache = self.cache / path.name
            if cache.exists() and cache.stat().st_mtime > path.stat().st_mtime:
                update = read_json(cache, {})
                if (
                    isinstance(update, dict)
                    and update.get("versions") == base["versions"]
                    and isinstance(update.get("songs"), dict)
                ):
                    base["songs"].update(update["songs"])
            self._data[game] = base
        return self._data[game]

    def search(self, game, query, manager):
        game = _game(game)
        songs = self.load(game)["songs"]
        if query.isdecimal() and len(query) <= 10:
            query = str(int(query))
            obj = (
                manager.find_by_id(query)
                if game == CHU
                else manager.music_list.by_id(query)
            )
            if obj or query in songs:
                return [(query, obj.title if obj else songs[query]["t"], obj)]
            sid = _lookup(songs, game, query)
            if sid:
                return [
                    (
                        sid,
                        songs[sid]["t"],
                        manager.music_list.by_id(sid) if game == MAI else None,
                    )
                ]
        live = (
            manager.find_by_keyword(query)
            if game == CHU
            else manager.find_music_by_keyword(query)
        )
        matches = {str(m.id): m for m in live}
        key = normalize(query)
        titles = {k: s["t"] for k, s in songs.items() if key in normalize(s["t"])}
        titles.update({k: m.title for k, m in matches.items()})
        for sid in titles.keys() - matches.keys():
            obj = (
                manager.find_by_id(sid)
                if game == CHU
                else manager.music_list.by_id(sid)
            )
            if obj:
                matches[sid] = obj
        hits = [(k, t, matches.get(k)) for k, t in titles.items()]
        exact = [h for h in hits if normalize(h[1]) == key]
        if exact or len(hits) <= 1:
            return exact or hits
        aliases = manager.get_aliases if game == CHU else manager.get_aliases_for_music
        return [
            h
            for h in hits
            if h[2] and any(normalize(a) == key for a in aliases(h[2].id))
        ] or hits

    def get_history(self, game, song_id, live=None, *, title=""):
        game = _game(game)
        data = self.load(game)
        versions = data["versions"]
        cn = versions.index(data["cn_current"])
        sid = _lookup(data["songs"], game, str(song_id), getattr(live, "title", title))
        if not sid and not live:
            return None
        song = data["songs"].get(sid, {"c": [[] for _ in range(5)], "l": -1})
        rows = []
        labels = ["BAS", "ADV", "EXP", "MAS", "ULT" if game == CHU else "Re:MAS"]
        for i in range(5):
            points = song["c"][i] if i < len(song["c"]) else []
            changes = dict(points)
            value = None
            values = []
            for j in range(len(versions)):
                value = changes.get(j, value)
                values.append(value if j <= song["l"] else None)
            if live:
                ds = (
                    live.get_level_value(i)
                    if game == CHU
                    else (live.ds[i] if i < len(live.ds) else None)
                )
                if ds:
                    values[cn] = float(ds)
            if i < 4 or any(values):
                rows.append(
                    ChartHistoryRow(i, labels[i], values, [], values[cn], values[-1])
                )
        indices = compact_columns(versions, rows, cn)
        cols = [
            VersionColumn(
                v,
                VERSION_SHORT_NAMES.get(v, version_label(v)),
                j == cn,
                j > cn,
            )
            for j in indices
            for v in [versions[j]]
        ]
        for row in rows:
            row.values = [row.values[j] for j in indices]
            row.deltas = [None] + [
                round(b - a, 1) if a is not None and b is not None else None
                for a, b in zip(row.values, row.values[1:])
            ]
        info = getattr(live, "basic_info", live)
        ident = str(live.id) if live else sid
        kind = "" if game == CHU else ("DX" if 10000 <= int(ident) < 100000 else "STD")
        return SongDSHistory(
            game,
            ident,
            live.title if live else song["t"],
            getattr(info, "artist", ""),
            getattr(info, "genre", ""),
            str(getattr(info, "bpm", "")),
            kind,
            cols,
            rows,
            "zvuc / otoge-db" if game == CHU else "Dale2003 / maimaiinfo",
        )

    def get_jp_latest_ds(
        self, game: str, song_id: str, diff_index: int
    ) -> float | None:
        data = self.load(game)
        song = data["songs"].get(_lookup(data["songs"], _game(game), str(song_id)))
        if (
            song
            and song["l"] == len(data["versions"]) - 1
            and 0 <= diff_index < len(song["c"])
        ):
            points = song["c"][diff_index]
            if points:
                return points[-1][1]
        return None

    def list_jp_ds_charts(self, game: str, level_filter: str) -> list[dict]:
        data = self.load(game)
        threshold = 5 if _game(game) == CHU else 6
        charts = []
        for sid, song in data["songs"].items():
            if song["l"] != len(data["versions"]) - 1:
                continue
            for i, points in enumerate(song["c"]):
                if points:
                    ds = points[-1][1]
                    level = str(int(ds)) + (
                        "+" if round(ds * 10) % 10 >= threshold else ""
                    )
                    if level_filter in ("", level, f"{ds:.1f}"):
                        charts.append(
                            {
                                "song_id": sid,
                                "title": song["t"],
                                "diff_index": i,
                                "ds": ds,
                            }
                        )
        return charts

    async def refresh_from_remote(self, http_proxy=None):
        result = {}
        async with self._lock:
            client = DSHistoryClient(http_proxy=http_proxy)
            try:
                for game in (MAI, CHU):
                    try:
                        raw = await client.fetch(game)
                        data = await asyncio.to_thread(
                            _convert, game, self.load(game), raw
                        )
                        path = self.cache / (
                            "mai_ds_history.json"
                            if game == MAI
                            else "chu_ds_history.json"
                        )
                        await asyncio.to_thread(_save, path, data)
                        self._data[game] = data
                        result[game] = True
                    except Exception as exc:  # noqa: BLE001 - 上游独立刷新，保留另一游戏的数据
                        logger.warning(f"{game} 定数刷新失败 ({type(exc).__name__})")
                        result[game] = False
            finally:
                await client.close()
        return result
