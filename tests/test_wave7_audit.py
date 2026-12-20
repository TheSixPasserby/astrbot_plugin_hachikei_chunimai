"""双主题渲染、自然语言边界与生命周期回归。"""

import ast
import asyncio
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from PIL import Image, ImageDraw

from astrbot_plugin_hachikei_chunimai.commands import nlp, prober_ext
from astrbot_plugin_hachikei_chunimai.commands.help import HELP_SECTIONS
from astrbot_plugin_hachikei_chunimai.core.context import PluginRuntime
from astrbot_plugin_hachikei_chunimai.render import help as poster, plate_preview as plates
from astrbot_plugin_hachikei_chunimai.render.ds_history import (
    DSHistoryCardData, HistoryColumn, HistoryRow, render_ds_history_card,
)
from astrbot_plugin_hachikei_chunimai.render.song_card import (
    SongCardData, SongCardDifficulty, render_song_card,
)


def test_command_contract():
    tree = ast.parse((Path(__file__).parents[1] / "main.py").read_text("utf-8"))
    handlers = [f for f in ast.walk(tree) if any(
        isinstance(d, ast.Call) and isinstance(d.func, ast.Name) and d.func.id == "command"
        for d in getattr(f, "decorator_list", [])
    )]
    assert len(handlers) == 110
    for f in handlers:
        assert isinstance(f, ast.AsyncFunctionDef) and any(isinstance(n, ast.Yield) for n in ast.walk(f)), f.name
        assert re.search("[一-龥]", ast.get_docstring(f) or ""), f.name


def test_removed_queue_commands():
    source = (Path(__file__).parents[1] / "main.py").read_text("utf-8")
    removed = re.compile(r"""机厅|排[卡]|arcade|['"]j['"]""", re.I)
    assert not removed.search(source)
    assert not removed.search(str(HELP_SECTIONS))


@pytest.mark.parametrize("game", ["maimai", "chunithm"])
def test_plates(game, monkeypatch, tmp_path):
    def samples():
        yield plates.render_plate_card("晓将", 1, None, "测试", game=game)
        yield plates.render_plate_gallery("图鉴", [(1, "晓将", "", None)], game=game)

    real = list(samples())
    monkeypatch.setattr(plates, "ASSETS_DIR", tmp_path)
    for img, fallback in zip(real, samples()):
        assert img.size == fallback.size
        assert img.crop((0, 0, 16, 80)).tobytes() != fallback.crop((0, 0, 16, 80)).tobytes()
        assert img.getchannel("A").getextrema() == fallback.getchannel("A").getextrema() == (255, 255)


@pytest.mark.parametrize("game", ["maimai", "chunithm"])
def test_jp_pills(game, monkeypatch):
    labels = []
    original = ImageDraw.ImageDraw.text

    def record(self, xy, text, *args, **kwargs):
        if text.startswith("JP"):
            labels.append(text)
        return original(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", record)
    rows = [SongCardDifficulty(3, "14", 14, jp_ds=v) for v in (14.2, 13.9, 14.04)]
    img = render_song_card(SongCardData(game, 1, "标题", difficulties=rows))
    up, down = (img.getpixel((513, y)) for y in (332, 489))
    assert up[0] > up[2] and down[2] > down[0]
    assert "+0.2 ↑" in labels[0] and "-0.1 ↓" in labels[1] and labels[2].strip() == "JP  14.0"


def test_dark_history():
    cols = [HistoryColumn(s, s, i == 1, i == 2) for i, s in enumerate("ABC")]
    row = HistoryRow(3, "MAS", [14, 14.2, 14.1], [None, .2, -.1], 14.2, 14.1)
    img = render_ds_history_card(DSHistoryCardData("chunithm", "1", "测试", "", "", "", "", cols, [row], ""))
    rose, blue = (img.getpixel((x, 440)) for x in (546, 852))
    assert rose[0] > rose[2] and blue[2] > blue[0]
    assert max(*rose[:3], *blue[:3]) < 145 and img.mode == "RGB"


@pytest.mark.parametrize("game", ["maimai", "chunithm"])
def test_poster_bounds(game, monkeypatch):
    original = poster.truncate_text
    seen = set()

    def check(draw, text, font, limit):
        assert original(draw, text, font, limit) == text, text
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font, anchor="lm")
        assert right - left <= limit + 2 and -18 <= top < bottom <= 18, text
        seen.add(text)
        return text

    panels = []
    draw_panel = poster.draw_frosted_panel

    def record_panel(image, box, **kwargs):
        panels.append(box)
        return draw_panel(image, box, **kwargs)

    monkeypatch.setattr(poster, "draw_frosted_panel", record_panel)
    monkeypatch.setattr(poster, "truncate_text", check)
    img = poster.render_help(HELP_SECTIONS, game)
    assert img.width == 1360
    cards = panels[1:-1]  # 排除页眉和页脚
    assert len(cards) == len(HELP_SECTIONS) == 7
    columns = sorted({box[0] for box in cards})
    assert len(columns) == 2
    for x in columns:
        column = [box for box in cards if box[0] == x]
        assert all(b[1] - a[3] == 20 for a, b in zip(column, column[1:]))
        assert column[-1][3] == panels[-1][1] - 22
    assert {c["cmd"] for section in HELP_SECTIONS.values() for c in section["commands"]} <= seen


