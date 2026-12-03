"""commands.sync SyncService 测试。"""

import asyncio

from astrbot_plugin_hachikei_chunimai.commands.sync import SyncService


class _UserStore:
    def __init__(self):
        self.df = {}

    def get_divingfish_token(self, k):
        return self.df.get(k, "")


class _Runtime:
    def __init__(self):
        self.user_store = _UserStore()
        self.qr_sync = None

    def user_key(self, e):
        return "u1"

    async def get_lxns_token(self, e):
        return ""


def _make_svc():
    return SyncService(_Runtime())


def test_initial_state():
    svc = _make_svc()
    assert len(svc._pending_sync) == 0
    assert svc.qr_sync is None
    assert not svc.has_pending("u1")


def test_has_pending():
    svc = _make_svc()
    svc._pending_sync.start("u1", "lxns", ttl_seconds=60)
    assert svc.has_pending("u1")
    assert not svc.has_pending("u2")


def test_try_sync_sgid_no_qr_service():
    svc = _make_svc()
    svc._pending_sync.start("u1", "lxns", ttl_seconds=60)

    class E:
        def get_message_str(self):
            return "SGWCMAID1234567890"

        def make_result(self):
            class R:
                def message(self, t):
                    self.t = t
                    return self
            return R()

    out = asyncio.run(_collect(svc.try_sync_sgid(E())))
    assert any("未初始化" in (getattr(m, "t", str(m))) for m in out)


async def _collect(agen):
    return [x async for x in agen]
