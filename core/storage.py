"""JSON 文件原子读写与用户/群组配置持久化存储。"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any

from .logging import get_logger

logger = get_logger(__name__)


def atomic_write_text(path: Path, content: str) -> None:
    """以唯一临时文件 + 原子替换的方式落盘 UTF-8 文本。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_text(content, "utf-8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def atomic_write_json(path: Path, data: Any) -> None:
    """以临时文件写入 + 原子替换的方式落盘 JSON。"""
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))


def read_json(path: Path, default: Any = None) -> Any:
    """同步读取 JSON 文件（自动剥离 UTF-8 BOM），损坏或缺失时返回 default。"""
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text("utf-8-sig"))
    except (json.JSONDecodeError, OSError):
        return default


async def async_read_json(path: Path, default: Any = None) -> Any:
    """异步线程安全读取 JSON。"""
    return await asyncio.to_thread(read_json, path, default)


async def async_write_json(path: Path, data: Any) -> None:
    """异步线程安全原子写入 JSON（主线程先序列化为不可变文本，避免并发遍历崩溃）。"""
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    await asyncio.to_thread(atomic_write_text, path, payload)


class UserStore:
    """JSON 文件后端的用户数据存储（QQ、落雪 OAuth Token、水鱼 Import-Token、个人游戏模式）。"""

    def __init__(self, data_dir: Path) -> None:
        self._path = data_dir / "users.json"
        self._lock = asyncio.Lock()
        self._data: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if not self._path.exists():
            return
        loaded = read_json(self._path, default=None)
        if isinstance(loaded, dict):
            self._data = loaded
        else:
            logger.warning("用户数据文件损坏，已重置。")
            self._data = {}

    async def save(self) -> None:
        await async_write_json(self._path, self._data)

    def _cleanup_if_empty(self, user_key: str) -> None:
        rec = self._data.get(user_key)
        if rec is not None and not rec:
            self._data.pop(user_key, None)

    def get_prefs(self, user_key: str) -> dict[str, str]:
        return dict(self._data.get(user_key, {}).get("prefs", {}))

    def get_pref(self, user_key: str, key: str, default: str = "") -> str:
        return self.get_prefs(user_key).get(key, default)

    async def set_pref(self, user_key: str, key: str, value: str) -> None:
        async with self._lock:
            rec = self._data.setdefault(user_key, {})
            prefs = rec.setdefault("prefs", {})
            if value:
                prefs[key] = value
            else:
                prefs.pop(key, None)
                if not prefs:
                    rec.pop("prefs")
                    self._cleanup_if_empty(user_key)
            await self.save()

    # --- 个人游戏模式 ---

    async def set_game_mode(self, user_key: str, game: str) -> None:
        """设置个人游戏模式。空字符串表示清除个人设置。"""
        async with self._lock:
            if game:
                rec = self._data.setdefault(user_key, {})
                rec["game_mode"] = game
            else:
                rec = self._data.get(user_key)
                if not rec or "game_mode" not in rec:
                    return
                rec.pop("game_mode", None)
                self._cleanup_if_empty(user_key)
            await self.save()

    def get_game_mode(self, user_key: str) -> str:
        """获取个人游戏模式。空字符串表示未设置。"""
        d = self._data.get(user_key)
        return (d.get("game_mode", "") or "") if d else ""

    # --- QQ 绑定 ---

    async def set_qq(self, user_key: str, qq: str) -> None:
        """绑定 QQ 号。"""
        async with self._lock:
            rec = self._data.setdefault(user_key, {})
            rec["qq"] = qq
            await self.save()

    def get_qq(self, user_key: str) -> str:
        """获取绑定的 QQ 号。"""
        d = self._data.get(user_key)
        return (d.get("qq", "") or "") if d else ""

    async def remove_qq(self, user_key: str) -> None:
        """解绑 QQ 号（幂等；记录为空时清理条目）。"""
        async with self._lock:
            rec = self._data.get(user_key)
            if not rec or "qq" not in rec:
                return
            del rec["qq"]
            self._cleanup_if_empty(user_key)
            await self.save()

    # --- 落雪 OAuth Token ---

    async def set_lxns_token(
        self,
        user_key: str,
        access_token: str,
        refresh_token: str = "",
        expires_at: float = 0.0,
    ) -> None:
        """保存用户的落雪 OAuth token。``expires_at`` 为 access_token 的过期时间戳（秒）。"""
        async with self._lock:
            rec = self._data.setdefault(user_key, {})
            rec["lxns_token"] = access_token
            if refresh_token:
                rec["lxns_refresh_token"] = refresh_token
            if expires_at:
                rec["lxns_expires_at"] = expires_at
            await self.save()

    def get_lxns_token(self, user_key: str) -> str:
        """获取用户的落雪 OAuth access_token。"""
        d = self._data.get(user_key)
        return (d.get("lxns_token", "") or "") if d else ""

    def get_lxns_refresh_token(self, user_key: str) -> str:
        """获取用户的落雪 OAuth refresh_token。"""
        d = self._data.get(user_key)
        return (d.get("lxns_refresh_token", "") or "") if d else ""

    def get_lxns_expires_at(self, user_key: str) -> float:
        """获取 access_token 的过期时间戳（秒）。0 表示未知。"""
        d = self._data.get(user_key)
        return float(d.get("lxns_expires_at", 0) or 0) if d else 0.0

    def get_all_lxns_tokens(self) -> dict[str, str]:
        """获取所有绑定了落雪 token 的用户。返回 ``{user_key: access_token}``。"""
        return {
            key: d["lxns_token"]
            for key, d in self._data.items()
            if d.get("lxns_token")
        }

    async def remove_lxns_token(self, user_key: str) -> None:
        """删除用户的落雪 OAuth 全部凭据字段（access / refresh / expires_at）。"""
        async with self._lock:
            d = self._data.get(user_key)
            if not d:
                return
            changed = False
            for field in ("lxns_token", "lxns_refresh_token", "lxns_expires_at"):
                if field in d:
                    del d[field]
                    changed = True
            if not changed:
                return
            self._cleanup_if_empty(user_key)
            await self.save()

    # --- 水鱼 Import-Token ---

    async def set_divingfish_token(self, user_key: str, token: str) -> None:
        """保存用户的水鱼 Import-Token。"""
        async with self._lock:
            rec = self._data.setdefault(user_key, {})
            rec["divingfish_token"] = token
            await self.save()

    def get_divingfish_token(self, user_key: str) -> str:
        """获取用户的水鱼 Import-Token。"""
        d = self._data.get(user_key)
        return (d.get("divingfish_token", "") or "") if d else ""

    async def remove_divingfish_token(self, user_key: str) -> None:
        """删除用户的水鱼 Import-Token。"""
        async with self._lock:
            d = self._data.get(user_key)
            if not d or "divingfish_token" not in d:
                return
            del d["divingfish_token"]
            self._cleanup_if_empty(user_key)
            await self.save()


