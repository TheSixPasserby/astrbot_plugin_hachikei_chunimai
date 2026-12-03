"""解绑 QQ 命令测试。"""

from __future__ import annotations

import ast
import asyncio
import importlib
import inspect
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent


def _load(mod_name: str):
    return importlib.import_module(f"astrbot_plugin_hachikei_chunimai.{mod_name}")


def test_storage_has_remove_qq():
    storage = _load("core.storage")
    assert hasattr(storage.UserStore, "remove_qq")
    assert inspect.iscoroutinefunction(storage.UserStore.remove_qq)


def test_remove_qq_clears_value(tmp_path):
    storage = _load("core.storage")
    store = storage.UserStore(tmp_path)
    key = "test:1"
    asyncio.run(store.set_qq(key, "123456"))
    assert store.get_qq(key) == "123456"
    asyncio.run(store.remove_qq(key))
    assert store.get_qq(key) == ""


def test_remove_qq_is_idempotent(tmp_path):
    storage = _load("core.storage")
    store = storage.UserStore(tmp_path)
    asyncio.run(store.remove_qq("nobody:999"))


def test_account_service_has_unbind_qq():
    acct = _load("commands.account")
    assert hasattr(acct.AccountService, "unbind_qq")


def test_unbind_qq_reports_when_not_bound():
    acct = _load("commands.account")

    class FakeStore:
        def get_qq(self, k): return ""
        def get_lxns_token(self, k): return ""
        def get_divingfish_token(self, k): return ""
        async def remove_qq(self, k): pass

    class FakeEvent:
        def get_message_str(self): return "解绑QQ"
        def get_platform_name(self): return "test"
        def get_sender_id(self): return "1"
        def make_result(self):
            class R:
                def message(self, t):
                    self.t = t
                    return self
            return R()

    svc = acct.AccountService(FakeStore(), None, {}, None)
    out = []

    async def drain():
        async for r in svc.unbind_qq(FakeEvent()):
            out.append(r)

    asyncio.run(drain())
    assert out
    assert "还没有绑定" in out[0].t, out[0].t


def test_unbindqq_command_registered():
    tree = ast.parse((_ROOT / "main.py").read_text(encoding="utf-8"))
    names, aliases = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "command":
            if n.args and isinstance(n.args[0], ast.Constant):
                names.add(n.args[0].value)
            for kw in n.keywords:
                if kw.arg == "alias" and isinstance(kw.value, ast.Set):
                    for e in kw.value.elts:
                        if isinstance(e, ast.Constant):
                            aliases.add(e.value)
    assert "unbindqq" in names, names
    assert "解绑QQ" in aliases, aliases


def test_hints_mention_unbind_qq():
    src = (_ROOT / "commands" / "account.py").read_text(encoding="utf-8")
    assert "解绑QQ" in src
    assert "解绑落雪" in src and "解绑水鱼" in src


def test_all_three_unbind_commands_exist():
    tree = ast.parse((_ROOT / "main.py").read_text(encoding="utf-8"))
    aliases = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "command":
            for kw in n.keywords:
                if kw.arg == "alias" and isinstance(kw.value, ast.Set):
                    for e in kw.value.elts:
                        if isinstance(e, ast.Constant):
                            aliases.add(e.value)
    for a in ("解绑QQ", "解绑落雪", "解绑水鱼"):
        assert a in aliases, f"缺少解绑命令: {a}"
