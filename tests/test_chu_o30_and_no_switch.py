"""中二全曲排名、双游戏固定入口与跨曲库别名。"""

from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from PIL import ImageDraw

from astrbot_plugin_hachikei_chunimai.commands import chu_score as chu
from astrbot_plugin_hachikei_chunimai.commands.admin import AdminService
from astrbot_plugin_hachikei_chunimai.commands.nlp import NlpService
from astrbot_plugin_hachikei_chunimai.core.context import PluginRuntime
from astrbot_plugin_hachikei_chunimai.core.storage import GroupConfigStore, UserStore
from astrbot_plugin_hachikei_chunimai.render import b30
from test_plugin_load import plugin_cls
from test_prober_ext import Event, rt, run


def row(i, rating, score=1008000, index=3):
    return dict(id=i, song_name=f"Song{i}", level_index=index, rating=rating, score=score, is_new=i % 2)


def test_overall_ranks_all_versions_and_deduplicates():
    rows = [row(i, i / 2) for i in range(1, 35)]
    rows += [row(1, 18), row(1, 18, 1009000), row(1, 17, 1010000),
             row(2, 20, index=5), row(99, 21), row(4, 0)]
    scores, rating = chu.select_chu_o30(rows, {(4, 3): 0}, NS(songs={99: NS(disabled=True)}))
    assert [s.music_id for s in scores] == [1, *range(34, 5, -1)]
    assert scores[0].score == 1009000
    assert rating == round((18 + sum(range(6, 35)) / 2) / 30, 2)


def test_short_pool_recalculates_and_divides_by_thirty():
    rows = [row(1, None), row(1, 14, index=2), row(2, 0)]
    scores, rating = chu.select_chu_o30(rows, {(1, 3): 14, (2, 3): 0}, NS())
    assert [s.rating for s in scores] == [chu.chu_rating(14, 1008000), 14]
    assert rating == round(sum(s.rating for s in scores) / 30, 2)
    assert chu.select_chu_o30([], {}, NS()) == ([], 0.0)


@pytest.mark.parametrize("oauth", [False, True])
@pytest.mark.parametrize("source", ["full", "empty", "error"])
def test_o30_data_and_output(rt, monkeypatch, oauth, source):
    player = {"name": "P", "rating": 99}
    monkeypatch.setattr(chu, "resolve_lxns_player", AsyncMock(return_value=(player, 42, oauth)))
    full = AsyncMock(return_value=[row(1, 15)] if source == "full" else [],
                     side_effect=RuntimeError if source == "error" else None)
    bests = AsyncMock(return_value=dict(bests=[row(1, 15)], new_bests=[row(2, 16)],
                                       selections=[row(3, 17), row(1, 14)]))
    api = NS(oauth_get_scores=full, oauth_get_bests=bests) if oauth else NS(chu_scores=full, chu_bests=bests)
    render = AsyncMock(return_value="image" if oauth else None)
    monkeypatch.setattr(chu, "render_image_async", render)
    result, = run(chu.chu_b30_handler(Event("o30"), api, rt.chu_data, qq=1, lxns_token="t",
                                      cover_cache=rt.chu_covers, o30=True))
    args = ("t", "chunithm") if oauth else (42,)
    full.assert_awaited_once_with(*args)
    if source == "full":
        bests.assert_not_awaited()
        expected, ids = 0.5, [1]
    else:
        bests.assert_awaited_once_with(*args)
        expected, ids = 1.6, [3, 2, 1]
    renderer, name, rating, sections, _ = render.await_args.args
    assert renderer is chu.render_b30 and name == "P" and rating == expected
    (title, scores), = sections
    assert title == "O30 · 全曲 Best 30"
    assert [s.music_id for s in scores] == ids
    if oauth:
        assert result == "pic:image"
    else:
        assert result.startswith("# 🎵 P 的 CHUNITHM O30 (不分新旧)")
        assert f"O30 Rating (÷30): {expected:.2f}" in result
        assert result.count("| Song") == len(ids)
        assert all(label not in result for label in ("R10", "Selection", "New 20"))


