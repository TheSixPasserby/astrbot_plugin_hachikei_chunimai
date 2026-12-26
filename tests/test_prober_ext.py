import asyncio
import base64
from io import BytesIO
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import pytest
from PIL import Image
from astrbot_plugin_hachikei_chunimai.commands import prober_ext as ext, fun
from astrbot_plugin_hachikei_chunimai.commands.account import AccountService
from astrbot_plugin_hachikei_chunimai.commands.nlp import NlpService
from astrbot_plugin_hachikei_chunimai.commands.score_common import fetch_mai_all_scores
from astrbot_plugin_hachikei_chunimai.core.context import PluginRuntime
from astrbot_plugin_hachikei_chunimai.core.storage import UserStore
from astrbot_plugin_hachikei_chunimai.core.models import Music, Chart, Notes1, Stats, BasicInfo
from astrbot_plugin_hachikei_chunimai.data.chu_data import ChuSong


class Event:
    def __init__(self, text):
        self.text = text

    def get_message_str(self):
        return self.text

    def get_sender_id(self):
        return "1"

    def get_group_id(self):
        return ""

    def get_platform_name(self):
        return "qq"

    def plain_result(self, s):
        return s

    def make_result(self):
        return self

    def message(self, s):
        return s

    def base64_image(self, s):
        return "pic:" + s[:5]


def run(gen):
    async def collect():
        return [r async for r in gen]

    return asyncio.run(collect())


@pytest.fixture
def rt(tmp_path):
    rt = PluginRuntime(NS(), {}, tmp_path)
    rt.resolve_credentials = AsyncMock(return_value=NS(qq=123, lxns_token="tok", df_token=""))
    rt.get_prober = lambda *_: "lxns"
    for i in range(5):
        title = f"Test{i}"
        rt.music_data.music_list.append(
            Music(
                id=str(10001 + i),
                title=title,
                type="DX",
                ds=[3, 7, 11.7, 13.7],
                level=["3", "7", "11+", "13+"],
                charts=[Chart(notes=Notes1(50, 20, 30, 0), charter="Jack")] * 4,
                cids=[1, 2, 3, 4],
                stats=[Stats(fit_diff=14)] * 4,
                basic_info=BasicInfo(
                    title=title,
                    artist="abc",
                    bpm=180,
                    genre="东方Project",
                    **{"from": "maimai ORANGE PLUS", "is_new": False},
                ),
            )
        )
    rt.chu_data.songs[1] = ChuSong(
        dict(
            id=1,
            title="Test",
            version="SUN PLUS",
            genre="ORIGINAL",
            difficulties=[dict(difficulty=3, level="13+", level_value=13.7)],
        )
    )
    row = dict(
        id=1,
        level_index=3,
        type="dx",
        achievements=100.1,
        dx_score=293,
        fc="fc",
        upload_time="2026-01-01",
        score=1008000,
        full_combo="alljustice",
    )
    rt.lxns = NS(
        oauth_get_player=AsyncMock(return_value={"friend_code": 42, "name": "P", "rating": 15000}),
        oauth_get_scores=AsyncMock(return_value=[row]),
        oauth_get_recents=AsyncMock(side_effect=RuntimeError),
        mai_recents=AsyncMock(return_value=[row]),
        oauth_get_score_history=AsyncMock(return_value=[]),
    )
    rt.mai_covers = rt.chu_covers = NS(
        get_many=AsyncMock(return_value=[]), get=AsyncMock(return_value=Image.new("RGB", (5, 5)))
    )
    return rt


@pytest.mark.parametrize(
    "fn,text,expect",
    [
        ("mai_b40", "b40", "旧版本 Best 25"),
        ("recent_50", "r50", "Recent 50"),
        ("song_50", "歌50 紫10001", "歌50"),
        ("custom_best", "随心配 理想拟合东方", "100.5000%"),
        ("score_list", "scorelist 13+", "Test0"),
        ("score_list", "scorelist", "速查"),
        ("completion_table", "完成表 晓将", "已完成 1/20"),
        ("chu_ds_table", "中二定数表 sun plus", "Test"),
        ("rating_trend", "trend", "2026-01-01"),
        ("random_score", "sjcj 1", "Test0"),
        ("dan_course", "段位表 真七段", "Neon Kingdom"),
        ("random_dan", "随机段位 红上级", "Test"),
        ("mai_jacket", "封面 10001", "Jack"),
        ("search", "搜索 东方13+", "Test"),
        ("random_score", "sjcj 16", "用法"),
        ("recent_50", "r50 abc", "好友码"),
        ("song_50", "歌50 99999", "未唯一"),
        ("dan_course", "段位表 铁段", "未知"),
        ("custom_best", "随心配 不存在", "无法识别"),
    ],
)
def test_commands(rt, monkeypatch, fn, text, expect):
    monkeypatch.setattr(ext, "render_image_async", AsyncMock(return_value=None))
    out = run(getattr(ext, fn + "_handler")(Event(text), rt))
    assert expect in out[0]
    if fn == "mai_jacket":
        assert out[1].startswith("pic:")
    if fn == "song_50" and "紫" in text:
        assert out[0].count("Test0") == 51
    if text == "r50":
        rt.lxns.mai_recents.assert_awaited_once_with(42)


