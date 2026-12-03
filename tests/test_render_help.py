"""帮助图渲染与动态文本生成测试。"""

from astrbot_plugin_hachikei_chunimai.commands.help import HELP_SECTIONS, build_help_text
from astrbot_plugin_hachikei_chunimai.render.help import render_help


def test_help_sections_structure():
    for sec in HELP_SECTIONS.values():
        assert sec.get("emoji")
        assert sec.get("title")
        assert isinstance(sec.get("commands"), list)
        for c in sec["commands"]:
            assert "cmd" in c and "desc" in c


def test_build_help_text_contains_all_titles():
    text = build_help_text("maimai", None)
    for sec in HELP_SECTIONS.values():
        assert sec["title"] in text


def test_render_help_returns_image():
    img = render_help(HELP_SECTIONS, current_game="maimai", group_game=None)
    assert img.width > 0 and img.height > 200


def test_render_help_with_group_game():
    img = render_help(HELP_SECTIONS, current_game="chunithm", group_game="maimai")
    assert img.width > 0
