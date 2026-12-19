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


def test_help_last_row_fits(monkeypatch):
    from PIL import ImageDraw

    rows = []
    original = ImageDraw.ImageDraw.text

    def record(self, xy, text, *args, **kwargs):
        rows.append((text, xy[1]))
        return original(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", record)
    img = render_help(HELP_SECTIONS)
    assert any("ap50" in text for text, _ in rows)
    assert max(y for _, y in rows) + 30 <= img.height
