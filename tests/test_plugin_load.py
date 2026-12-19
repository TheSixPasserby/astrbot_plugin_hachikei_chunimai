"""插件加载冒烟测试：复现生产环境 `MaiChuPlugin` 实例化路径与命令注册完整性。"""

from __future__ import annotations

import ast
import inspect
import sys
import types
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent


def _install_astrbot_stubs(tmp_dir: Path) -> None:
    """若真实 astrbot 未安装，则注册最小可用的 astrbot.* 桩件。"""
    try:
        import astrbot.api  # noqa: F401
        import astrbot.api.all  # noqa: F401
        import astrbot.api.event  # noqa: F401
        import astrbot.api.event.filter  # noqa: F401
        import astrbot.api.star  # noqa: F401
        import astrbot.api.message_components  # noqa: F401
        return
    except Exception:
        pass
    if "astrbot.api" in sys.modules:
        return

    def _mod(name, **attrs):
        m = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(m, k, v)
        sys.modules[name] = m
        return m

    class _Logger:
        def __getattr__(self, _name):
            return lambda *a, **k: None

    class MessageEventResult:
        def message(self, text):
            self.chain = text
            return self

    class AstrMessageEvent:
        pass

    class AstrBotConfig(dict):
        pass

    class Context:
        async def send_message(self, *a, **k):
            return None

    class Star:
        def __init__(self, context=None):
            self.context = context

    class StarTools:
        @staticmethod
        def get_data_dir(plugin_name=None):
            data_dir = tmp_dir / "plugin_data"
            data_dir.mkdir(parents=True, exist_ok=True)
            return data_dir

    def _identity_decorator(*a, **k):
        def deco(fn):
            return fn
        return deco

    class EventMessageType:
        ALL = "all"

    class At:
        def __init__(self, qq=""):
            self.qq = qq

    class Plain:
        def __init__(self, text=""):
            self.text = text

    _mod("astrbot")
    _mod("astrbot.api", AstrBotConfig=AstrBotConfig, logger=_Logger())
    _mod("astrbot.api.all", register=_identity_decorator)
    _mod(
        "astrbot.api.event",
        AstrMessageEvent=AstrMessageEvent,
        MessageEventResult=MessageEventResult,
        Chain=list,
        message=lambda *a, **k: [],
    )
    _mod(
        "astrbot.api.event.filter",
        EventMessageType=EventMessageType,
        command=_identity_decorator,
        event_message_type=_identity_decorator,
    )
    _mod("astrbot.api.star", Context=Context, Star=Star, StarTools=StarTools)
    _mod("astrbot.api.message_components", At=At, Plain=Plain)


@pytest.fixture(scope="module")
def plugin_cls(tmp_path_factory):
    """import main.py 并返回 MaiChuPlugin 类（使用临时数据目录，不污染工作区）。"""
    tmp_dir = tmp_path_factory.mktemp("astrbot_stub")
    _install_astrbot_stubs(tmp_dir)

    if "maimai_py" not in sys.modules:
        try:
            __import__("maimai_py")
        except Exception:
            sys.modules["maimai_py"] = types.ModuleType("maimai_py")

    import astrbot_plugin_hachikei_chunimai.main as main_mod
    return main_mod.MaiChuPlugin


@pytest.fixture
def plugin(plugin_cls, tmp_path, monkeypatch):
    import astrbot_plugin_hachikei_chunimai.main as main_mod
    from astrbot.api.star import Context

    data_dir = tmp_path / "plugin_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(
        main_mod.StarTools,
        "get_data_dir",
        staticmethod(lambda plugin_name=None: data_dir),
    )
    try:
        ctx = Context()
    except TypeError:
        ctx = object.__new__(Context)
    return plugin_cls(ctx, {})


def test_plugin_constructs(plugin):
    assert plugin is not None
    assert plugin.rt is not None


@pytest.mark.parametrize(
    "attr",
    [
        "rt",
        "account",
        "sync",
        "admin",
        "nlp",
        "alias_push",
        "_BIND_HINT",
        "_message",
        "_ready_error",
        "_route_b50",
        "_route_minfo",
    ],
)
def test_plugin_core_attributes_exist(plugin, attr):
    assert hasattr(plugin, attr), f"MaiChuPlugin 缺少 {attr}"


