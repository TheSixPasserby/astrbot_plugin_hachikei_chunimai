from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from astrbot_plugin_hachikei_chunimai.commands import chu_score, mai_search, mai_score, prober_ext as ext
from astrbot_plugin_hachikei_chunimai.commands.account import AccountService
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore
from astrbot_plugin_hachikei_chunimai.render import song_card as card
from test_prober_ext import Event, rt, run


@pytest.mark.parametrize("game", ["maimai", "chunithm"])
@pytest.mark.parametrize("played", [True, False])
@pytest.mark.parametrize("missing", [True, False])
def test_render(game, played, missing, monkeypatch, tmp_path):
    if missing:
        monkeypatch.setattr(card, "ASSETS_DIR", tmp_path)
    score = UnifiedScore(1, "曲", 3, rate="sssp", achievements=100.53, score=1009000,
                         fc="app", fs="fsdp", full_combo="alljustice", full_chain="fullchain",
                         dx_score=297, max_dx_score=300)
    row = card.SongCardDifficulty(3, "13+", 13.8, 13.91, 14.0, "谱师", {"tap": 100, "total": 100},
                                  score if played else None)
    song = card.SongCardData(game, 1, "超长曲名" * 40, difficulties=[row])
    img = card.render_song_card(song, None if missing else Image.new("RGB", (64, 64)))
    assert img.width == 1120 and img.height > 400
    assert img.getchannel("A").getextrema() == (255, 255)


@pytest.mark.parametrize("oauth", [True, False])
def test_chub50(rt, monkeypatch, oauth):
    render = AsyncMock(return_value="picture")
    monkeypatch.setattr(chu_score, "render_image_async", render)
    rows = [dict(id=i, level_index=3, rating=i, is_new=True) for i in range(25)]
    best = dict(bests=rows*2, selections=rows, new_bests=[] if oauth else rows)
    rt.lxns.oauth_get_bests = rt.lxns.chu_bests = AsyncMock(return_value=best)
    rt.lxns.chu_player_by_fc = rt.lxns.oauth_get_player
    rt.lxns.oauth_get_scores.return_value = rows
    event = Event("chub50" if oauth else "中二b50 42")
    assert run(chu_score.chu_b30_handler(event, rt.lxns, rt.chu_data, lxns_token="mine", qq=42,
                                         cover_cache=rt.chu_covers, b50=True))[0].startswith("pic:")
    sections = render.await_args.args[3]
    assert [(name, len(items)) for name, items in sections] == [("Best 30", 30), ("New 20", 20)]
    assert sections[1][1][0].rating == (24 if oauth else 0)
    assert rt.lxns.oauth_get_scores.await_count == int(oauth)


@pytest.mark.parametrize("game", ["maimai", "chunithm"])
def test_trophy(rt, game):
    rows = [dict(id=i, color="Rainbow", name=f"虹{i}", description="完成全曲") for i in range(22)]
    fetch = AsyncMock(return_value={"trophies": rows})
    setattr(rt.lxns, "chu_trophy_list" if game == "chunithm" else "mai_trophy_list", fetch)
    for page in (1, 2):
        cmd = "中二查称号" if game == "chunithm" else "查称号"
        text = run(ext.collection_handler(Event(f"{cmd} 虹 {page}"), rt, game=game, trophies=True))[0]
        assert "彩虹" in text and "完成全曲" in text and ("#21 " in text) == (page == 2)
    fetch.assert_awaited_once()


@pytest.mark.parametrize("chu", [True, False])
def test_icon_picker(rt, chu):
    rows = [dict(id=12, name="高瀬 梨緒"), dict(id=19, name="高瀬 春")]
    fetch = AsyncMock(return_value={"characters" if chu else "icons": rows})
    setattr(rt.lxns, "chu_character_list" if chu else "mai_icon_list", fetch)
    svc = AccountService(rt.user_store, rt.group_store, {}, rt.lxns, runtime=rt)
    prefix = "chu " if chu else ""
    assert "#12" in run(ext.collection_handler(Event(f"头像列表 {prefix}梨 1"), rt))[0]
    assert "#19" in run(svc.set_icon(Event(f"设置头像 {prefix}高瀬")))[0]
    assert not rt.user_store.get_prefs("qq:1")
    run(svc.set_icon(Event(f"设置头像 {prefix}梨緒")))
    assert rt.user_store.get_pref("qq:1", "chu_character_id" if chu else "mai_icon_id") == "12"
    fetch.assert_awaited_once()