@pytest.mark.parametrize("assets", [True, False])
def test_overall_pill(monkeypatch, tmp_path, assets):
    if not assets:
        monkeypatch.setattr(b30, "_ASSETS_DIR", tmp_path)
    labels = []
    original = ImageDraw.ImageDraw.text

    def capture(self, xy, text, *args, **kwargs):
        if xy[1] == 219:
            labels.append(text)
        return original(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", capture)
    scores = [chu.from_chunithm(row(1, 15), ds=13)]
    img = b30.render_b30("P", 0.5, [("O30 · 全曲 Best 30", scores)], {})
    assert img.height > 300
    assert labels == ["O30   15.00"]


def test_fixed_commands(plugin_cls):
    async def route(event, game, **options):
        yield game, options

    plugin = NS(rt=NS(is_group_disabled=lambda e: False), _route_b50=route)
    assert run(plugin_cls._b50(plugin, Event("b50"))) == [("maimai", {})]
    assert run(plugin_cls._chu_b30(plugin, Event("b30"))) == [("chunithm", {})]
    assert run(plugin_cls._chu_o30(plugin, Event("o30"))) == [("chunithm", {"chu_o30": True})]
    for cls, prefix in [(PluginRuntime, "resolve"), (AdminService, "switch"), (plugin_cls, "_switch")]:
        assert not hasattr(cls, prefix + "_game")
    for store in (UserStore, GroupConfigStore):
        assert not any(name.endswith("_game_" + "mode") for name in vars(store))


@pytest.mark.parametrize("prefix", ["", "中二"])
@pytest.mark.parametrize("suffix", ["有什么别名", " 是什么歌"])
def test_alias_fallback(rt, prefix, suffix):
    rt.chu_data.aliases[1] = ["秋曲"]
    result, = run(NlpService(rt).handle(Event(prefix + "秋曲" + suffix)))
    assert "Test" in result
    assert "Test0" in run(NlpService(rt).handle(Event("Test0" + suffix)))[0]


@pytest.mark.parametrize("text,theme", [("help", "maimai"), ("帮助 chu", "chunithm"), ("help 中二", "chunithm")])
def test_help_theme(plugin_cls, monkeypatch, text, theme):
    async def show(event, current_game):
        yield current_game

    monkeypatch.setattr("astrbot_plugin_hachikei_chunimai.main.help_handler", show)
    plugin = NS(rt=NS(is_group_disabled=lambda e: False))
    assert run(plugin_cls._help(plugin, Event(text))) == [theme]


@pytest.mark.parametrize("text,game,fc", [("r50", "maimai", None), ("r50 chu", "chunithm", None),
                                          ("r50 中二 123456", "chunithm", 123456)])
def test_recent_target(rt, monkeypatch, text, game, fc):
    from astrbot_plugin_hachikei_chunimai.commands import prober_ext as ext

    bundle = AsyncMock(return_value=NS(scores=[], rating=0))
    monkeypatch.setattr(ext, "lxns_bundle", bundle)
    monkeypatch.setattr(ext, "_cards", AsyncMock(return_value="image"))
    event = Event(text)
    assert run(ext.recent_50_handler(event, rt)) == ["image"]
    bundle.assert_awaited_once_with(rt, event, game, "recents", fc)


def test_filtered_overall_uses_same_ranking(rt, monkeypatch):
    from astrbot_plugin_hachikei_chunimai.commands import prober_ext as ext

    scores = [chu.from_chunithm(dict(r, full_combo="alljustice")) for r in
              [row(1, 15), row(1, 14), row(2, 18, index=5)]]
    monkeypatch.setattr(ext, "_player", AsyncMock(return_value=NS(scores=scores)))
    cards = AsyncMock(return_value="image")
    monkeypatch.setattr(ext, "_cards", cards)
    assert run(NlpService(rt).handle(Event("ajo30"))) == ["image"]
    game, sections, rating = cards.await_args.args[-3:]
    assert game == "chunithm" and rating == 0.5
    (title, rows), = sections
    assert title.startswith("O30") and rows == scores[:1]
