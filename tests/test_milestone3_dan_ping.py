"""Milestone 3 测试：2027 四曲段位挑战卡、双游戏封面、查分器状态检测 maiping。"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from PIL import Image

from astrbot_plugin_hachikei_chunimai.commands import prober_ext as ext
from astrbot_plugin_hachikei_chunimai.data.chu_data import ChuDataManager, ChuSong
from astrbot_plugin_hachikei_chunimai.render import dan as dan_mod


class _Ev:
    def __init__(self, msg: str) -> None:
        self._msg = msg

    def get_message_str(self) -> str:
        return self._msg

    def plain_result(self, text: str):
        return SimpleNamespace(kind="plain", text=text)

    def make_result(self):
        return SimpleNamespace(base64_image=lambda b64: SimpleNamespace(kind="image", b64=b64))


def _collect(gen):
    async def _run():
        return [item async for item in gen]

    return asyncio.run(_run())


def test_dan_card_render_and_missing_assets_fallback(tmp_path, monkeypatch):
    card = dan_mod.DanCourseCardData(
        course_name="里皆传",
        hp=10,
        great=-1,
        good=-3,
        miss=-10,
        heal=0,
        ds_range="14.6 ~ 15.0",
        player_name="Hachikei",
        estimate="有望完走",
        tracks=[
            dan_mod.DanTrackCard(1, 834, "PANDORA PARADOXXX", "SD", 4, "15", 15.0, 100.5123, "sssp", "ap"),
            dan_mod.DanTrackCard(2, 11553, "Latent Kingdom", "DX", 3, "14+", 14.7, 100.6234, "sssp", "fc"),
            dan_mod.DanTrackCard(3, 11619, "raputa", "DX", 3, "14+", 14.8, 100.4123, "sss", ""),
            dan_mod.DanTrackCard(4, 11663, "系ぎて", "DX", 4, "15", 15.0, None, "", ""),
        ],
    )
    img = dan_mod.render_dan_card(card, {834: Image.new("RGB", (200, 200), (60, 40, 120))})
    assert img.width == 1180 and img.height >= 600

    monkeypatch.setattr(dan_mod, "_ASSETS_DIR", tmp_path / "missing")
    dan_mod.clear_cache()
    try:
        fb = dan_mod.render_dan_card(card, {})
        assert fb.size == img.size
    finally:
        dan_mod.clear_cache()


def test_dan_course_handler_returns_hd_card_with_covers():
    fake_music = [
        SimpleNamespace(id="834", title="PANDORA PARADOXXX", type="SD", ds=[7.7, 10.7, 13.9, 14.9, 15.0], level=["7+", "10+", "13+", "14+", "15"]),
    ]
    rt = SimpleNamespace(
        music_data=SimpleNamespace(music_list=fake_music),
        mai_covers=SimpleNamespace(get_many=AsyncMock(return_value=[Image.new("RGBA", (100, 100), (80, 90, 180, 255))])),
        resolve_game=lambda e: "maimai",
    )
    out = _collect(ext.dan_course_handler(_Ev("段位表 里皆传"), rt))
    assert len(out) == 1
    assert out[0].kind == "image" and len(out[0].b64) > 1000


def test_chu_jacket_handler(tmp_path):
    chu_mgr = ChuDataManager(lxns=None, data_dir=tmp_path)  # type: ignore[arg-type]
    song = ChuSong({
        "id": 2184, "title": "ENDYMION", "artist": "fallen shepherd", "genre": "VARIETY", "bpm": 440,
        "difficulties": [{"difficulty": 3, "level": "15", "level_value": 15.4, "note_designer": "Revo@LC"}],
    })
    chu_mgr.songs[song.id] = song
    rt = SimpleNamespace(
        chu_data=chu_mgr,
        chu_covers=SimpleNamespace(get=AsyncMock(return_value=Image.new("RGB", (100, 100), (90, 40, 160)))),
        resolve_game=lambda e: "chunithm",
    )
    out = _collect(ext.mai_jacket_handler(_Ev("中二封面 2184"), rt))
    assert len(out) == 2
    assert "ENDYMION" in out[0].text and "Revo@LC" in out[0].text
    assert out[1].kind == "image"


def test_server_status_handler(monkeypatch):
    async def _fake_probe(client, url, timeout=4.0):
        return (True, "正常 (42ms)") if "diving-fish" in url else (False, "超时")

    monkeypatch.setattr(ext, "probe_endpoint", _fake_probe)
    rt = SimpleNamespace(
        api=SimpleNamespace(_get_session=AsyncMock()),
        music_data=SimpleNamespace(music_list=[1, 2, 3]),
        chu_data=SimpleNamespace(songs={1: None, 2: None}),
        ds_history=SimpleNamespace(_load=lambda g: {"songs": {"1": {}, "2": {}}}),
        qr_sync=object(),
    )
    out = _collect(ext.server_status_handler(_Ev("maiping"), rt))
    assert len(out) == 1
    txt = out[0].text
    assert "水鱼查分器" in txt and "正常 (42ms)" in txt
    assert "超时" in txt
    assert "舞萌曲库: 3 首" in txt and "中二曲库: 2 首" in txt and "已就绪" in txt