def test_runtime_helpers_exist(plugin):
    for attr in (
        "get_lxns_token",
        "get_qq",
        "get_df_token",
        "user_key",
        "group_id",
        "resolve_game",
        "is_admin",
        "is_group_disabled",
        "is_guess_enabled",
    ):
        assert hasattr(plugin.rt, attr), f"PluginRuntime 缺少 {attr}"


def test_self_attributes_all_resolve(plugin):
    """兜底：main.py 中读取的 self.* 都要有定义（context 来自 Star 基类）。"""
    src = inspect.getsource(sys.modules["astrbot_plugin_hachikei_chunimai.main"])
    tree = ast.parse(src)
    cls = next(
        n for n in ast.walk(tree)
        if isinstance(n, ast.ClassDef) and n.name == "MaiChuPlugin"
    )

    defined = set()
    for n in ast.walk(cls):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defined.add(n.name)
        elif isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    defined.add(t.id)
                elif isinstance(t, ast.Attribute) and getattr(t.value, "id", "") == "self":
                    defined.add(t.attr)
        elif isinstance(n, ast.AnnAssign):
            if isinstance(n.target, ast.Name):
                defined.add(n.target.id)
            elif isinstance(n.target, ast.Attribute) and getattr(n.target.value, "id", "") == "self":
                defined.add(n.target.attr)

    used = {
        n.attr
        for n in ast.walk(cls)
        if isinstance(n, ast.Attribute)
        and getattr(n.value, "id", "") == "self"
        and isinstance(n.ctx, ast.Load)
    }

    missing = used - defined - {"context"}
    assert not missing, f"main.py 读取了未定义的 self 属性: {sorted(missing)}"


def test_version_consistent_between_main_and_metadata():
    """metadata.yaml 与 main.py @register 版本号必须一致。"""
    meta = (_ROOT / "metadata.yaml").read_text(encoding="utf-8")
    main_src = (_ROOT / "main.py").read_text(encoding="utf-8")
    ver_line = next(l for l in meta.splitlines() if l.startswith("version:"))
    version = ver_line.split(":", 1)[1].strip()
    assert f'"{version}"' in main_src, f"main.py 未包含版本号 {version}"


def test_expected_commands_registered():
    """确保所有重构前的 49 个核心命令均已注册，无遗漏。"""
    tree = ast.parse((_ROOT / "main.py").read_text(encoding="utf-8"))
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "command":
            if n.args and isinstance(n.args[0], ast.Constant):
                names.add(n.args[0].value)
    expected = {
        "更改游戏", "switchprober", "绑定QQ", "unbindqq", "bindlxns", "unbindlxns",
        "binddf", "unbinddf", "account", "help", "ahelp", "插件状态", "gametoggle",
        "switchalias", "maiupdate", "maib50", "maiminfo", "maiginfo", "mailine",
        "chub30", "chuminfo", "chusearch", "chuid", "b50", "minfo", "ginfo", "分数线",
        "查歌", "id", "ranking", "myranking", "maisearch", "maibase", "maibpm",
        "maiartist", "maicharter", "maiid", "maiguess", "maiguesspic", "maiguessreset",
        "maiguesstoggle", "maitable", "mairise", "aliasupdate", "aliasadd", "aliaslocal",
        "aliasvote", "aliasstatus", "aliastoggle", "syncdata",
    }
    assert not (expected - names), f"缺少命令注册: {sorted(expected - names)}"


def test_route_appearance_only_for_self(plugin, monkeypatch):
    import asyncio
    from unittest.mock import Mock
    import astrbot_plugin_hachikei_chunimai.main as main_mod

    async def capture(*args, **kwargs):
        yield kwargs["user_prefs"]

    async def run():
        event = Mock()
        event.get_platform_name.return_value = "test"
        event.get_sender_id.return_value = "42"
        event.get_messages.return_value = []
        await plugin.rt.user_store.set_pref("test:42", "b50_theme", "circle")
        await plugin.rt.user_store.set_pref("test:42", "mai_icon_id", "123")
        monkeypatch.setattr(plugin, "_ready_error", lambda game: None)
        monkeypatch.setattr(main_mod, "lxns_mai_b50_handler", capture)
        await plugin.rt.user_store.set_qq("test:42", "123456")
        for msg in ("ap50", "ap50 123456", "ap50 @someone"):
            event.get_message_str.return_value = msg
            prefs, = [p async for p in plugin._route_b50(event, "maimai", ap_only=True)]
            assert prefs["b50_theme"] == "circle"
            assert ("mai_icon_id" in prefs) == (msg == "ap50")

    asyncio.run(run())
