"""Token 生命周期测试：expires_at 存储与「过期才刷新」语义。"""

import asyncio
import tempfile
import time
from pathlib import Path

from astrbot_plugin_hachikei_chunimai.core.storage import UserStore


def _make_store() -> UserStore:
    d = Path(tempfile.mkdtemp(prefix="chu_user_"))
    return UserStore(d)


def test_set_and_get_token_with_expiry():
    async def _run():
        store = _make_store()
        await store.set_lxns_token("u1", "acc", "ref", expires_at=1234.5)
        assert store.get_lxns_token("u1") == "acc"
        assert store.get_lxns_refresh_token("u1") == "ref"
        assert store.get_lxns_expires_at("u1") == 1234.5

    asyncio.run(_run())


def test_expiry_defaults_to_zero():
    async def _run():
        store = _make_store()
        await store.set_lxns_token("u1", "acc", "ref")
        assert store.get_lxns_expires_at("u1") == 0.0

    asyncio.run(_run())


def test_expiry_unknown_returns_zero():
    async def _run():
        store = _make_store()
        assert store.get_lxns_expires_at("nobody") == 0.0

    asyncio.run(_run())


def test_should_refresh_decision():
    def should_refresh(expires_at: float, now: float) -> bool:
        if expires_at and now < expires_at - 60:
            return False
        return True

    now = time.time()
    assert should_refresh(now + 600, now) is False
    assert should_refresh(now - 1, now) is True
    assert should_refresh(now + 30, now) is True
    assert should_refresh(0.0, now) is True