def event(text):
    e = SimpleNamespace(get_group_id=lambda: "", get_sender_id=lambda: "1", get_platform_name=lambda: "qq",
                        get_message_str=lambda: text, plain_result=str, base64_image=lambda data: "image")
    e.make_result = lambda: e
    return e


def collect(gen):
    async def run():
        return [item async for item in gen]
    return asyncio.run(run())


@pytest.fixture
def rt(tmp_path):
    return PluginRuntime(SimpleNamespace(), {}, tmp_path)


@pytest.mark.parametrize("game,kind", [("maimai", "icon"), ("chunithm", "character")])
def test_avatar_pages(rt, game, kind, monkeypatch):
    rows = [dict(id=i, name="名称") for i in range(13)]
    monkeypatch.setattr(prober_ext, "find_collection", AsyncMock(return_value=rows))
    cache = "mai_covers" if game == "maimai" else "chu_covers"
    fetch = getattr(rt, cache).get_image_url = AsyncMock(return_value=Image.new("RGB", (50, 50)))
    assert collect(prober_ext.collection_handler(event("头像列表 2"), rt, game=game)) == ["image"]
    fetch.assert_awaited_once()
    assert fetch.await_args.args[0].endswith(f"/{game}/{kind}/12.png")
    setattr(rt, cache, None)
    assert "#12 名称" in collect(prober_ext.collection_handler(event("头像列表"), rt, game=game))[0]


def test_chat(rt):
    svc = nlp.NlpService(rt)
    rt.get_qq = Mock(side_effect=AssertionError)
    for text in ("看一下项目进度", "牌子进度", "我想了解定数历史", "明天更新定数历史", "日服定数表",
                 "能看看日服14+定数表吗", "中二还没完成表", "中二明天未完成表", "/晓将进度",
                 "中二完成表", "更新定数历史", "今天的晓将进度"):
        assert collect(svc.handle(event(text))) == [], text


def test_routes(rt, monkeypatch):
    svc = nlp.NlpService(rt)

    async def route(e, *args, **kwargs):
        yield kwargs.get("game", "maimai"), kwargs.get("unfinished", False)

    async def chu_table(e, runtime, arg):
        yield arg

    monkeypatch.setattr(prober_ext, "chu_ds_table_handler", chu_table)
    assert collect(svc.handle(event("中二日服14+定数表 2"))) == ["日服14+ 2"]
    for name in ("ds_history_handler", "completion_table_handler"):
        monkeypatch.setattr(prober_ext, name, route)
    monkeypatch.setattr(nlp, "mai_plate_progress_handler", route)
    monkeypatch.setattr(nlp, "mai_rating_table_handler", route)
    for text in ("晓将进度", "晓将完成表", "日服14+定数表", "舞萌8定数历史"):
        assert collect(svc.handle(event(text))) == [("maimai", False)]
    for text in ("中二2184定数历史", "中二VERSE全SSS完成表", "中二13+AJC未完成表"):
        assert collect(svc.handle(event(text))) == [("chunithm", "未完成" in text)]


def test_cleanup(rt, monkeypatch):
    rt.qr_sync = AsyncMock()
    services = [rt.mai_covers, rt.chu_covers, rt.qqbot_panel, rt.api, rt.lxns, rt.qr_sync]
    for service in services:
        service.close = AsyncMock()
    rt.music_data.guess_manager.cancel_all = Mock()
    client = AsyncMock()
    client.fetch.side_effect = TimeoutError
    monkeypatch.setattr("astrbot_plugin_hachikei_chunimai.data.ds_history.DSHistoryClient", Mock(return_value=client))
    asyncio.run(rt.ds_history.refresh_from_remote())
    client.close.assert_awaited_once()
    asyncio.run(rt.close())
    rt.music_data.guess_manager.cancel_all.assert_called_once()
    for service in services:
        service.close.assert_awaited_once()