@pytest.mark.parametrize(
    "text", ["50", "我今天花了50", "这次才考了50", "ap50", "b50", "最近50", "随个普通聊天", "random50"]
)
def test_no_trigger(rt, text):
    assert not run(NlpService(rt).handle(Event(text)))
    rt.resolve_credentials.assert_not_awaited()


@pytest.mark.parametrize(
    "text",
    [
        "东方50",
        "红谱50",
        "理想b50",
        "拟合b50",
        "随机50",
        "全13+b50",
        "东方b40",
        "13+分数列表",
        "晓将完成表",
        "13+将未完成表",
        "东方13+定数表",
        "随个东方13+",
        "东方13+有什么歌",
        "随机红上级",
        "秋什么",
        "mai什么推分",
    ],
)
def test_nlp(rt, monkeypatch, text):
    monkeypatch.setattr(ext, "render_image_async", AsyncMock(return_value="img"))
    out = run(NlpService(rt).handle(Event(text)))
    assert len(out) == 1 and "失败" not in out[0]
    if text.endswith("未完成表"):
        assert out == ["pic:img"]


def test_chu(rt, monkeypatch):
    monkeypatch.setattr(ext, "render_image_async", AsyncMock(return_value=None))
    for text in ("中二aj50", "ajb30", "ajo30", "中二aj分数列表", "中二SUN PLUS定数表", "中二13+完成表", "随个中二原创13+"):
        assert "Test" in run(NlpService(rt).handle(Event(text)))[0]
    assert "Test" in run(fun.chu_what_handler(Event("秋什么"), rt.chu_data))[0]


def test_roll():
    assert run(fun.roll_handler(Event("roll 1"))) == ["1"]
    assert 1 <= int(run(fun.roll_handler(Event("roll")))[0]) <= 100
    assert run(fun.roll_handler(Event("帮我选 a b")))[0] in ("a", "b")


def test_search(rt):
    for kind, arg, want in [
        ("regex", "^Test[2]$", "Test2"),
        ("regex", "[", "正则错误"),
        ("regex", "x" * 101, "100"),
        ("version", "晓", "Test"),
        ("version", "maimai ORANGE PLUS", "Test"),
    ]:
        assert want in run(ext.search_handler(Event("搜索 " + arg), rt, kind=kind))[0]


def test_personal_source(tmp_path):
    rt = PluginRuntime(NS(), {}, tmp_path)
    service = AccountService(rt.user_store, rt.group_store, {}, None)
    e = Event("舞萌数据源 落雪")
    run(service.set_prober(e, "chunithm"))
    assert rt.get_prober(e, "maimai") == "lxns"
    assert UserStore(tmp_path).get_pref("qq:1", "prober_maimai") == "lxns"
    run(service.set_prober(Event("设置查分器 自动"), "maimai"))
    assert rt.get_prober(e, "maimai") == "divingfish"


def test_df(rt):
    row = NS(song_id=10001, level_index=3, achievements=100, title="Test0", ds=0)
    rt.api = NS(
        query_user_b50=AsyncMock(
            return_value=NS(charts=NS(sd=[], dx=[]), nickname="P", rating=0, plate="", additional_rating=0)
        ),
        query_user_plate=AsyncMock(return_value=[row]),
        query_player_records=AsyncMock(return_value=[row]),
    )
    for token in ("", "token"):
        rt.resolve_credentials.return_value.df_token = token
        p = asyncio.run(fetch_mai_all_scores(rt, Event("b40"), prober="divingfish"))
        assert p.scores[0].max_dx_score == 300 and p.scores[0].fit_diff == 14
    rt.api.query_player_records.assert_awaited_once_with(import_token="token")
    rt.api.query_user_plate.assert_awaited_once_with(qqid=123, version=ext.ALL_VERSIONS)


