"""推分规划命令、曲库映射与自然语言边界。"""

import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import pytest

from astrbot_plugin_hachikei_chunimai.commands import nlp, prober_ext as ext
from astrbot_plugin_hachikei_chunimai.data.chu_data import ChuSong
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore


@pytest.fixture
def rt(monkeypatch):
    monkeypatch.setattr(ext, "render_image_async", AsyncMock(return_value="pic"))
    monkeypatch.setattr(ext, "image_result", lambda event, pic: pic)
    player = NS(name="Test", scores=[], b15_keys=set(), partial=True)
    monkeypatch.setattr(ext, "_player", AsyncMock(return_value=player))
    return NS(is_group_disabled=lambda e: False, music_data=NS(music_list=[]),
              chu_data=NS(songs={}), api=None, lxns=None, get_prober=lambda *a: "lxns",
              resolve_credentials=AsyncMock(return_value=NS(qq="1", df_token="", lxns_token="")))


def run(rt, text):
    event = NS(get_group_id=lambda: "", get_sender_id=lambda: "1", get_platform_name=lambda: "qq",
               get_message_str=lambda: text, plain_result=str)

    async def collect():
        if "推分规划" in text:
            game = ext.CHU if text.startswith("中二") else ext.MAI
            gen = ext.rating_plan_handler(event, rt, game=game)
        else:
            gen = nlp.NlpService(rt).handle(event)
        return [r async for r in gen]

    return asyncio.run(collect())


@pytest.mark.parametrize("text,fit", [
    ("推分规划 15500 文字", True), ("我要上15500 文字", True), ("推分规划 15500", True), ("我要上15500", True),
    ("推分规划 15500 不看拟合", False), ("我要上15500 原定数", False),
])
def test_mai(rt, monkeypatch, text, fit):
    old, new, marked = [UnifiedScore(i, str(i), 3, rating=300, is_new=i == 2) for i in (1, 2, 3)]
    player = ext._player.return_value
    player.scores = [old, new, marked]
    player.b15_keys = {(3, 3)}
    rt.music_data.music_list = [
        NS(id="10001", title="新曲", ds=[14.5], type="DX", basic_info=NS(is_new=True),
           stats=[{"fit_diff": 14.3}]), NS(id="100000"),
    ]
    spy = Mock(wraps=ext.plan_mai_rating)
    monkeypatch.setattr(ext, "plan_mai_rating", spy)
    result, = run(rt, text)
    if text.endswith("文字"):
        ext.render_image_async.assert_not_awaited()
        assert "目标 15500" in result and "[B15] 新曲" in result
    else:
        assert result == "pic"
        fn, card, _ = ext.render_image_async.await_args.args
        assert fn is ext.render_rating_plan_card and card.player_name == "Test"
        assert card.steps[0].pool == "B15" and card.steps[0].step_no == 1
    assert spy.call_args.args == ([old], [new, marked], 15500)
    assert spy.call_args.kwargs["use_fit_diff"] is fit
    chart, = spy.call_args.kwargs["candidates"]
    assert (chart.music_id, chart.level_index, chart.type, chart.ds, chart.fit_diff) == (10001, 0, "DX", 14.5, 14.3)
    ext._player.assert_awaited_once_with(rt, ext._player.await_args.args[1], ext.MAI, allow_partial=True)


@pytest.mark.parametrize("text,pool", [
    ("中二我要上16.50", "O30"), ("中二我要上16.50 b50 文字", "N20"),
    ("中二推分规划 16.50 text", "O30"), ("中二推分规划 16.50", "O30"), ("中二我要上16.50 b50", "N20"), ("中二我要上16.50 o30", "O30"),
])
def test_chu(rt, monkeypatch, text, pool):
    rt.chu_data.songs = {
        1: ChuSong(dict(id=1, title="新曲", difficulties=[
            dict(difficulty=3, level_value=14.5, version=ext.CHU_VERSIONS[-1]),
            dict(difficulty=5, level_value=15),
        ])),
        2: ChuSong(dict(id=2, disabled=True, difficulties=[dict(difficulty=3, level_value=15)])),
    }
    spy = Mock(wraps=ext.plan_chu_rating)
    monkeypatch.setattr(ext, "plan_chu_rating", spy)
    result, = run(rt, text)
    if text.endswith(("文字", "text")):
        ext.render_image_async.assert_not_awaited()
        assert "目标 16.5" in result and f"[{pool}] 新曲" in result
    else:
        assert result == "pic"
        fn, card, _ = ext.render_image_async.await_args.args
        assert fn is ext.render_rating_plan_card and card.game == ext.CHU
        assert card.steps[0].pool == pool
    chart, = spy.call_args.kwargs["candidates"]
    assert (chart.music_id, chart.level_index, chart.ds) == (1, 3, 14.5)
    ext._player.assert_awaited_once_with(rt, ext._player.await_args.args[1], ext.CHU, allow_partial=True)


@pytest.mark.parametrize("text", ["推分规划", "推分规划 16.50", "中二推分规划 17 b30", "中二推分规划 nan"])
def test_usage(rt, text):
    assert run(rt, text)[0].startswith("用法：")
    ext._player.assert_not_awaited()


def test_rise_and_chat(rt, monkeypatch):
    async def rise(*args, **kwargs):
        yield "rise"

    monkeypatch.setattr(nlp, "mai_rise_score_handler", rise)
    assert run(rt, "我要在14上10分") == ["rise"]
    for text in ("我要上班了", "我要上厕所", "我要上15500分吗", "我要上123"):
        assert run(rt, text) == []
    ext._player.assert_not_awaited()


@pytest.mark.parametrize("chu", [False, True])
def test_render_fallback(rt, chu):
    cache = NS(get_many=AsyncMock(return_value=["cover"]))
    setattr(rt, "chu_covers" if chu else "mai_covers", cache)
    ext._player.return_value.scores = [
        UnifiedScore(42, "Orbit", 3, ds=14, score=995000, achievements=99, rating=15 if chu else 280)
    ]
    text = "中二我要上16.50" if chu else "我要上15500"
    assert run(rt, text) == ["pic"]
    cache.get_many.assert_awaited_once_with([42])
    assert ext.render_image_async.await_args.args[2] == {42: "cover"}
    cache.get_many.side_effect = OSError()
    assert run(rt, text) == ["pic"]
    assert ext.render_image_async.await_args.args[2] == {}
    ext.render_image_async.return_value = None
    assert run(rt, text) == run(rt, text + " 纯文本")