class GroupConfigStore:
    """群级配置存储（猜歌开关、别名推送开关、禁用群列表、默认游戏、查分器）。"""

    def __init__(self, data_dir: Path) -> None:
        self._dir = data_dir
        self._lock = asyncio.Lock()
        self._cache: dict[str, set[str]] = {}
        self._dict_cache: dict[str, dict] = {}
        self._dir.mkdir(parents=True, exist_ok=True)

    def _file(self, name: str) -> Path:
        return self._dir / f"{name}.json"

    def _load_set(self, name: str) -> set[str]:
        if name in self._cache:
            return self._cache[name]
        data = read_json(self._file(name), default=None)
        s = set(data) if isinstance(data, list) else set()
        self._cache[name] = s
        return s

    async def _save_set(self, name: str, s: set[str]) -> None:
        await async_write_json(self._file(name), sorted(s))

    def _load_dict(self, name: str) -> dict:
        if name in self._dict_cache:
            return self._dict_cache[name]
        data = read_json(self._file(name), default=None)
        d = data if isinstance(data, dict) else {}
        self._dict_cache[name] = d
        return d

    async def _save_dict(self, name: str, data: dict) -> None:
        self._dict_cache[name] = data
        await async_write_json(self._file(name), data)

    def is_enabled(self, store_name: str, group_id: str) -> bool:
        """检查某个功能在指定群是否启用。"""
        return group_id not in self._load_set(store_name)

    async def toggle(self, store_name: str, group_id: str, enable: bool) -> None:
        async with self._lock:
            s = self._load_set(store_name)
            if enable:
                s.discard(group_id)
            else:
                s.add(group_id)
            await self._save_set(store_name, s)

    def is_group_disabled(self, group_id: str) -> bool:
        return not self.is_enabled("disabled_groups", group_id)

    async def toggle_group(self, group_id: str, enable: bool) -> None:
        await self.toggle("disabled_groups", group_id, enable)

    def is_guess_enabled(self, group_id: str) -> bool:
        return self.is_enabled("disabled_guess", group_id)

    async def toggle_guess(self, group_id: str, enable: bool) -> None:
        await self.toggle("disabled_guess", group_id, enable)

    def is_alias_push_enabled(self, group_id: str) -> bool:
        return self.is_enabled("disabled_alias_push", group_id)

    async def toggle_alias_push(self, group_id: str, enable: bool) -> None:
        await self.toggle("disabled_alias_push", group_id, enable)

    # --- 别名推送 session 映射（用于主动广播到群） ---

    async def set_and_save_alias_push_session(self, group_id: str, session: str) -> None:
        async with self._lock:
            data = self._load_dict("alias_push_sessions")
            data[group_id] = session
            await self._save_dict("alias_push_sessions", data)

    async def remove_alias_push_session(self, group_id: str) -> None:
        async with self._lock:
            data = self._load_dict("alias_push_sessions")
            data.pop(group_id, None)
            await self._save_dict("alias_push_sessions", data)

    def get_all_alias_push_sessions(self) -> dict[str, str]:
        return dict(self._load_dict("alias_push_sessions"))

    # --- 游戏模式（群级） ---

    def get_group_game_mode(self, group_id: str) -> str:
        return self._load_dict("game_mode").get(group_id, "maimai")

    async def set_group_game_mode(self, group_id: str, game: str) -> None:
        async with self._lock:
            data = self._load_dict("game_mode")
            data[group_id] = game
            await self._save_dict("game_mode", data)

    # --- 查分器选择（群级） ---

    def get_prober(self, game: str, group_id: str | None = None) -> str:
        """获取查分器。返回 ``"divingfish"`` 或 ``"lxns"``。"""
        if group_id:
            key = f"{group_id}:{game}"
            data = self._load_dict("prober")
            if key in data:
                return data[key]
        return "lxns" if game == "chunithm" else "divingfish"

    async def set_prober(self, game: str, prober: str, group_id: str | None = None) -> None:
        key = f"{group_id}:{game}" if group_id else f"global:{game}"
        async with self._lock:
            data = self._load_dict("prober")
            data[key] = prober
            await self._save_dict("prober", data)


