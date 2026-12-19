"""水鱼 & 落雪开发者文档合规化回归测试。"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from astrbot_plugin_hachikei_chunimai.clients.divingfish import MaimaiAPI
from astrbot_plugin_hachikei_chunimai.clients.lxns import LxnsAPI
from astrbot_plugin_hachikei_chunimai.commands.chu_score import chu_minfo_handler
from astrbot_plugin_hachikei_chunimai.commands.mai_score import lxns_mai_minfo_handler, mai_minfo_handler
from astrbot_plugin_hachikei_chunimai.commands.mai_table import (
    _VERSION_MAP,
    _check_plate_rank,
    mai_plate_progress_handler,
)
from astrbot_plugin_hachikei_chunimai.core.errors import UserDisabledQueryError
from astrbot_plugin_hachikei_chunimai.core.models import BasicInfo, Chart, Music, Notes1
from astrbot_plugin_hachikei_chunimai.data.chu_data import ChuDataManager, ChuSong
from astrbot_plugin_hachikei_chunimai.data.mai_data import MusicDataManager
from astrbot_plugin_hachikei_chunimai.data.unified import from_lxns_maimai


class _Res:
    def __init__(self, text: str = "") -> None:
        self.text = text

    def message(self, t: str):
        self.text = t
        return self


class _Ev:
    def __init__(self, msg: str) -> None:
        self._msg = msg

    def get_message_str(self) -> str:
        return self._msg

    def get_messages(self) -> list:
        return []

    def plain_result(self, t: str):
        return _Res(t)

    def make_result(self):
        return _Res()


async def _collect(agen) -> list[str]:
    return [r.text async for r in agen]


class _FakeResp:
    def __init__(self, status: int, payload):
        self.status = status
        self._payload = payload

    async def json(self, content_type=None):
        return self._payload

    async def text(self) -> str:
        return str(self._payload)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def test_divingfish_modern_player_record_and_records_headers():
    captured: list[tuple[str, str, dict, dict]] = []

    class _Session:
        closed = False

        def request(self, method, url, headers=None, proxy=None, **kw):
            captured.append((method, url, headers or {}, kw))
            if url.endswith("/player/record"):
                return _FakeResp(200, {
                    "10123": [{
                        "song_id": 10123, "title": "曲A", "type": "DX",
                        "level": "13+", "level_index": 3, "achievements": 100.5,
                        "dxScore": 2500, "ra": 306, "rate": "sssp", "fc": "app", "fs": "fsdp",
                    }]
                })
            return _FakeResp(200, {
                "records": [{
                    "song_id": 834, "title": "曲B", "type": "SD",
                    "level": "13", "level_index": 3, "achievements": 100.1,
                    "dxScore": 2000, "ra": 280, "rate": "sss", "fc": "fc", "fs": "",
                }]
            })

    api = MaimaiAPI()
    api._session = _Session()

    recs1 = asyncio.run(api.query_player_record(music_id=10123, import_token="imp-tok"))
    assert len(recs1) == 1 and recs1[0].level_label == "MASTER"
    assert captured[0][0] == "POST"
    assert captured[0][1].endswith("/player/record")
    assert captured[0][2]["Import-Token"] == "imp-tok"

    recs2 = asyncio.run(api.query_player_records(oauth_token="oa-tok", plate="双极"))
    assert len(recs2) == 1 and recs2[0].song_id == 834
    assert captured[1][0] == "GET"
    assert captured[1][1].endswith("/player/records")
    assert captured[1][2]["Authorization"] == "Bearer oa-tok"
    assert captured[1][3]["params"] == {"plate": "双极"}


def test_mai_minfo_and_plate_prefer_import_token_modern_endpoints(tmp_path):
    called: list[str] = []

    class _FakeDF:
        async def query_player_record(self, *, music_id, import_token=None, oauth_token=None):
            called.append(f"record:{music_id}:{import_token}")
            return [SimpleNamespace(level_index=3, achievements=100.5, dxScore=2400, ra=306, fc="app", fs="fsdp")]

        async def query_player_records(self, *, import_token=None, oauth_token=None, plate=None, **params):
            called.append(f"records:{plate}:{import_token}")
            return [
                SimpleNamespace(achievements=100.2, fc="fc", fs=""),
                SimpleNamespace(achievements=99.0, fc="", fs=""),
            ]

    mgr = MusicDataManager(api=None, data_dir=tmp_path)
    mgr.music_list.append(Music(
        id="10123", title="测试曲", type="DX", ds=[8.0, 9.0, 11.0, 13.6],
        level=["8", "9", "11", "13+"], cids=[1, 2, 3, 4],
        charts=[Chart(notes=Notes1(10, 10, 10, 1)) for _ in range(4)],
        basic_info=BasicInfo(title="测试曲", artist="A", genre="G", bpm=160, release_date="", **{"from": "舞萌DX 2024", "is_new": False}),
    ))

    out_m = asyncio.run(_collect(mai_minfo_handler(_Ev("minfo 10123"), _FakeDF(), mgr, token="imp-123")))
    assert out_m and "100.5000%" in out_m[0]
    assert "record:10123:imp-123" in called

    out_p = asyncio.run(_collect(mai_plate_progress_handler(_Ev("双极进度"), _FakeDF(), mgr, token="imp-123")))
    assert out_p and "已完成: 1/2" in out_p[0]
    assert "records:双极:imp-123" in called


def test_plate_version_map_and_rank_rules():
    assert "舞萌DX 2024" in _VERSION_MAP["双"]
    assert "舞萌DX 2025" in _VERSION_MAP["彩"]
    assert "舞萌DX 2026" in _VERSION_MAP["镜"]
    assert "舞萌DX 2026" in _VERSION_MAP["丸"]

    # 極 = 全 FC；将 = 100.0%；神 = AP；舞舞 = FDX；者 = 80.0%
    assert _check_plate_rank(SimpleNamespace(achievements=95.0, fc="fc", fs=""), "極") is True
    assert _check_plate_rank(SimpleNamespace(achievements=100.2, fc="", fs=""), "極") is False
    assert _check_plate_rank(SimpleNamespace(achievements=100.0, fc="", fs=""), "将") is True
    assert _check_plate_rank(SimpleNamespace(achievements=99.9, fc="app", fs=""), "神") is True
    assert _check_plate_rank(SimpleNamespace(achievements=100.5, fc="fcp", fs=""), "神") is False
    assert _check_plate_rank(SimpleNamespace(achievements=98.0, fc="", fs="fsd"), "舞舞") is True
    assert _check_plate_rank(SimpleNamespace(achievements=80.0, fc="", fs=""), "者") is True


def test_lxns_oauth_reads_expires_in_and_403_maps_to_disabled():
    class _Session:
        closed = False

        def post(self, url, proxy=None, data=None):
            return _FakeResp(200, {
                "success": True,
                "data": {"access_token": "acc", "refresh_token": "ref", "expires_in": 2592000},
            })

        def get(self, url, headers=None, proxy=None, **kw):
            return _FakeResp(403, {"success": False, "code": 403, "message": "forbidden"})

    api = LxnsAPI()
    api._session = _Session()

    acc, ref, exp = asyncio.run(api.oauth_exchange("code", "cid", "sec", "oob"))
    assert (acc, ref, exp) == ("acc", "ref", 2592000)

    acc2, ref2, exp2 = asyncio.run(api.oauth_refresh("ref", "cid", "sec"))
    assert (acc2, ref2, exp2) == ("acc", "ref", 2592000)

    with pytest.raises(UserDisabledQueryError):
        asyncio.run(api.mai_player_by_qq(123456))


def test_lxns_standard_vs_dx_id_and_alias_loading(tmp_path):
    u_std = from_lxns_maimai({"id": 834, "song_name": "标准曲", "type": "standard", "level_index": 3, "achievements": 100.0})
    u_dx = from_lxns_maimai({"id": 834, "song_name": "DX曲", "type": "dx", "level_index": 3, "achievements": 100.0})
    assert u_std.music_id == 834
    assert u_dx.music_id == 10834

    class _FakeLxns:
        async def mai_alias_list(self):
            return {"aliases": [{"song_id": 834, "aliases": ["测试标准别名"]}]}

    mgr = MusicDataManager(api=None, data_dir=tmp_path)
    mgr.music_list.append(Music(
        id="834", title="标准曲", type="SD", ds=[8.0, 9.0, 11.0, 13.0],
        level=["8", "9", "11", "13"], cids=[1, 2, 3, 4],
        charts=[Chart(notes=Notes1(10, 10, 10, 1)) for _ in range(4)],
        basic_info=BasicInfo(title="标准曲", artist="A", genre="G", bpm=160, release_date="", **{"from": "maimai", "is_new": False}),
    ))
    mgr.configure_alias(source="lxns", lxns=_FakeLxns())
    asyncio.run(mgr.load_alias_data())
    assert "测试标准别名" in mgr.get_aliases_for_music("834")


def test_lxns_mai_minfo_passes_song_type_and_chu_minfo_uses_chu_scores(tmp_path):
    captured_params = {}

    class _FakeLxns:
        async def mai_player_by_qq(self, qq):
            return {"friend_code": 999, "name": "P"}

        async def mai_bests(self, fc, **params):
            captured_params.update(params)
            return [
                {"id": 834, "song_name": "标准曲", "type": "standard", "level_index": 2, "achievements": 99.0, "dx_score": 1500, "rate": "ss", "fc": "fc", "fs": ""},
                {"id": 834, "song_name": "标准曲", "type": "standard", "level_index": 3, "achievements": 100.5, "dx_score": 2100, "rate": "sssp", "fc": "app", "fs": "fsd"},
            ]

        async def chu_player_by_qq(self, qq):
            return {"friend_code": 888, "name": "C"}

        async def chu_scores(self, fc):
            return [
                {"id": 500, "level_index": 2, "score": 1005000, "clear": "clear", "full_combo": "fullcombo", "full_chain": "", "rating": 14.5},
                {"id": 500, "level_index": 3, "score": 1009000, "clear": "absolute", "full_combo": "alljustice", "full_chain": "fullchain", "rating": 16.2},
            ]

    mgr = MusicDataManager(api=None, data_dir=tmp_path)
    mgr.music_list.append(Music(
        id="834", title="标准曲", type="SD", ds=[8.0, 9.0, 11.0, 13.0],
        level=["8", "9", "11", "13"], cids=[1, 2, 3, 4],
        charts=[Chart(notes=Notes1(10, 10, 10, 1)) for _ in range(4)],
        basic_info=BasicInfo(title="标准曲", artist="A", genre="G", bpm=160, release_date="", **{"from": "maimai", "is_new": False}),
    ))

    out_mai = asyncio.run(_collect(lxns_mai_minfo_handler(_Ev("maiminfo 834"), _FakeLxns(), qq=123, music_data=mgr)))
    assert captured_params == {"song_type": "standard", "song_id": 834}
    assert out_mai and "红" in out_mai[0] and "紫" in out_mai[0]

    chu_mgr = ChuDataManager(lxns=None, data_dir=tmp_path)
    chu_mgr.songs[500] = ChuSong({"id": 500, "title": "中二测试曲", "difficulties": []})
    out_chu = asyncio.run(_collect(chu_minfo_handler(_Ev("chuminfo 500"), _FakeLxns(), chu_mgr, qq=123)))
    assert out_chu and "EXPERT" in out_chu[0] and "MASTER" in out_chu[0]


def test_lxns_2026_requests():
    calls = []

    class Session:
        closed = False

        def get(self, url, **kwargs):
            calls.append((url.removeprefix(LxnsAPI.BASE_URL), kwargs))
            return _FakeResp(200, {"success": True, "data": {"songs": []}})

    async def run():
        api = LxnsAPI()
        api._session = Session()
        api.configure(dev_key="app")
        await api.mai_song_list(all=True, notes=False)
        await api.chu_song_list(all=False, version=123)
        await api.oauth_get_ap_bests("alice")
        await api.mai_score_history(1, song_id=5, song_type="dx", level_index=0)
        await api.chu_score_history(2, song_name="test", level_index=3)
        await api.oauth_get_score_history("bob", "chunithm", song_id=4, level_index=1)
        await api.oauth_get_score_history("alice", "maimai")

    asyncio.run(run())
    assert [p for p, _ in calls] == [
        "/maimai/song/list", "/chunithm/song/list", "/user/maimai/player/bests/ap",
        "/maimai/player/1/score/history", "/chunithm/player/2/score/history",
        "/user/chunithm/player/score/history", "/user/maimai/player/score/history",
    ]
    assert calls[0][1]["params"] == {"all": "true", "notes": "false"}
    assert calls[1][1]["params"] == {"all": "false", "version": 123}
    assert calls[3][1]["params"]["level_index"] == 0
    assert calls[5][1]["params"]["song_id"] == 4
    assert [kw["headers"]["Authorization"] for _, kw in calls[2:]] == [
        "Bearer alice", "app", "app", "Bearer bob", "Bearer alice",
    ]


def test_full_song_list_and_deleted_constants(tmp_path):
    from unittest.mock import AsyncMock, call

    lxns = LxnsAPI()
    dx = {"difficulty": 3, "level_value": 14.2}
    std = {"difficulty": 3, "level_value": 12.5}
    mai = {"songs": [{"id": 5, "disabled": True, "difficulties": {"standard": [std], "dx": [dx]}}]}
    chu = {"songs": [{"id": 5, "disabled": True, "difficulties": [std]}]}
    lxns.mai_song_list = AsyncMock(side_effect=[RuntimeError(), mai])
    lxns.chu_song_list = AsyncMock(side_effect=[RuntimeError(), chu])
    mgr = MusicDataManager(MaimaiAPI(), tmp_path)
    mgr.configure_alias(lxns=lxns)
    assert asyncio.run(mgr.refresh_lxns_ds_map()) == {(5, 3): 12.5, (10005, 3): 14.2}
    cm = ChuDataManager(lxns, tmp_path)
    asyncio.run(cm.load_songs())
    assert cm.get_ds_map()[5, 3] == 12.5
    for method in (lxns.mai_song_list, lxns.chu_song_list):
        assert method.await_args_list == [call(all=True), call()]


@pytest.mark.parametrize("oauth", [True, False])
def test_ap50_routing_and_markdown(monkeypatch, oauth):
    from unittest.mock import AsyncMock
    from astrbot_plugin_hachikei_chunimai.commands import mai_score

    api = LxnsAPI()
    player = {"friend_code": 123, "name": "玩家", "rating": 16000}
    api.oauth_get_player = api.mai_player_by_fc = AsyncMock(return_value=player)
    api.mai_song_list = AsyncMock(return_value={"songs": []})
    bests = {"standard_total": 210, "dx_total": 200, "standard": None, "dx": []}
    api.oauth_get_ap_bests = AsyncMock(return_value=bests)
    api.mai_ap_bests = AsyncMock(return_value=bests)
    render = AsyncMock(return_value=None)
    monkeypatch.setattr(mai_score, "render_image_async", render)
    ev = _Ev("ap50" if oauth else "ap50 123")
    result = asyncio.run(_collect(mai_score.lxns_mai_b50_handler(ev, api, lxns_token="mine", ap_only=True)))
    assert "AP Best 50" in result[0] and "Rating: 410" in result[0]
    assert render.await_args.kwargs["meta"].ap_only and render.await_args.args[2] == 410
    api.mai_song_list.assert_awaited_once_with(all=True)
    if oauth:
        api.oauth_get_ap_bests.assert_awaited_once_with("mine")
        api.mai_ap_bests.assert_not_awaited()
    else:
        api.mai_ap_bests.assert_awaited_once_with(123)
        api.oauth_get_ap_bests.assert_not_awaited()


@pytest.mark.parametrize("dist", [None, [], [0]*5, [1], [50, 20, 15, 10, 5]])
def test_ginfo_fc_distribution(dist):
    from astrbot_plugin_hachikei_chunimai.commands.mai_score import mai_ginfo_handler
    from astrbot_plugin_hachikei_chunimai.core.models import Stats

    song = SimpleNamespace(title="test", level=["1"]*4, stats=[Stats(fc_dist=dist)]*4)
    mgr = SimpleNamespace(resolve_music=lambda query: (song, []))
    text, = asyncio.run(_collect(mai_ginfo_handler(_Ev("ginfo test"), None, mgr)))
    assert "全球统计" in text
    if dist and len(dist) == 5 and sum(dist):
        assert "FC 20.00% / FC+ 15.00% / AP 10.00% / AP+ 5.00%" in text
    else:
        assert "达成占比" not in text


def test_2026_plate_names():
    from astrbot_plugin_hachikei_chunimai.commands.mai_table import _PLATE_RE

    assert "maimai でらっくすPRiSM PLUS" in _VERSION_MAP["镜"]
    for char in "丸环圆魔":
        assert _PLATE_RE.fullmatch(char + "极进度")
        versions = _VERSION_MAP[char]
        assert "舞萌DX 2026" in versions
        for suffix in (["MAGiCAL"] if char == "魔" else ["CiRCLE", "CiRCLE PLUS"]):
            for space in ("", " "):
                assert "maimai でらっくす" + space + suffix in versions
    assert "舞萌DX 2027" in _VERSION_MAP["魔"]
