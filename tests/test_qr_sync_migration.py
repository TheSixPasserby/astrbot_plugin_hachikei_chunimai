"""maimai-py 1.7.0 迁移与二维码鉴权回归测试。"""

from __future__ import annotations

import ast
import importlib
import importlib.metadata
import inspect
import json
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent


def _load_qr_sync():
    return importlib.import_module("astrbot_plugin_hachikei_chunimai.clients.qr_sync")


maimai_py = pytest.importorskip("maimai_py", reason="maimai-py 未安装")


def test_requirements_pins_1_7_0():
    req = (_ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "maimai-py==1.7.0" in req, req


def test_maimai_ffi_fixes_aime_error_54():
    ver = importlib.metadata.version("maimai-ffi")
    parts = tuple(int(p) for p in ver.split(".")[:3])
    assert parts >= (0, 7, 2), f"maimai-ffi {ver} 过旧，会触发 Aime errorID: 54"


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
    from maimai_py.exceptions import AimeServerError, PlayerNotAuthorizedError, RateLimitError

    qs = _load_qr_sync()
    svc = qs.QRSyncService(timeout=5)
    assert svc._imports is None
    assert "授权" in svc.describe_error(PlayerNotAuthorizedError("x"))
    assert "超限" in svc.describe_error(RateLimitError("x"))
    err54 = svc.describe_error(AimeServerError("UnknownError (errorID: 54)"))
    assert "errorID: 54" in err54 and "升级" in err54
    err1 = svc.describe_error(AimeServerError("ReaderSetupFail (errorID: 1)"))
    assert "二维码无效或已过期" in err1 and "ReaderSetupFail" in err1


def test_client_falls_back_when_socksio_missing(monkeypatch):
    qs = _load_qr_sync()
    svc = qs.QRSyncService(timeout=7)
    calls = []

    def fake_client(**kwargs):
        calls.append(kwargs)
        if kwargs.get("trust_env", True):
            raise ImportError("Using SOCKS proxy, but the 'socksio' package is not installed.")
        return object()

    svc._imports = {"MaimaiClient": fake_client}
    client = svc.client
    assert client is not None
    assert calls == [{"timeout": 7}, {"timeout": 7, "trust_env": False}]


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