class ArcadeStore:
    """群内机厅名称、别名与最后一次报数。"""

    def __init__(self, data_dir: Path):
        self._path = data_dir / "arcades.json"
        self._lock = asyncio.Lock()
        data = read_json(self._path)
        self._data = data if isinstance(data, dict) else {}

    def list_arcades(self, gid: str) -> list[dict]:
        return [dict(row, name=name, aliases=row["aliases"].copy())
                for name, row in sorted(self._data.get(gid, {}).items())]

    def resolve(self, gid: str, query: str) -> tuple[str, dict] | None:
        key = query.strip().casefold()
        for name, row in self._data.get(gid, {}).items():
            if any(key == s.casefold() for s in [name, *row["aliases"]]):
                return name, row
        return None

    async def add_arcade(self, gid: str, name: str, aliases: list[str] | None = None) -> tuple[bool, str]:
        name = name.strip()
        names = [name, *(a.strip() for a in aliases or [])]
        async with self._lock:
            if not all(names) or len(set(map(str.casefold, names))) != len(names) or any(
                self.resolve(gid, n) for n in names
            ):
                return False, "名称或别名为空、重复或已被占用。"
            self._data.setdefault(gid, {})[name] = dict(aliases=names[1:], count=0, updated_at=0.0, updated_by="")
            await async_write_json(self._path, self._data)
            return True, f"已添加机厅 {name}"

    async def remove_arcade(self, gid: str, name_or_alias: str) -> tuple[bool, str]:
        async with self._lock:
            if not (found := self.resolve(gid, name_or_alias)):
                return False, "未找到机厅。"
            del self._data[gid][found[0]]
            await async_write_json(self._path, self._data)
            return True, f"已删除机厅 {found[0]}"

    async def add_alias(self, gid: str, arcade_name: str, alias: str) -> tuple[bool, str]:
        alias = alias.strip()
        async with self._lock:
            if not (found := self.resolve(gid, arcade_name)):
                return False, "未找到机厅。"
            if not alias or self.resolve(gid, alias):
                return False, "别名为空或已被占用。"
            found[1]["aliases"].append(alias)
            await async_write_json(self._path, self._data)
            return True, f"已为 {found[0]} 添加别名 {alias}"

    async def remove_alias(self, gid: str, alias: str, arcade_name: str | None = None) -> tuple[bool, str]:
        async with self._lock:
            found = self.resolve(gid, arcade_name or alias)
            if found:
                for a in found[1]["aliases"]:
                    if a.casefold() == alias.strip().casefold():
                        found[1]["aliases"].remove(a)
                        await async_write_json(self._path, self._data)
                        return True, f"已删除 {found[0]} 的别名 {a}"
            return False, "未找到该别名。"

    async def _update(self, gid, query, value, updated_by, relative):
        async with self._lock:
            if not (found := self.resolve(gid, query)):
                return None
            name, row = found
            count = max(0, min(99, value + (row["count"] if relative else 0)))
            row.update(count=count, updated_at=time.time(), updated_by=updated_by)
            await async_write_json(self._path, self._data)
            return name, count

    async def set_count(self, gid: str, name_or_alias: str, count: int, updated_by: str = "") -> tuple[str, int] | None:
        return await self._update(gid, name_or_alias, count, updated_by, False)

    async def delta_count(self, gid: str, name_or_alias: str, delta: int, updated_by: str = "") -> tuple[str, int] | None:
        return await self._update(gid, name_or_alias, delta, updated_by, True)
