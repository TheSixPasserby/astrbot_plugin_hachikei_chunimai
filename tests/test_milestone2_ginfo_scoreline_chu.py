"""Milestone 2 测试：2027 高清 ginfo 卡、真实加权双游戏分数线、落雪版牌/等级进度、中二多维搜歌。"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from PIL import Image

from astrbot_plugin_hachikei_chunimai.commands.chu_score import (
    chu_score_line_handler,
    chu_search_artist_handler,
    chu_search_base_handler,
    chu_search_bpm_handler,
    chu_search_charter_handler,
    compute_chu_score_line,
)
from astrbot_plugin_hachikei_chunimai.commands.mai_score import (
    compute_mai_score_line,
    mai_ginfo_handler,
    mai_score_line_handler,
)
from astrbot_plugin_hachikei_chunimai.commands.mai_table import (
    mai_level_progress_handler,
    mai_plate_progress_handler,
)
from astrbot_plugin_hachikei_chunimai.data.chu_data import ChuDataManager, ChuSong
from astrbot_plugin_hachikei_chunimai.core.models import (
    BasicInfo,
    Chart,
    Stats,
    Music,
    Notes1,
)
from astrbot_plugin_hachikei_chunimai.data.mai_data import MusicDataManager
from astrbot_plugin_hachikei_chunimai.render import ginfo as ginfo_mod


class _Ev:
    def __init__(self, msg: str) -> None:
        self._msg = msg

    def get_message_str(self) -> str:
        return self._msg

    def plain_result(self, text: str):
        return SimpleNamespace(kind="plain", text=text)

    def make_result(self):
        return SimpleNamespace(base64_image=lambda b64: SimpleNamespace(kind="image", b64=b64))

    def chain_result(self, chain):
        return SimpleNamespace(kind="chain", chain=chain)


def _collect(gen):
    async def _run():
        return [item async for item in gen]

    return asyncio.run(_run())


def _sample_mai_mgr(tmp_path) -> MusicDataManager:
    mgr = MusicDataManager(api=None, data_dir=tmp_path)
    music = Music(
        id="834",
        title="PANDORA PARADOXXX",
        type="SD",
        ds=[7.7, 10.7, 13.9, 14.9, 15.0],
        level=["7+", "10+", "13+", "14+", "15"],
        cids=[1, 2, 3, 4, 5],
        charts=[
            Chart(notes=Notes1(tap=400, hold=50, slide=30, brk=20), charter="譜面-100号")
            for _ in range(5)
        ],
        basic_info=BasicInfo(
            title="PANDORA PARADOXXX",
            artist="削除",
            genre="maimai",
            bpm=150,
            release_date="",
            **{"from": "maimai FiNALE", "is_new": False},
        ),
        stats=[
            Stats(
                cnt=12345,
                diff="14+",
                fit_diff=14.96,
                avg=98.45,
                avg_dx=2610.5,
                std_dev=2.14,
                dist=[5, 8, 12, 20, 40, 80, 120, 200, 450, 700, 950, 1100, 1500, 1200],
                fc_dist=[4000, 800, 500, 300, 120],
            )
            for _ in range(5)
        ],
    )
    mgr.music_list.append(music)
    return mgr


def _sample_chu_mgr(tmp_path) -> ChuDataManager:
    mgr = ChuDataManager(lxns=None, data_dir=tmp_path)  # type: ignore[arg-type]
    song = ChuSong({
        "id": 2184,
        "title": "ENDYMION",
        "artist": "fallen shepherd ft. RabbiTon Strings",
        "genre": "VARIETY",
        "bpm": 440,
        "version": 20000,
        "difficulties": [
            {"difficulty": 2, "level": "14", "level_value": 14.5, "note_designer": "Luxizhel", "notes": {"total": 2000}},
            {"difficulty": 3, "level": "15", "level_value": 15.4, "note_designer": "Revo@LC", "notes": {"total": 2500}},
        ],
    })
    mgr.songs[song.id] = song
    return mgr


def test_mai_weighted_score_line_exact():
    # tap=400, hold=50(*2=100), slide=30(*3=90), brk=20(*5=100) => base_weight=690, total=500
    notes = Notes1(tap=400, hold=50, slide=30, brk=20)
    calc = compute_mai_score_line(notes, 100.5)
    assert calc["total_notes"] == 500
    assert calc["base_weight"] == 690
    assert abs(calc["gap"] - 0.5) < 1e-9
    assert abs(calc["tap_great_loss"] - 20.0 / 690) < 1e-9
    assert calc["max_tap_great"] == int(0.5 / (20.0 / 690))
    assert abs(calc["break_50_loss"] - 0.25 / 20) < 1e-9
    assert calc["max_break_50"] == 40


def test_mai_score_line_handler_supports_rank_shorthand(tmp_path):
    mgr = _sample_mai_mgr(tmp_path)
    out = _collect(mai_score_line_handler(_Ev("分数线 sss+ 834 紫 文字"), mgr))
    assert len(out) == 1
    assert "100.5000%" in out[0].text
    assert "允许 TAP GREAT" in out[0].text
    assert "BREAK (20个)" in out[0].text


def test_chu_score_line_exact_and_handler(tmp_path):
    calc = compute_chu_score_line(2500, 1007500)
    # gap = 2500, 1 JUSTICE = 10000/2500 = 4.0 -> 625 JUSTICE
    assert calc["gap"] == 2500
    assert abs(calc["justice_loss"] - 4.0) < 1e-9
    assert calc["max_justice"] == 625
    assert calc["max_attack"] == int(2500 / (510000 / 2500))

    mgr = _sample_chu_mgr(tmp_path)
    out = _collect(chu_score_line_handler(_Ev("中二分数线 sss ENDYMION 紫 文字"), mgr))
    assert len(out) == 1
    assert "1,007,500" in out[0].text
    assert "允许 JUSTICE: ≤ 625" in out[0].text


def test_ginfo_card_render_and_missing_assets_fallback(tmp_path, monkeypatch):
    card = ginfo_mod.GinfoCardData(
        song_id="834",
        title="PANDORA PARADOXXX",
        artist="削除",
        chart_type="SD",
        diff_index=3,
        level_label="14+",
        ds=14.9,
        fit_diff=14.96,
        jp_ds=15.0,
        charter="譜面-100号",
        play_count=12345,
        avg_ach=98.45,
        avg_dx=2610.5,
        std_dev=2.14,
        rank_dist=[("SSS+", 20.0), ("SSS", 25.0), ("SS+", 18.0), ("≤BBB", 3.0)],
        fc_dist=[("FC", 14.0), ("FC+", 8.0), ("AP", 5.0), ("AP+", 2.0)],
    )
    img = ginfo_mod.render_ginfo_card(card, Image.new("RGB", (200, 200), (80, 40, 140)))
    assert img.width == 1120 and img.height >= 700

    monkeypatch.setattr(ginfo_mod, "_ASSETS_DIR", tmp_path / "missing")
    ginfo_mod.clear_cache()
    try:
        fallback = ginfo_mod.render_ginfo_card(card, None)
        assert fallback.size == img.size
    finally:
        ginfo_mod.clear_cache()


def test_mai_ginfo_handler_uses_hd_card_with_cover_cache(tmp_path):
    mgr = _sample_mai_mgr(tmp_path)
    cache = SimpleNamespace(get=AsyncMock(return_value=Image.new("RGBA", (200, 200), (60, 80, 160, 255))))
    ds_hist = SimpleNamespace(get_jp_latest_ds=lambda game, sid, idx: 15.0)
    out = _collect(mai_ginfo_handler(_Ev("ginfo 834 紫"), None, mgr, cover_cache=cache, ds_history=ds_hist))
    assert len(out) == 1
    assert out[0].kind == "image" and len(out[0].b64) > 1000


def test_plate_and_level_progress_support_lxns_prober(tmp_path):
    mgr = _sample_mai_mgr(tmp_path)

    class _FakeLxns:
        async def oauth_get_player(self, token, game):
            return {"friend_code": 111111, "name": "LxUser"}

        async def oauth_get_scores(self, token, game):
            return [
                {"id": 834, "song_name": "PANDORA PARADOXXX", "type": "standard", "level_index": 0, "achievements": 100.5, "fc": "ap", "fs": "fsd"},
                {"id": 834, "song_name": "PANDORA PARADOXXX", "type": "standard", "level_index": 1, "achievements": 100.2, "fc": "fc", "fs": ""},
                {"id": 834, "song_name": "PANDORA PARADOXXX", "type": "standard", "level_index": 2, "achievements": 99.1, "fc": "", "fs": ""},
                {"id": 834, "song_name": "PANDORA PARADOXXX", "type": "standard", "level_index": 3, "achievements": 100.1, "fc": "", "fs": ""},
            ]

    out_plate = _collect(
        mai_plate_progress_handler(
            _Ev("辉将进度"), None, mgr, prober="lxns", lxns=_FakeLxns(), lxns_token="tok"
        )
    )
    assert out_plate and "已完成: 3/4" in out_plate[0].text

    out_lv = _collect(
        mai_level_progress_handler(
            _Ev("14+sss进度"), None, mgr, prober="lxns", lxns=_FakeLxns(), lxns_token="tok"
        )
    )
    assert out_lv and "已达到 SSS: 1 首" in out_lv[0].text


def test_chu_four_way_search_handlers(tmp_path):
    mgr = _sample_chu_mgr(tmp_path)
    out_base = _collect(chu_search_base_handler(_Ev("chubase 15.0-15.5"), mgr))
    assert "ENDYMION" in out_base[0].text

    out_bpm = _collect(chu_search_bpm_handler(_Ev("chubpm 400-450"), mgr))
    assert "ENDYMION" in out_bpm[0].text

    out_artist = _collect(chu_search_artist_handler(_Ev("chuartist shepherd"), mgr))
    assert "ENDYMION" in out_artist[0].text

    out_charter = _collect(chu_search_charter_handler(_Ev("chucharter Revo"), mgr))
    assert "ENDYMION" in out_charter[0].text
