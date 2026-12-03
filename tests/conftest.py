"""测试夹具：确保仓库无论在任意工作目录/沙盒/CI 下都能作为包 astrbot_plugin_hachikei_chunimai 导入。"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_PKG_NAME = "astrbot_plugin_hachikei_chunimai"


def _ensure_package() -> None:
    if _PKG_NAME in sys.modules:
        return
    # 先尝试通过父目录导入（常规仓库目录名一致时）
    parent = str(_ROOT.parent)
    if parent not in sys.path:
        sys.path.insert(0, parent)
    try:
        __import__(_PKG_NAME)
        return
    except Exception:
        pass
    # 兜底：若工作目录被重命名或在严格沙盒中父目录不可枚举，则直接从 _ROOT 注册包
    spec = importlib.util.spec_from_file_location(
        _PKG_NAME,
        _ROOT / "__init__.py",
        submodule_search_locations=[str(_ROOT)],
    )
    if spec and spec.loader:
        mod = importlib.util.module_from_spec(spec)
        sys.modules[_PKG_NAME] = mod
        spec.loader.exec_module(mod)


_ensure_package()
