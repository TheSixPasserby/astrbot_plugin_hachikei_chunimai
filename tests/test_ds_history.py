import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from astrbot_plugin_hachikei_chunimai.commands import prober_ext as ext
from astrbot_plugin_hachikei_chunimai.commands.mai_table import mai_rating_table_handler
from astrbot_plugin_hachikei_chunimai.commands.nlp import NlpService
from astrbot_plugin_hachikei_chunimai.core.context import PluginRuntime
from astrbot_plugin_hachikei_chunimai.data.ds_history import (
    CHU,
    MAI,
    DSHistoryManager,
    _convert,
    compact_columns,
)
from astrbot_plugin_hachikei_chunimai.render.ds_history import render_ds_history_card
from PIL import Image


@pytest.fixture
def rt(tmp_path):
    runtime = PluginRuntime(NS(), {}, tmp_path)
    runtime.mai_covers = runtime.chu_covers = None
    return runtime


def event(text):
    e = NS(
        get_message_str=lambda: text,
        get_group_id=lambda: "",
        get_sender_id=lambda: "1",
        get_platform_name=lambda: "qq",
        plain_result=str,
        message=str,
        base64_image=str,
    )
    e.make_result = lambda: e
    return e


def run(gen):
    async def collect():
        return [r async for r in gen]

    result = asyncio.run(collect())
    assert len(result) == 1
    return result[0]


@pytest.mark.parametrize(
    "game,count,n,sid", [(MAI, 1881, 28, "8"), (CHU, 1823, 7, "2184")]
)
def test_bundles(rt, game, count, n, sid):
    m = rt.ds_history
    d = m.load(game)
    assert len(d["songs"]) == count and len(d["versions"]) == n
    h = m.get_history(game, sid)
    assert all(len(c.short_name) <= 5 for c in h.columns)
    assert [c.is_jp_ahead for c in h.columns] == [False] * (len(h.columns) - 2) + [
        True,
        True,
    ]
    assert h.columns[-3].is_cn_current
    if game == MAI:
        assert h.rows[1].deltas[-1] == 0.7
        assert h.rows[3].cn_ds == 12.4
        assert h.columns[0].name == "maimai"
    else:
        assert h.rows[3].values == [15, 15, 15.2, 15.3, 15.4, 15.4, 15.4]
        assert h.rows[3].deltas == [None, 0, 0.2, 0.1, 0.1, 0, 0]
        assert m.get_history(game, "2490").rows[3].jp_ds is None
        assert m.get_jp_latest_ds(game, "2490", 3) is None


def test_compact():
    rows = [NS(values=[4] * 6 + [5] * 7), NS(values=[None] * 3 + [6] * 10)]
    assert compact_columns(range(13), rows, 10) == [0, 3, 6, 10, 11, 12]
    assert compact_columns(range(10), rows, 7) == list(range(10))
    assert compact_columns(range(13), [NS(values=list(range(13)))], 10) == [
        0,
        *range(4, 13),
    ]


def test_lookup_live_and_new(rt):
    m = rt.ds_history
    assert m.get_jp_latest_ds(MAI, "1663", 3) == 14.7
    assert m.get_history(MAI, "999999", title="ＴＲＵＥ love SONG").song_id == "8"
    live = NS(
        id="11663",
        title="系ぎて",
        ds=[7, 10, 13, 14.9],
        basic_info=NS(artist="A", genre="G", bpm=180),
    )
    h = m.get_history(MAI, live.id, live)
    assert h.artist == "A" and h.rows[3].values[-3:] == [14.9, 14.7, 14.7]
    live.id, live.title = "999999", "New track"
    assert m.get_history(MAI, live.id, live).rows[3].values == [14.9, None, None]
    assert m.get_jp_latest_ds(MAI, "11663", 3) == 14.7


@pytest.mark.parametrize("game,sid", [(MAI, "11663"), (CHU, "2184")])
@pytest.mark.parametrize("missing", [True, False])
def test_render(rt, game, sid, missing, tmp_path):
    card = ext.history_card_data(rt.ds_history.get_history(game, sid))
    card.title = "長いタイトル" * 25
    img = (
        render_ds_history_card(card, None, assets_dir=tmp_path)
        if missing
        else render_ds_history_card(card, Image.new("RGB", (200, 200)))
    )
    assert img.mode == "RGB" and img.size == (1160, 536 + 80 * len(card.rows))


@pytest.mark.parametrize(
    "game,query,title",
    [
        (MAI, "定数历史 8", "True Love Song"),
        (CHU, "中二定数历史 2184", "ENDYMION"),
        (MAI, "maids 1663", "系ぎて"),
        (CHU, "chuds ENDYMION", "ENDYMION"),
    ],
)
def test_commands(rt, monkeypatch, game, query, title):
    monkeypatch.setattr(ext, "render_image_async", AsyncMock(return_value=None))
    assert title in run(ext.ds_history_handler(event(query), rt, game=game))


