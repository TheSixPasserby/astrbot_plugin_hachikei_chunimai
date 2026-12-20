"""QQ 官方机器人指令面板（`/v2/panels`）与命令描述回归测试。"""

from __future__ import annotations

import ast
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from astrbot_plugin_hachikei_chunimai.clients.qqbot_panel import (
    DEFAULT_QQBOT_COMMANDS,
    PanelCommandItem,
    QQBotPanelClient,
    display_width,
)
from astrbot_plugin_hachikei_chunimai.commands.admin import AdminService
from astrbot_plugin_hachikei_chunimai.core.context import PluginRuntime

_ROOT = Path(__file__).resolve().parent.parent


def _extract_main_commands() -> tuple[set[str], list[tuple[str, str | None]]]:
    """从 main.py AST 中提取所有 @command 主名/别名及对应方法 docstring。"""
    tree = ast.parse((_ROOT / "main.py").read_text(encoding="utf-8"))
    all_names: set[str] = set()
    handler_docs: list[tuple[str, str | None]] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.AsyncFunctionDef):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call) or getattr(dec.func, "id", "") != "command":
                continue
            if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                all_names.add(dec.args[0].value)
            for kw in dec.keywords:
                if kw.arg == "alias" and isinstance(kw.value, (ast.Set, ast.List, ast.Tuple)):
                    for elt in kw.value.elts:
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                            all_names.add(elt.value)
            handler_docs.append((node.name, ast.get_docstring(node)))
    return all_names, handler_docs


def test_default_qqbot_commands_valid_and_registered():
    assert len(DEFAULT_QQBOT_COMMANDS) == 20
    assert "o30" in {item.name for item in DEFAULT_QQBOT_COMMANDS}
    all_names, _ = _extract_main_commands()
    assert "qqpanel" in all_names
    assert "同步QQ指令" in all_names

    seen: set[str] = set()
    for item in DEFAULT_QQBOT_COMMANDS:
        assert not item.name.startswith("/"), f"PanelItem.name 不应包含前导斜杠: {item.name}"
        payload = item.to_payload()
        assert 1 <= display_width(payload["name"]) <= 14
        assert 1 <= display_width(payload["desc"]) <= 28
        assert payload["type"] == "command"
        assert payload["name"] not in seen, f"重复的面板指令: {payload['name']}"
        seen.add(payload["name"])
        assert payload["name"] in all_names, f"面板指令 {payload['name']!r} 未在 main.py 中注册"


def test_panel_command_item_strips_slash_and_validates_lengths():
    stripped = PanelCommandItem("/b50", "查询舞萌成绩").to_payload()
    assert stripped["name"] == "b50"

    with pytest.raises(ValueError):
        PanelCommandItem("x" * 15, "valid").to_payload()

    with pytest.raises(ValueError):
        PanelCommandItem("b50", "x" * 29).to_payload()

    # 8 个中文字符双宽=16 > 14，应触发长度校验
    with pytest.raises(ValueError):
        PanelCommandItem("一二三四五六七八", "valid").to_payload()


def test_all_main_commands_have_docstrings():
    _, handler_docs = _extract_main_commands()
    assert len(handler_docs) >= 50
    missing = [name for name, doc in handler_docs if not doc or not doc.strip()]
    assert not missing, f"main.py 以下 @command 缺少 docstring: {missing}"


class _FakeResp:
    def __init__(self, status: int, body: str) -> None:
        self.status = status
        self._body = body

    async def text(self) -> str:
        return self._body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class _FakeSession:
    def __init__(self, handler) -> None:
        self._handler = handler
        self.closed = False
        self.calls: list[tuple[str, str, dict]] = []

    def request(self, method: str, url: str, **kwargs):
        self.calls.append((method, url, kwargs))
        status, body = self._handler(method, url, kwargs)
        return _FakeResp(status, body)

    async def close(self) -> None:
        self.closed = True


