"""本地预览帮助图渲染，无需启动 AstrBot。

用法：
    python tools/preview_render.py [输出路径]

默认输出到 ./help_preview.png。
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))
if "astrbot_plugin_hachikei_chunimai" not in sys.modules:
    spec = importlib.util.spec_from_file_location(
        "astrbot_plugin_hachikei_chunimai",
        _ROOT / "__init__.py",
        submodule_search_locations=[str(_ROOT)],
    )
    if spec and spec.loader:
        mod = importlib.util.module_from_spec(spec)
        sys.modules["astrbot_plugin_hachikei_chunimai"] = mod
        spec.loader.exec_module(mod)

from astrbot_plugin_hachikei_chunimai.commands.help import HELP_SECTIONS  # noqa: E402
from astrbot_plugin_hachikei_chunimai.render.help import render_help  # noqa: E402


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("help_preview.png")
    img = render_help(HELP_SECTIONS, current_game="maimai", group_game=None)
    img.convert("RGB").save(out)
    print(f"帮助图已生成：{out} ({img.width}x{img.height})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
