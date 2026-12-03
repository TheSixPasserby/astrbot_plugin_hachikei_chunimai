"""NlpService 自然语言路由的回归测试。"""

from __future__ import annotations

import asyncio
import importlib
import inspect
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent


def test_nlp_service_exists():
    nlp = importlib.import_module("astrbot_plugin_hachikei_chunimai.commands.nlp")
    assert hasattr(nlp, "NlpService")
    assert callable(nlp.NlpService.handle) or inspect.iscoroutinefunction(nlp.NlpService.handle)


def test_nlp_handle_is_async_generator():
    nlp = importlib.import_module("astrbot_plugin_hachikei_chunimai.commands.nlp")

    class FakeRuntime:
        def is_group_disabled(self, e):
            return True

    async def _run():
        svc = nlp.NlpService(FakeRuntime())
        result = svc.handle(None)
        assert hasattr(result, "__aiter__"), "handle 应返回 async generator"
        items = [r async for r in result]
        assert items == []

    asyncio.run(_run())


def test_main_instantiates_nlp():
    src = (_ROOT / "main.py").read_text(encoding="utf-8")
    assert "self.nlp = NlpService(" in src, "main.py 未初始化 NlpService"
    assert "self.nlp.handle(event)" in src, "_on_message 未委托给 nlp.handle"


def test_nlp_file_is_self_contained():
    main_src = (_ROOT / "main.py").read_text(encoding="utf-8")
    for pattern in ("X的Y是多少分", "今日mai", "mai.*什么", "定数表$", "我要在"):
        assert pattern not in main_src, f"main.py 仍含路由正则: {pattern}"
