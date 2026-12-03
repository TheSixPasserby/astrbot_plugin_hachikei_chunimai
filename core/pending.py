"""通用超时等待状态管理器：解决裸 dict + create_task 的任务泄漏与新旧覆盖问题。"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(slots=True)
class _Entry(Generic[T]):
    value: T
    expire_at: float
    token: object
    task: asyncio.Task | None = None


class PendingManager(Generic[T]):
    """按 key 管理带过期时间与超时回调的等待会话。"""

    def __init__(self) -> None:
        self._entries: dict[str, _Entry[T]] = {}

    def start(
        self,
        key: str,
        value: T,
        ttl_seconds: float,
        on_timeout: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        """启动或重置一个等待会话，自动取消该 key 之前的超时任务。"""
        self.pop(key)
        token = object()
        expire_at = time.time() + ttl_seconds
        entry = _Entry(value=value, expire_at=expire_at, token=token)
        self._entries[key] = entry

        if on_timeout is not None:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop is not None:
                async def _runner() -> None:
                    try:
                        await asyncio.sleep(ttl_seconds)
                        current = self._entries.get(key)
                        if current is not None and current.token is token:
                            del self._entries[key]
                            await on_timeout()
                    except asyncio.CancelledError:
                        pass

                entry.task = loop.create_task(_runner())

    def has(self, key: str) -> bool:
        """检查 key 是否仍在有效期内；若已过期则顺便清理并返回 False。"""
        return self.peek(key) is not None

    def peek(self, key: str) -> T | None:
        """读取未过期的等待值；已过期则清理并返回 None。"""
        entry = self._entries.get(key)
        if entry is None:
            return None
        if time.time() > entry.expire_at:
            self.pop(key)
            return None
        return entry.value

    def pop(self, key: str) -> T | None:
        """移除等待会话并取消关联超时任务；若已过期返回 None。"""
        entry = self._entries.pop(key, None)
        if entry is None:
            return None
        if entry.task is not None and not entry.task.done():
            entry.task.cancel()
        if time.time() > entry.expire_at:
            return None
        return entry.value

    def cancel_all(self) -> None:
        """取消并清空全部待处理会话（插件卸载时调用）。"""
        for entry in self._entries.values():
            if entry.task is not None and not entry.task.done():
                entry.task.cancel()
        self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)
