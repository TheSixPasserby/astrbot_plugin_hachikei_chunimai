"""JSON 文件原子读写与用户/群组配置持久化存储。"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from .logging import get_logger

logger = get_logger(__name__)


def atomic_write_json(path: Path, data: Any) -> None:
    """以临时文件写入 + 原子替换的方式落盘 JSON。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    tmp.replace(path)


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
    """异步线程安全原子写入 JSON。"""
    await asyncio.to_thread(atomic_write_json, path, data)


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
