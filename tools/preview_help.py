"""离线生成两套帮助图。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from astrbot_plugin_hachikei_chunimai.commands.help import HELP_SECTIONS
from astrbot_plugin_hachikei_chunimai.render.help import render_help

if __name__ == "__main__":
    for game, path in (("maimai", "/tmp/help_preview.png"), ("chunithm", "/tmp/help_chu_preview.png")):
        poster = render_help(HELP_SECTIONS, current_game=game, group_game="maimai")
        poster.save(path)
        print(path, poster.size)