def test_alias_and_candidates(rt, monkeypatch):
    rt.music_data.music_list.append(NS(id="8", title="True Love Song", ds=[]))
    rt.music_data.alias_list.append(NS(SongID=8, Alias=["曲目昵称"]))
    monkeypatch.setattr(ext, "render_image_async", AsyncMock(return_value="IMAGE"))
    assert run(ext.ds_history_handler(event("maids 曲目昵称"), rt, game=MAI)) == "IMAGE"
    assert "请用 ID" in run(ext.ds_history_handler(event("maids love"), rt, game=MAI))


@pytest.mark.parametrize(
    "query,part",
    [
        ("8定数历史", "True Love Song"),
        ("中二2184定数历史", "ENDYMION"),
        ("日服14+定数表", "MAGiCAL"),
        ("中二日服14+定数表", "Mate Plus"),
        ("中二日服14+定数表 2", "第2页"),
    ],
)
def test_nlp(rt, query, part, monkeypatch):
    monkeypatch.setattr(ext, "render_image_async", AsyncMock(return_value=None))
    assert part in run(NlpService(rt).handle(event(query)))


def test_tables(rt):
    for text in ["maitable 日服 14+", "舞萌定数表 jp 14+"]:
        result = run(mai_rating_table_handler(event(text), rt.music_data, rt=rt))
        assert "日服最新 (MAGiCAL)" in result and "11663 系ぎて" in result
    result = run(ext.chu_ds_table_handler(event("中二定数表 日服 14+"), rt))
    assert "日服最新 (Mate Plus)" in result and "共 253 张" in result
    for game, start in [(MAI, 14.6), (CHU, 14.5)]:
        charts = rt.ds_history.list_jp_ds_charts(game, "14+")
        assert min(x["ds"] for x in charts) == start
        assert max(x["ds"] for x in charts) == 14.9


def test_refresh_cache(rt, tmp_path, monkeypatch):
    from astrbot_plugin_hachikei_chunimai.core.http import BaseHTTPClient

    class Response:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        def raise_for_status(self):
            pass

        async def json(self, **kwargs):
            return [{"id": "2184", "title": "ENDYMION", "lev_mas_i": "15.6"}]

    monkeypatch.setattr(
        BaseHTTPClient,
        "_get_session",
        AsyncMock(return_value=NS(get=lambda *a, **k: Response())),
    )
    assert asyncio.run(rt.ds_history.refresh_from_remote()) == {MAI: False, CHU: True}
    assert DSHistoryManager(tmp_path).get_history(CHU, "2184").rows[3].values[-2:] == [
        15.4,
        15.6,
    ]
    raw = {
        "8": {
            "name": "True Love Song",
            "ds": [{"maimai": 4, "maimai PLUS": 4, "maimai でらっくす MAGiCAL": 5}],
        }
    }
    assert _convert(MAI, rt.ds_history.load(MAI), raw)["songs"]["8"]["c"] == [
        [[0, 4], [27, 5]]
    ]


def test_default_game_and_chu_live(rt, monkeypatch):
    from astrbot_plugin_hachikei_chunimai.data.chu_data import ChuSong

    rt.resolve_game = lambda _: CHU
    rt.chu_data.songs[2184] = ChuSong(
        {
            "id": 2184,
            "title": "ENDYMION",
            "artist": "A",
            "difficulties": [{"difficulty": 3, "level_value": 15.3}],
        }
    )
    rt.chu_data.aliases[2184] = ["月神"]
    render = AsyncMock(return_value="IMAGE")
    monkeypatch.setattr(ext, "render_image_async", render)
    assert run(NlpService(rt).handle(event("月神定数历史"))) == "IMAGE"
    card = render.await_args.args[1]
    assert card.rows[3].values[-3:] == [15.3, 15.4, 15.4]
    assert "Mate Plus" in run(NlpService(rt).handle(event("日服14+定数表")))


def test_refresh_is_admin_only(rt):
    rt.ds_history.refresh_from_remote = AsyncMock(return_value={MAI: True, CHU: False})
    e = event("更新定数历史")
    assert "仅管理员" in run(ext.refresh_ds_history_handler(e, rt))
    rt.ds_history.refresh_from_remote.assert_not_awaited()
    rt.admin_ids = ["1"]
    result = run(ext.refresh_ds_history_handler(e, rt))
    assert "舞萌更新成功" in result and "中二更新失败" in result


@pytest.mark.parametrize("game", [MAI, CHU])
def test_jp_only_and_retired(rt, game):
    manager = rt.ds_history
    d = manager.load(game)
    last = len(d["versions"]) - 1
    d["songs"]["999997"] = {
        "t": "JP only",
        "l": last,
        "c": [[], [], [], [[last, 14.8]], []],
    }
    d["songs"]["999998"] = {
        "t": "Retired",
        "l": last - 1,
        "c": [[], [], [], [[last - 1, 14.8]], []],
    }
    ids = {c["song_id"] for c in manager.list_jp_ds_charts(game, "14+")}
    assert "999997" in ids and "999998" not in ids
    h = manager.get_history(game, "999997")
    assert h.rows[3].cn_ds is None and h.rows[3].jp_ds == 14.8
