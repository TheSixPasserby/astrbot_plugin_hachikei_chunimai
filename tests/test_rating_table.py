"""双游戏速查表的公式、区间、地板及离线回退。"""
import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from astrbot_plugin_hachikei_chunimai.commands import prober_ext as ext
from astrbot_plugin_hachikei_chunimai.core.context import UserCredentials
from astrbot_plugin_hachikei_chunimai.data.mai_data import MusicDataManager
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore, chu_rating
from astrbot_plugin_hachikei_chunimai.render import rating_table


@pytest.mark.parametrize("text,mai,chu", [
    ("", (135, 149), (135, 150)),
    ("14", (140, 145), (140, 144)),
    ("14+", (146, 149), (145, 149)),
    ("15", (150, 150), (150, 154)),
    ("13.8", (133, 143), (133, 143)),
    ("1.0", (10, 15), (10, 15)),
    ("15.5", (150, 155), (150, 157)),
    ("13.6-14.2", (136, 142), (136, 142)),
    ("12 15", (120, 135), (120, 135)),
])
def test_range(text, mai, chu):
    assert ext._rating_range(text, ext.MAI) == mai
    assert ext._rating_range(text, ext.CHU) == chu
    assert ext._rating_range("15+", ext.CHU) == (155, 157)


@pytest.mark.parametrize("game", [ext.MAI, ext.CHU])
def test_matrix(game):
    chu = game == ext.CHU
    floors = {"o30": 16.2} if chu else {"b35": 309, "b15": 296}
    data = ext.rating_table_data(game, ext._rating_range("", game), floors)
    for i, row in enumerate(data.rows):
        ds = (135 + i) / 10
        assert row.ds_label == f"{ds:.1f}"
        if chu:
            expected = [f"{chu_rating(ds, s):.2f}" for s in (975000, 990000, 1000000, 1005000, 1007500, 1009000)]
        else:
            expected = [str(MusicDataManager.compute_ra(ds, a)) for a in (97, 98, 99, 99.5, 100, 100.5)]
        assert [c.value_text for c in row.cells] == expected
    before = repr(data)
    image = rating_table.render_rating_table_card(data)
    assert isinstance(image, Image.Image) and image.mode == "RGB"
    assert image.width >= 1000 and image.height >= 1200
    assert repr(data) == before


def run_handler(rt, text, game=ext.MAI):
    event = SimpleNamespace(get_message_str=lambda: "ra表 " + text, plain_result=str)

    async def collect():
        return [r async for r in ext.rating_table_handler(event, rt, game=game)]

    result, = asyncio.run(collect())
    return result


@pytest.mark.parametrize("flag", ["文字", "纯文本", "text"])
def test_unbound_text(monkeypatch, flag):
    rt = SimpleNamespace(resolve_credentials=AsyncMock(return_value=UserCredentials(None, "", "")))
    fetch = AsyncMock()
    render = AsyncMock()
    monkeypatch.setattr(ext, "_player", fetch)
    monkeypatch.setattr(ext, "render_image_async", render)
    result = run_handler(rt, "14 " + flag)
    assert "14.0 ~ 14.5" in result and "SSS+" in result and "地板" not in result
    assert len({len(line) for line in result.splitlines()[2:]}) == 1
    fetch.assert_not_awaited()
    render.assert_not_awaited()


@pytest.mark.parametrize("game", [ext.MAI, ext.CHU])
def test_bound_and_offline(monkeypatch, game):
    rt = SimpleNamespace(resolve_credentials=AsyncMock(return_value=UserCredentials(123, "", "")),
                         chu_data=SimpleNamespace(songs={}))
    scores = [UnifiedScore(i, "song", 3, rating=16.2 if game == ext.CHU else 302 if i < 35 else 290)
              for i in range(50)]
    player = SimpleNamespace(scores=scores, b15_keys={(i, 3) for i in range(35, 50)}, partial=False)
    fetch = AsyncMock(return_value=player)
    render = AsyncMock(return_value=None)
    monkeypatch.setattr(ext, "_player", fetch)
    monkeypatch.setattr(ext, "render_image_async", render)
    result = run_handler(rt, "14", game)
    assert "地板" in result and "SSS+" in result
    data = render.await_args.args[1]
    if game == ext.CHU:
        assert data.rows[2].cells[4] == rating_table.RatingMatrixCell("16.20")
        assert data.rows[3].cells[4].highlight == "o30"
    else:
        assert data.rows[0].cells[4] == rating_table.RatingMatrixCell("302", "b15")
        assert data.rows[0].cells[5].highlight == "both"
    fetch.side_effect = OSError()
    assert "地板" not in run_handler(rt, "14", game)
    assert all(not c.highlight for row in render.await_args.args[1].rows for c in row.cells)


def test_render_imports():
    tree = ast.parse(Path(rating_table.__file__).read_text("utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert (node.level, node.module) in {
                (0, "dataclasses"), (0, "PIL"), (1, "canvas"), (1, "font"), (1, "sprites")
            }
        assert not isinstance(node, ast.Import)
