import asyncio
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from astrbot_plugin_hachikei_chunimai.clients.lxns import LxnsAPI
from astrbot_plugin_hachikei_chunimai.commands import prober_ext as ext
from astrbot_plugin_hachikei_chunimai.commands.account import AccountService
from astrbot_plugin_hachikei_chunimai.commands.nlp import NlpService
from astrbot_plugin_hachikei_chunimai.data.filters import parse_mai_filter
from astrbot_plugin_hachikei_chunimai.data.plates import (
    MAI_VERSION_PLATE_IDS, resolve_mai_plate_id, resolve_chu_trophy_banner, search_catalog,
)
from astrbot_plugin_hachikei_chunimai.render import completion
from astrbot_plugin_hachikei_chunimai.render.plate_preview import render_plate_card, render_plate_gallery
from test_prober_ext import Event, rt, run


@pytest.mark.parametrize("game,kind", [
    ("mai", "plate"), ("mai", "icon"), ("mai", "frame"), ("mai", "trophy"),
    ("chu", "plate"), ("chu", "trophy"), ("chu", "character"),
])
def test_public_catalog(game, kind):
    client = LxnsAPI()
    client._public_get = AsyncMock(return_value={})
    asyncio.run(getattr(client, f"{game}_{kind}_list")())
    prefix = "maimai" if game == "mai" else "chunithm"
    key = "trophies" if kind == "trophy" else kind+"s"
    assert client._public_get.await_args.args[:2] == (f"/{prefix}/{kind}/list", key)


@pytest.mark.parametrize("names,pid", [
    ("真极 真極", 6101), ("晓将 暁将", 6117), ("樱神 櫻神", 6126),
    ("堇舞舞 菫舞舞", 6135), ("辉将 輝将", 6145), ("霸者 覇者", 6148),
    ("舞极", 6149), ("舞将", 6150), ("舞神", 6151), ("舞舞舞", 6152),
    ("华极 華極", 109101), ("镜将 鏡将", 559102), ("彩将", 609102),
    ("彩舞舞", 609104), ("环极 丸极", 659101), ("环神", 659103), ("圆舞舞", 709104),
])
def test_version_names(names, pid):
    for name in names.split():
        assert MAI_VERSION_PLATE_IDS[name] == pid
        assert resolve_mai_plate_id(name) == (pid, name)
        q = parse_mai_filter(name)
        assert not q.unmatched
        assert resolve_mai_plate_id("", versions=q.versions, plate_goal=q.plate_goal)[0] == pid


def test_search():
    rows = [dict(id=7, name="暁将", description="ORANGE PLUS"), dict(id=8, name="7sRef")]
    for keyword in ("7", "晓将", "orange"):
        assert search_catalog(rows, keyword) == rows[:1]
    assert search_catalog(rows, "Sre") == rows[1:]
    assert search_catalog(rows, "", 1) == rows[:1]
    assert resolve_mai_plate_id("不存在") == (None, "")


@pytest.mark.parametrize("goals,tier", [
    ("AJC 理论 alljusticecritical", "rainbow"), ("AJ alljustice SSS+", "platinum"),
    ("SSS FC fullcombo", "gold"), ("SS+ SS S+ S", "silver"), ("clear", "copper"),
])
def test_tiers(goals, tier):
    for goal in goals.split():
        assert resolve_chu_trophy_banner("VERSE"+goal)[1] == tier
        assert resolve_chu_trophy_banner("", goal=goal, level_range=("14+",))[0].startswith("[14+]")
    assert resolve_chu_trophy_banner("X-VERSE-X") == ("[X-VERSE-X] 版本完成表", "copper")


def test_render(monkeypatch, tmp_path):
    img = Image.new("RGB", (720, 116), "red")
    table = completion.render_completion_table("晓将", "P", [], {}, plate_image=img)
    assert table.getpixel((200, 100)) == (255, 0, 0, 255)
    card = render_plate_card("晓将", 6117, img, "条件"*80)
    assert card.getpixel((400, 150))[:3] == (255, 0, 0)
    gallery = render_plate_gallery("图鉴", [(1, "测试", "", None), (2, "晓将", "", img)]*7)
    assert gallery.getpixel((700, 155))[:3] == (255, 0, 0)
    assert gallery.height == 115+6*204
    for missing in (False, True):
        if missing:
            monkeypatch.setattr(completion, "_ASSETS_DIR", tmp_path)
        table = completion.render_completion_table("中二", "P", [], {}, game="chunithm",
                                                   trophy_banner=("全曲", "gold"))
        assert table.getchannel("A").getextrema() == (255, 255)


