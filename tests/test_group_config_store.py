"""GroupConfigStore 并发安全测试。"""

import asyncio
import tempfile
from pathlib import Path

from astrbot_plugin_hachikei_chunimai.core.storage import GroupConfigStore


def _make_store() -> GroupConfigStore:
    d = Path(tempfile.mkdtemp(prefix="chu_store_"))
    return GroupConfigStore(d)


def test_set_group_game_mode_concurrent():
    async def _run():
        store = _make_store()
        await asyncio.gather(*[
            store.set_group_game_mode(f"g{i}", "chunithm" if i % 2 == 0 else "maimai")
            for i in range(50)
        ])
        for i in range(50):
            expect = "chunithm" if i % 2 == 0 else "maimai"
            assert store.get_group_game_mode(f"g{i}") == expect
        assert store.get_group_game_mode("not_exist") == "maimai"

    asyncio.run(_run())


def test_set_prober_concurrent():
    async def _run():
        store = _make_store()
        await asyncio.gather(*[
            store.set_prober("maimai", "divingfish" if i % 2 == 0 else "lxns", f"g{i}")
            for i in range(50)
        ])
        for i in range(50):
            expect = "divingfish" if i % 2 == 0 else "lxns"
            assert store.get_prober("maimai", f"g{i}") == expect
        assert store.get_prober("maimai", "unset") == "divingfish"
        assert store.get_prober("chunithm", "unset") == "lxns"

    asyncio.run(_run())


def test_global_prober():
    async def _run():
        store = _make_store()
        await store.set_prober("maimai", "lxns", None)
        assert store.get_prober("maimai", "somegroup") == "divingfish"

    asyncio.run(_run())
