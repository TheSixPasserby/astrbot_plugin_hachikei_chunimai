import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from astrbot_plugin_hachikei_chunimai.commands import mai_table, prober_ext as ext
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore
from astrbot_plugin_hachikei_chunimai.render import plate_preview as plates


def collect(handler):
    async def run():
        return [result async for result in handler]

    return asyncio.run(run())


def event(text):
    return NS(get_message_str=lambda: text, plain_result=str,
              make_result=lambda: NS(base64_image=lambda data: ("image", data)))


def chart(points, ds=14.5, title="A"):
    return UnifiedScore(1, title, 3, "MASTER", ds=ds, score=points)


def test_rise_targets():
    suggest = ext.chu_rise_suggestion
    assert suggest(chart(975000), "14+") == (0.6, "A", "MASTER", 14.5, 15.1, 990000)
    assert suggest(chart(1005000))[-1] == 1009000
    assert suggest(chart(998000))[-1] == 1003000
    assert suggest(chart(1008900))[0] == 0.01
    assert suggest(chart(990000), "14") is None
    assert suggest(chart(990000, 14.4), "14")
    assert suggest(chart(990000, None)) is None
    for points in (None, 0, 1009000, 1010000):
        assert suggest(chart(points)) is None


def test_rise_partial_and_order(monkeypatch):
    scores = [chart(990000, 14.0, "high"), chart(975000, 14.3, "low"),
              chart(975000, 14.0, "first"), chart(975000, 13.0, "excluded")]
    fetch = AsyncMock(return_value=NS(partial=True, scores=scores))
    monkeypatch.setattr(ext, "_player", fetch)
    ev = event("中二推分 14 2")
    result, = collect(ext.chu_rise_score_handler(ev, None))
    fetch.assert_awaited_once_with(None, ev, "chunithm", allow_partial=True)
    assert "仅最佳成绩" in result and result.index("first") < result.index("low")
    assert "high" not in result and "excluded" not in result
    assert "暂无" in collect(ext.chu_rise_score_handler(ev, None, "14+"))[0]
    assert "用法" in collect(ext.chu_rise_score_handler(ev, None, "14 0"))[0]
    scores[:] = [chart(990000, 14.0, "smaller"), chart(975000, 14.6, "larger")]
    tied, = collect(ext.chu_rise_score_handler(event("churise"), None))
    assert tied.index("larger") < tied.index("smaller")
    scores *= 10
    assert len(collect(ext.chu_rise_score_handler(event("churise"), None))[0].splitlines()) == 16


@pytest.mark.parametrize("assets", [True, False])
def test_progress_card(monkeypatch, assets):
    artwork = Image.new("RGBA", (720, 116), "red") if assets else None
    if not assets:
        monkeypatch.setattr(plates, "load_game_sprite", lambda *args: None)
    card = plates.render_plate_progress_card(
        "晓将", 6117 if assets else None, artwork, total_songs=2,
        diff_stats=[("BAS", 2, 2), ("ADV", 1, 2), ("EXP", 0, 2), ("MAS", 0, 0), ("Re:MAS", 0, 1)],
        remaining_examples=["[MAS] " + "长标题" * 50], player_name="玩家",
    )
    assert card.width == 800 and card.height > 600
    assert (card.getpixel((400, 178))[:3] == (255, 0, 0)) == assets


def test_plate_image_and_fallback(monkeypatch):
    records = [NS(song_id=1, level_index=i, title="Song", achievements=ach)
               for i, ach in [(0, 100), (3, 99)]]
    api = NS(query_player_records=AsyncMock(return_value=records))
    cache = object()
    fetch = AsyncMock(return_value=None)
    render = AsyncMock(return_value="encoded")
    monkeypatch.setattr(mai_table, "fetch_player_asset", fetch)
    monkeypatch.setattr(mai_table, "render_image_async", render)

    def query(covers):
        return collect(mai_table.mai_plate_progress_handler(
            event("晓将进度"), api, None, token="test", cover_cache=covers))

    original = query(None)
    fetch.assert_not_awaited()
    assert "1/2 (50.0%)" in original[0]
    assert query(cache) == [("image", "encoded")]
    fetch.assert_awaited_once_with(cache, "maimai", "plate", 6117)
    kwargs = render.await_args.kwargs
    assert kwargs["total_songs"] == 1
    assert kwargs["diff_stats"] == [("BAS", 1, 1), ("ADV", 0, 0), ("EXP", 0, 0), ("MAS", 0, 1)]
    assert kwargs["remaining_examples"] == ["[MAS] Song"]
    render.return_value = None
    assert query(cache) == original
    render.side_effect = RuntimeError()
    assert query(cache) == original