def test_picker(rt):
    rt.lxns.chu_plate_list = AsyncMock(return_value={"plates": [dict(id=9, name="7sRef")]})
    service = AccountService(rt.user_store, rt.group_store, {}, rt.lxns)
    for name, key, value in [("晓将", "mai", "6117"), ("彩神", "mai", "609103"),
                             ("chu 7sre", "chu", "9"), ("chu 默认", "chu", "")]:
        assert run(service.set_plate(Event("设置牌子 "+name)))
        assert rt.user_store.get_pref("qq:1", key+"_plate_id") == value
    service.cover_cache = rt.mai_covers
    service.cover_cache.get_image_url = AsyncMock(return_value=Image.new("RGB", (720, 116)))
    assert run(service.set_plate(Event("设置牌子 晓将")))[0].startswith("pic:")


def test_browser(rt):
    rt.lxns.mai_plate_list = AsyncMock(side_effect=TimeoutError)
    fetch = rt.mai_covers.get_image_url = AsyncMock(return_value=Image.new("RGB", (720, 116)))
    assert run(ext.plate_info_handler(Event("查牌子 晓将"), rt))[0].startswith("pic:")
    assert fetch.await_args.args[0].endswith("/maimai/plate/6117.png")
    assert run(ext.plate_info_handler(Event("牌子列表 2"), rt))[0].startswith("pic:")
    assert fetch.await_count == 13
    rt.lxns.mai_plate_list.assert_awaited_once()
    rt.chu_covers = None
    rt.lxns.chu_plate_list = AsyncMock(return_value={"plates": [dict(id=3, name="七星")]})
    assert "七星" in run(ext.plate_info_handler(Event("中二牌子列表 七星"), rt, game="chunithm"))[0]


def test_completion(rt, monkeypatch):
    render = AsyncMock(return_value="ok")
    monkeypatch.setattr(ext, "render_image_async", render)
    rt.mai_covers.get_image_url = AsyncMock(return_value=Image.new("RGB", (720, 116)))
    run(NlpService(rt).handle(Event("晓将完成表")))
    assert render.await_args.kwargs["plate_image"].size == (720, 116)
    for text in ("中二SUN PLUS全SSS完成表", "SUN PLUS全SSS完成表", "中二13+AJC未完成表"):
        assert run(NlpService(rt).handle(Event(text))) == ["pic:ok"]
        assert render.await_args.kwargs["trophy_banner"][1] == ("rainbow" if "AJC" in text else "gold")
    assert not run(NlpService(rt).handle(Event("中二明天能不能做完完成表")))
    for cmd in ("中二完成表", "中二未完成表", "中二牌子完成表", "中二称号完成表"):
        assert "称号" in run(ext.completion_table_handler(Event(cmd), rt, game="chunithm"))[0]


def test_plate_pagination(rt, monkeypatch):
    render = AsyncMock(return_value="ok")
    monkeypatch.setattr(ext, "render_image_async", render)
    rt.music_data.music_list *= 13
    rt.mai_covers.get_image_url = AsyncMock(return_value=Image.new("RGB", (720, 116)))
    assert run(ext.completion_table_handler(Event("完成表 晓将 第2页"), rt)) == ["pic:ok"]
    assert "第2页" in render.await_args.args[1]
    assert render.await_args.kwargs["total_count"] == 260
    assert render.await_args.kwargs["plate_image"].size == (720, 116)
    assert sum(len(row) for _, row in render.await_args.args[3]) == 20


@pytest.mark.parametrize("prefix,year", [("镜", 2025), ("彩", 2026), ("环", 2027), ("圆", 2027)])
def test_cn_plate_year(prefix, year):
    labels = parse_mai_filter(prefix+"将").version_labels
    assert [v for v in labels if v.startswith("舞萌DX ")] == [f"舞萌DX {year}"]


def test_picker_ambiguous(rt):
    rt.lxns.mai_plate_list = AsyncMock(return_value={"plates": [
        dict(id=200401, name="7sRefちほー"), dict(id=250401, name="7sRefちほー2")
    ]})
    service = AccountService(rt.user_store, rt.group_store, {}, rt.lxns)
    result = run(service.set_plate(Event("设置牌子 7sRef")))[0]
    assert "200401" in result and "250401" in result
    assert not rt.user_store.get_pref("qq:1", "mai_plate_id")
