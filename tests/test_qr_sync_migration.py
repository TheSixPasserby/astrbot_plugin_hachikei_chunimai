"""maimai-py 1.6.0 迁移回归测试。"""

from __future__ import annotations

import ast
import importlib
import inspect
import json
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent


def _load_qr_sync():
    return importlib.import_module("astrbot_plugin_hachikei_chunimai.clients.qr_sync")


maimai_py = pytest.importorskip("maimai_py", reason="maimai-py 未安装")


def test_requirements_pins_1_6_0():
    req = (_ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "maimai-py==1.6.0" in req, req


def test_no_developer_token_in_source():
    """源码中不得再出现 developer_token（1.6.0 已移除该参数）。"""
    offenders = []
    for folder in ("core", "clients", "data", "commands", "render"):
        for f in (_ROOT / folder).glob("*.py"):
            if "developer_token" in f.read_text(encoding="utf-8"):
                offenders.append(f"{folder}/{f.name}")
    if "developer_token" in (_ROOT / "main.py").read_text(encoding="utf-8"):
        offenders.append("main.py")
    assert not offenders, f"仍引用 developer_token: {offenders}"


def test_df_dev_token_kwarg_removed():
    qs = _load_qr_sync()
    sig = inspect.signature(qs.QRSyncService.__init__)
    assert "df_dev_token" not in sig.parameters, sig
    assert "df_client_id" in sig.parameters
    assert "df_client_secret" in sig.parameters


def test_divingfish_provider_accepts_oauth_kwargs():
    qs = _load_qr_sync()
    svc = qs.QRSyncService(timeout=5)
    provider = svc._divingfish_provider()
    assert provider is not None


def test_developer_token_removed_upstream():
    from maimai_py import DivingFishProvider

    params = inspect.signature(DivingFishProvider.__init__).parameters
    assert "developer_token" not in params, params


def test_new_exceptions_mapped_without_prior_import():
    from maimai_py.exceptions import PlayerNotAuthorizedError, RateLimitError

    qs = _load_qr_sync()
    svc = qs.QRSyncService(timeout=5)
    assert svc._imports is None
    assert "授权" in svc.describe_error(PlayerNotAuthorizedError("x"))
    assert "超限" in svc.describe_error(RateLimitError("x"))


def test_player_identifier_supports_ref_sub():
    from maimai_py import PlayerIdentifier

    params = inspect.signature(PlayerIdentifier).parameters
    assert "ref" in params and "sub" in params


def test_import_token_path_still_supported():
    qs = _load_qr_sync()
    svc = qs.QRSyncService(timeout=5)
    ident = svc._identifier(credentials="dummy-import-token")
    assert getattr(ident, "credentials", None) == "dummy-import-token"


def test_conf_schema_has_oauth_keys():
    schema = json.loads((_ROOT / "_conf_schema.json").read_text(encoding="utf-8"))
    assert "divingfish_client_id" in schema
    assert "divingfish_client_secret" in schema


def test_runtime_passes_oauth_kwargs():
    tree = ast.parse((_ROOT / "core" / "context.py").read_text(encoding="utf-8"))
    calls = [
        n for n in ast.walk(tree)
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "QRSyncService"
    ]
    assert calls, "core/context.py 未调用 QRSyncService"
    kws = {k.arg for c in calls for k in c.keywords if k.arg}
    assert "df_client_id" in kws and "df_client_secret" in kws, kws
    assert "df_dev_token" not in kws, kws
