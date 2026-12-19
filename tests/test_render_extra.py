import pytest
from PIL import Image
from astrbot_plugin_hachikei_chunimai.render import completion as c, trend as t


@pytest.mark.parametrize("mode", ["completion", "ds_table", "unfinished"])
@pytest.mark.parametrize("game", ["maimai", "chunithm"])
def test_table(tmp_path, monkeypatch, game, mode):
    if mode == "unfinished":
        monkeypatch.setattr(c, "_ASSETS_DIR", tmp_path)
    rows = [
        c.CompletionItem(
            i,
            "测试",
            3,
            14.5,
            played=i < 10,
            completed=i < 5,
            fc="fc" if game == "maimai" else "alljustice",
            score=1005000,
            achievements=100,
            rate="sss",
        )
        for i in range(13)
    ]
    im = c.render_completion_table(
        "表",
        "测试",
        [("14.5", rows)],
        {0: Image.new("RGB", (50, 50))},
        mode=mode,
        game=game,
        total_count=13,
        completed_count=5,
    )
    assert im.width == 1560 and im.height == (358 if mode == "unfinished" else 494)
    assert im.getchannel("A").getextrema() == (255, 255)


@pytest.mark.parametrize("values", [[1], [5, 5], [1, 2, 4, 3], list(range(18))])
@pytest.mark.parametrize("game", ["maimai", "chunithm"])
def test_trend(tmp_path, monkeypatch, values, game):
    if len(values) == 1:
        monkeypatch.setattr(t, "_ASSETS_DIR", tmp_path)
    im = t.render_rating_trend("画图", game, [t.TrendPoint(str(i), v) for i, v in enumerate(values)])
    assert im.size == (1280, 680)
    assert im.getchannel("A").getextrema() == (255, 255)
