"""凭据隔离回归测试：确保 lxns token 不再走共享可变状态。"""

from __future__ import annotations

import ast
import importlib
import inspect
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent


def test_no_user_token_shared_state():
    """全库不得再出现 _user_token 共享状态。"""
    offenders = []
    for folder in ("core", "clients", "data", "commands", "render"):
        for f in (_ROOT / folder).glob("*.py"):
            if "_user_token" in f.read_text(encoding="utf-8"):
                offenders.append(f"{folder}/{f.name}")
    if "_user_token" in (_ROOT / "main.py").read_text(encoding="utf-8"):
        offenders.append("main.py")
    assert not offenders, f"仍引用 _user_token: {offenders}"


def test_lxns_user_get_accepts_access_token():
    lxns = importlib.import_module("astrbot_plugin_hachikei_chunimai.clients.lxns")
    sig = inspect.signature(lxns.LxnsAPI._user_get)
    assert "access_token" in sig.parameters, sig


def test_lxns_has_no_user_token_attr():
    lxns = importlib.import_module("astrbot_plugin_hachikei_chunimai.clients.lxns")
    tree = ast.parse(Path(lxns.__file__).read_text(encoding="utf-8"))
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Attribute) and getattr(t.value, "id", "") == "self" and t.attr == "_user_token":
                    pytest.fail("LxnsAPI.__init__ 仍赋值 self._user_token")


def test_handlers_receive_lxns_token_param():
    """落雪 handler 应显式接收 lxns_token 参数。"""
    target_handlers = {
        "commands/chu_score.py": ("chu_b30_handler", "chu_minfo_handler"),
        "commands/mai_score.py": ("lxns_mai_b50_handler", "lxns_mai_minfo_handler"),
        "commands/mai_table.py": ("mai_rise_score_handler",),
    }
    for fname, names in target_handlers.items():
        tree = ast.parse((_ROOT / fname).read_text(encoding="utf-8"))
        found = {}
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names:
                found[n.name] = [a.arg for a in n.args.args + n.args.kwonlyargs]
        for name in names:
            assert name in found, f"{fname} 缺少 {name}"
            assert "lxns_token" in found[name], f"{fname}.{name} 缺少 lxns_token 参数: {found[name]}"


def test_mai_table_does_not_call_private_user_get():
    """mai_table 不应直接调用 LxnsAPI 私有方法 _user_get。"""
    src = (_ROOT / "commands" / "mai_table.py").read_text(encoding="utf-8")
    assert "_user_get" not in src


def test_main_has_no_save_restore():
    """main.py 不再有 save/restore 临时改 token 的模式。"""
    src = (_ROOT / "main.py").read_text(encoding="utf-8")
    assert "saved_token" not in src