def test_fit_range(rt):
    rt.music_data.music_list[0].stats[3].fit_diff = 13.8
    text = run(ext.fit_ds_handler(Event("拟合定数查歌 13.8 14"), rt))[0]
    assert text.index("13.80 (13.7) +0.10") < text.index("14.00")
    assert "用法" in run(ext.fit_ds_handler(Event("拟合定数查歌 15 13"), rt))[0]


def test_card_routes(rt):
    for fn, cmd, mgr in [(mai_search.mai_query_by_id_handler, "id 10001", rt.music_data),
                         (mai_search.mai_search_music_handler, "查歌 Test0", rt.music_data),
                         (chu_score.chu_id_handler, "chuid 1", rt.chu_data)]:
        assert run(fn(Event(cmd), mgr, cover_cache=rt.mai_covers))[0].startswith("pic:")
        assert "Test" in run(fn(Event(cmd), mgr))[0]
    rt.mai_covers.get.side_effect = OSError
    assert "Test" in run(mai_search.mai_query_by_id_handler(Event("id 10001"), rt.music_data,
                                                           cover_cache=rt.mai_covers))[0]


def test_personal_cards(rt):
    record = NS(song_id=10001, level_index=3, title="Test0", ds=13.7, achievements=100.2)
    api = NS(query_player_record=AsyncMock(return_value=[record]))
    opts = dict(cover_cache=rt.mai_covers, ds_history=rt.ds_history, qq=42)
    event = Event("minfo 10001")
    assert run(mai_score.mai_minfo_handler(event, api, rt.music_data, token="mine", **opts))[0].startswith("pic:")
    assert run(mai_score.lxns_mai_minfo_handler(event, rt.lxns, music_data=rt.music_data,
                                               lxns_token="mine", **opts))[0].startswith("pic:")
    assert run(chu_score.chu_minfo_handler(Event("chuminfo 1"), rt.lxns, rt.chu_data,
                                          lxns_token="mine", **opts))[0].startswith("pic:")


def test_chub50_from_library_version(rt, monkeypatch):
    render = AsyncMock(return_value="picture")
    monkeypatch.setattr(chu_score, "render_image_async", render)
    rt.lxns.oauth_get_bests = AsyncMock(return_value={"bests": [], "new_bests": []})
    rt.chu_data.songs[1].version = "X-VERSE-X"
    run(chu_score.chu_b30_handler(Event("chub50"), rt.lxns, rt.chu_data, qq=42, lxns_token="mine",
                                  cover_cache=rt.chu_covers, b50=True))
    old, new = render.await_args.args[3]
    assert old[1] == [] and new[1][0].rating == 15.75


def test_card_metadata(rt):
    from astrbot_plugin_hachikei_chunimai.commands.song_card import build_card

    history = NS(get_history=lambda *_: NS(rows=[NS(diff_index=3, jp_ds=14.2)]))
    song = rt.music_data.music_list[0]
    row = build_card(song, rt.music_data, "maimai", [dict(id=1, level_index=3)], history).difficulties[3]
    assert (row.jp_ds, row.fit_diff, row.notes["break"], row.score.max_dx_score) == (14.2, 14, 0, 300)
    chu = rt.chu_data.songs[1]
    chu.difficulties[0].update(notes=dict(tap=10, air=2, flick=3), note_designer="谱师")
    row = build_card(chu, rt.chu_data, "chunithm", [], history).difficulties[0]
    assert row.notes["total"] == 15 and row.charter == "谱师"