def test_sync_commands_creates_skips_updates_and_isolates_failures():
    async def _run():
        expected_items = [c.to_payload() for c in DEFAULT_QQBOT_COMMANDS]

        def _handler(method: str, url: str, kwargs: dict):
            if url.endswith("/getAppAccessToken"):
                return 200, json.dumps({"access_token": "tok_test", "expires_in": 7200})
            if method == "GET" and url.endswith("/v2/panels"):
                scope = kwargs["params"]["scope"]
                if scope == "group":
                    return 200, json.dumps({"is_end": True})
                if scope == "c2c":
                    return 200, json.dumps({
                        "records": [{
                            "panel_id": "p_c2c",
                            "scope": "c2c",
                            "target_type": "all",
                            "panel": {"items": expected_items},
                        }],
                        "is_end": True,
                    })
                if scope == "channel":
                    return 200, json.dumps({
                        "records": [{
                            "panel_id": "p_chan",
                            "scope": "channel",
                            "target_type": "all",
                            "panel": {"items": [{"name": "帮助", "desc": "旧面板", "type": "command"}]},
                        }],
                        "is_end": True,
                    })
                if scope == "dm":
                    return 403, json.dumps({"code": 11292, "message": "permission denied"})
            if method == "POST" and url.endswith("/v2/panels"):
                return 200, json.dumps({"panel_id": "p_new_group"})
            if method == "PUT" and url.endswith("/v2/panels/p_chan"):
                # 验证 PUT 返回空响应体时也能正常成功
                return 200, ""
            raise AssertionError(f"unexpected call: {method} {url}")

        client = QQBotPanelClient()
        fake_session = _FakeSession(_handler)
        client._session = fake_session

        res = await client.sync_commands("102047922", "secret_xyz", force=False)
        assert res["group"] == "created (p_new_group)"
        assert res["c2c"] == "unchanged (p_c2c)"
        assert res["channel"] == "updated (p_chan)"
        assert res["dm"].startswith("failed:")

        post_calls = [c for c in fake_session.calls if c[0] == "POST" and c[1].endswith("/v2/panels")]
        assert len(post_calls) == 1
        assert post_calls[0][2]["json"]["scope"] == "group"
        assert len(post_calls[0][2]["json"]["panel"]["items"]) == 20

        put_calls = [c for c in fake_session.calls if c[0] == "PUT"]
        assert len(put_calls) == 1
        assert put_calls[0][1].endswith("/v2/panels/p_chan")

    asyncio.run(_run())


def test_discover_qqbot_credentials_prefers_context_config(tmp_path):
    cfg = {
        "platform": [
            {"id": "p1", "type": "aiocqhttp", "enable": True},
            {"id": "p2", "type": "qq_official", "enable": False, "appid": "111", "secret": "s1"},
            {"id": "p3", "type": "qq_official", "enable": True, "appid": "102047922", "secret": "secA"},
            {"id": "p4", "type": "qq_official_webhook", "enable": True, "appid": "102047922", "secret": "secDup"},
            {"id": "p5", "type": "qq_official_webhook", "enable": True, "appid": "999888", "secret": "secB"},
        ],
        "admins_id": ["admin1"],
    }
    fake_pm = SimpleNamespace(get_insts=lambda: [])
    fake_ctx = SimpleNamespace(
        get_config=lambda: cfg,
        _config=cfg,
        platform_manager=fake_pm,
    )
    rt = PluginRuntime(fake_ctx, {}, tmp_path)
    creds = rt.discover_qqbot_credentials()
    assert creds == [("102047922", "secA"), ("999888", "secB")]


def test_admin_sync_qqbot_panel_command(tmp_path):
    async def _run():
        cfg = {
            "platform": [
                {"id": "p1", "type": "qq_official", "enable": True, "appid": "102047922", "secret": "secA"},
            ],
            "admins_id": ["admin1"],
        }
        fake_ctx = SimpleNamespace(get_config=lambda: cfg, platform_manager=None)
        rt = PluginRuntime(fake_ctx, {}, tmp_path)

        async def _fake_sync(appid: str, secret: str, **kwargs):
            assert appid == "102047922"
            assert secret == "secA"
            assert kwargs.get("force") is True
            return {"group": "updated (g1)", "c2c": "created (c1)"}

        rt.qqbot_panel.sync_commands = _fake_sync  # type: ignore[method-assign]
        svc = AdminService(rt)

        non_admin_evt = SimpleNamespace(
            get_sender_id=lambda: "user1",
            make_result=lambda: SimpleNamespace(message=lambda t: t),
        )
        non_admin_out = [r async for r in svc.sync_qqbot_panel(non_admin_evt)]
        assert non_admin_out == ["需要管理员权限。"]

        admin_evt = SimpleNamespace(
            get_sender_id=lambda: "admin1",
            make_result=lambda: SimpleNamespace(message=lambda t: t),
        )
        admin_out = [r async for r in svc.sync_qqbot_panel(admin_evt)]
        assert len(admin_out) == 1
        assert "102047922" in admin_out[0]
        assert "20 条常用指令" in admin_out[0]
        assert "group=updated (g1)" in admin_out[0]
        assert "secA" not in admin_out[0]

    asyncio.run(_run())
