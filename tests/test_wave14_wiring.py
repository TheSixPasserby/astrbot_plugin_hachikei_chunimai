"""双游戏新命令离线集成，覆盖实际图片编码、文字回退和参数路由。"""

import ast
import base64
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from astrbot_plugin_hachikei_chunimai.commands import chu_score, mai_score, prober_ext as ext
from astrbot_plugin_hachikei_chunimai.commands.score_common import MaiPlayerBundle
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore
from test_milestone2_ginfo_scoreline_chu import _collect, _Ev, _sample_chu_mgr, _sample_mai_mgr


@pytest.fixture
def rt(tmp_path, monkeypatch):
    cache = NS(get=AsyncMock(side_effect=OSError), get_many=AsyncMock(side_effect=OSError))
    runtime = NS(music_data=_sample_mai_mgr(tmp_path), chu_data=_sample_chu_mgr(tmp_path),
                 mai_covers=cache, chu_covers=cache)
    for game, mid in (("mai", 834), ("chu", 2184)):
        score = UnifiedScore(mid, "Orbit", 3, ds=14.9, rating=16 if game == "chu" else 310,
                             achievements=99.98, score=1007000, type="SD")
        p = MaiPlayerBundle("Hachikei", 16, [score], NS(avatar=None), "lxns")
        monkeypatch.setattr(ext, f"fetch_{game}_all_scores", AsyncMock(return_value=p))
    return runtime


@pytest.mark.parametrize("cmd,handler,marker", [
    ("chuop chart 5", ext.chu_op_handler, "Over Power"),
    ("对比 Alice", ext.player_compare_handler, "Rating"),
    ("中二对比 123 456", ext.player_compare_handler, "Rating"),
    ("清牌路线 14+ sss+ 原定数", ext.plate_roadmap_handler, "目标 SSS+"),
    ("中二清牌路线 14 aj", ext.plate_roadmap_handler, "目标 AJ"),
    ("b50分析", ext.best_analysis_handler, "B35"),
    ("o30分析", ext.best_analysis_handler, "O30"),
    ("o30分析 b50", ext.best_analysis_handler, "N20"),
    ("mailine sss+ 834 紫", mai_score.mai_score_line_handler, "允许 TAP GREAT"),
    ("chuline sss 2184 紫", chu_score.chu_score_line_handler, "允许 JUSTICE"),
])
def test_image_text_and_fallback(rt, monkeypatch, cmd, handler, marker):
    module = ext
    args, kwargs = (rt,), {}
    if cmd.startswith("mailine"):
        module, args = mai_score, (rt.music_data, rt.mai_covers)
    elif cmd.startswith("chuline"):
        module, args = chu_score, (rt.chu_data, rt.chu_covers)
    elif handler != ext.chu_op_handler:
        kwargs["game"] = ext.CHU if cmd.startswith(("中二", "o30")) else ext.MAI

    def run(suffix=""):
        result, = _collect(handler(_Ev(cmd + suffix), *args, **kwargs))
        return result

    image = run()
    assert image.kind == "image" and len(base64.b64decode(image.b64)) > 1000
    if cmd.startswith("对比"):
        assert [c.kwargs for c in ext.fetch_mai_all_scores.await_args_list] == [{}, {"username": "Alice"}]
    if cmd.startswith("中二对比"):
        assert [c.kwargs["friend_code"] for c in ext.fetch_chu_all_scores.await_args_list] == [123, 456]
    render = AsyncMock(return_value=None)
    monkeypatch.setattr(module, "render_image_async", render)
    text = run(" 文字").text
    assert marker in text
    render.assert_not_awaited()
    assert run().text == text
    render.assert_awaited_once()
    card = render.await_args.args[1]
    if cmd.startswith("o30"):
        assert card.total_rating == round(16 / (50 if "b50" in cmd else 30), 2)
    if cmd.startswith("清牌路线"):
        assert card.total_charts == 1 and card.goal == "sss+"
    if cmd.startswith(("mailine", "chuline")):
        assert card.rows[0].max_count == ("≤ 17" if module is mai_score else "≤ 625")


@pytest.mark.parametrize("label,goal", [
    ("真将", "sss"), ("超极", "fc"), ("舞神", "ap"), ("霸者", "clear"),
    ("桃舞舞", "fdx"), ("晓将", "sss"), ("14+", "sss"), ("13+ ap", "ap"),
])
def test_roadmap_filters(rt, monkeypatch, label, goal):
    q = ext.parse_mai_filter(label)
    song = rt.music_data.music_list[0]
    if q.version_labels:
        song.basic_info.version = q.version_labels[0]
    render = AsyncMock(return_value=None)
    monkeypatch.setattr(ext, "render_image_async", render)
    _collect(ext.plate_roadmap_handler(_Ev("清牌路线 " + label), rt))
    card = render.await_args.args[1]
    assert card.goal == goal
    assert card.total_charts == (5 if label in ("舞神", "霸者") else 4 if q.versions else 1)


@pytest.mark.parametrize("cmd,handler,game", [
    ("对比", ext.player_compare_handler, ext.MAI),
    ("中二对比 Alice", ext.player_compare_handler, ext.CHU),
    ("清牌路线 纯文本", ext.plate_roadmap_handler, ext.MAI),
    ("中二清牌路线 14 ap", ext.plate_roadmap_handler, ext.CHU),
    ("b50分析 b50", ext.best_analysis_handler, ext.MAI),
    ("o30分析 abc", ext.best_analysis_handler, ext.CHU),
])
def test_usage(rt, cmd, handler, game):
    result, = _collect(handler(_Ev(cmd), rt, game=game))
    assert result.text.startswith(("用法", "中二对比请", "无法识别条件"))
    ext.fetch_mai_all_scores.assert_not_awaited()
    ext.fetch_chu_all_scores.assert_not_awaited()


def test_registration():
    expected = {
        "对比": {"pk", "maipk", "舞萌对比"}, "中二对比": {"chupk", "中二pk"},
        "清牌路线": {"牌子路线", "攻坚路线", "plateroadmap"},
        "中二清牌路线": {"中二称号路线", "中二攻坚路线", "churoadmap"},
        "b50分析": {"成分分析", "底分体检", "maianalyze"},
        "o30分析": {"中二分析", "中二体检", "chuanalyze"},
    }
    tree = ast.parse((Path(__file__).parents[1] / "main.py").read_text("utf-8"))
    for node in ast.walk(tree):
        for d in getattr(node, "decorator_list", []):
            if isinstance(d, ast.Call) and getattr(d.func, "id", "") == "command":
                name = ast.literal_eval(d.args[0])
                if name in expected:
                    assert ast.get_docstring(node)
                    assert ast.literal_eval(next(k.value for k in d.keywords if k.arg == "alias")) == expected.pop(name)
    assert not expected