@pytest.mark.parametrize(
    "fn,text",
    [
        ("mai_b40", "b40"),
        ("recent_50", "r50"),
        ("song_50", "歌50 中二 1"),
        ("custom_best", "随心配 理想"),
        ("rating_trend", "trend"),
        ("completion_table", "完成表 晓将"),
        ("chu_ds_table", "chutable SUN PLUS"),
    ],
)
def test_real_offline_image(rt, fn, text):
    event = Event(text)
    event.base64_image = lambda payload: payload
    payload, = run(getattr(ext, fn + "_handler")(event, rt))
    with Image.open(BytesIO(base64.b64decode(payload, validate=True))) as img:
        assert img.format == "JPEG"
        img.load()
        assert img.width * img.height >= 500_000


def test_split_and_full():
    from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore

    rows = [UnifiedScore(i, "x", 3, ds=14, rating=i, is_new=i < 25, achievements=99) for i in range(70)]
    p = NS(b15_keys=set())
    for size, game, query, counts in [
        (40, "maimai", "", [25, 15]),
        (50, "maimai", "含new", [35, 15]),
        (50, "chunithm", "含new", [30, 20]),
        (50, "maimai", "全", [50]),
    ]:
        sections = ext.best_sections(p, rows, ext.parse_mai_filter(query), game, size)
        assert [len(sec) for _, sec in sections] == counts
    assert rows[0].rating == 0


def test_lxns_trend_and_simplified_scores(rt, monkeypatch):
    rt.lxns.player_rating_trend = AsyncMock(
        return_value=[{"date": "2026-04-01", "rating": 15100}, {"date": "2026-04-01", "rating": 15200}]
    )
    monkeypatch.setattr(ext, "render_image_async", AsyncMock(return_value=None))
    assert "15200" in run(ext.rating_trend_handler(Event("trend"), rt))[0]
    rt.lxns.oauth_get_scores.return_value = [{"id": 1, "level_index": 3, "rate": "sss"}]
    rt.lxns.mai_bests = AsyncMock(
        return_value={"standard": [{"id": 1, "type": "dx", "level_index": 3, "achievements": 100}]}
    )
    assert "仅 B50" in run(ext.mai_b40_handler(Event("b40"), rt))[0]
    assert "落雪" in run(ext.completion_table_handler(Event("完成表 13+"), rt))[0]


def test_oauth_recents():
    from astrbot_plugin_hachikei_chunimai.clients.lxns import LxnsAPI

    api = LxnsAPI()
    api._oauth_get = AsyncMock(return_value=[])
    asyncio.run(api.oauth_get_recents("example", "chunithm"))
    api._oauth_get.assert_awaited_once_with("/user/chunithm/player/recents", "example", "获取最近成绩失败")
    with pytest.raises(ValueError):
        asyncio.run(api.oauth_get_recents("example", "unknown"))


def test_history_daily_peak(rt, monkeypatch):
    rt.lxns.oauth_get_score_history.return_value = [
        {"upload_time": "2026-05-02", "rating": 13000},
        {"upload_time": "2026-05-02", "rating": 13333},
    ]
    monkeypatch.setattr(ext, "render_image_async", AsyncMock(return_value=None))
    assert "13333" in run(ext.rating_trend_handler(Event("trend"), rt))[0]


def test_architecture():
    import ast
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    layers = ["core", "clients", "data", "render", "commands"]
    for index, layer in enumerate(layers):
        for path in (root / layer).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if not isinstance(node, ast.ImportFrom) or node.level < 2:
                    continue
                module = node.module or ""
                assert module.split(".")[0] not in layers[index + 1 :], path
                if layer == "render":
                    assert module.split(".")[0] not in ("clients", "data") or module == "data.unified"


def test_table_fetches_only_visible_covers(monkeypatch):
    charts = [dict(song_id=i, title=str(i), diff_index=3, ds=14.8) for i in range(1, 242)]
    history = NS(load=lambda game: {"jp_latest": "CiRCLE"},
                 list_jp_ds_charts=lambda game, level: charts)
    cache = NS(get_thumbnails=AsyncMock(return_value=[None]))
    monkeypatch.setattr(ext, "render_image_async", AsyncMock(return_value="ok"))
    asyncio.run(ext.table_result(Event(""), None, cache, ext.MAI, "日服 14+ 2",
                                 rt=NS(ds_history=history)))
    cache.get_thumbnails.assert_awaited_once_with([241], completion=True)
