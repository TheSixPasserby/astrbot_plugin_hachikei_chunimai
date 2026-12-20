"""玩家画像、Over Power 与命令入口的离线集成测试。"""

import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import pytest

from astrbot_plugin_hachikei_chunimai.commands import prober_ext as ext
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore


@pytest.fixture
def query(monkeypatch):
    scores = [UnifiedScore(1, "Orbit", i, ds=14.7, genre="原创", score=1009200,
                           achievements=100.51, fc="AP", full_combo="AJ") for i in (2, 3)]
    player = NS(scores=scores, name="Tester", rating=16, meta=NS(avatar="avatar"))
    rt = NS(chu_data=NS(songs={i: NS(
        id=i, title=str(i), disabled=False, version="",
        difficulties=[dict(difficulty=d, level_value=14.7) for d in (2, 3)]
    ) for i in (1, 2)}))
    monkeypatch.setattr(ext, "_player", AsyncMock(return_value=player))
    monkeypatch.setattr(ext, "render_image_async", AsyncMock(return_value="pic"))
    monkeypatch.setattr(ext, "image_result", lambda event, pic: pic)

    def run(text):
        event = NS(get_message_str=lambda: text, plain_result=str)

        async def collect():
            if text.startswith("chuop"):
                gen = ext.chu_op_handler(event, rt)
            else:
                game = ext.CHU if text.startswith("中二") else ext.MAI
                gen = ext.player_profile_handler(event, rt, game=game)
            result, = [r async for r in gen]
            return result

        return asyncio.run(collect())

    return run


@pytest.mark.parametrize("text,best,n,count", [
    ("chuop", True, 10, "1 / 2"), ("chuop 按谱面 5", False, 5, "2 / 4"),
])
def test_op(query, monkeypatch, text, best, n, count):
    spy = Mock(wraps=ext.analyze_chu_op)
    monkeypatch.setattr(ext, "analyze_chu_op", spy)
    assert query(text) == "pic"
    fn, card, covers, avatar = ext.render_image_async.await_args.args
    assert fn is ext.render_chu_op_card and avatar == "avatar" and covers == {}
    assert card.mode_label == ("按曲最佳" if best else "按谱面")
    result = query(text + " 文字")
    ext.render_image_async.assert_awaited_once()
    assert "Tester 的 CHUNITHM Over Power" in result and f"已玩 / 收录：{count}" in result
    assert spy.call_args.kwargs == dict(per_song_best=best, top_n=n)


@pytest.mark.parametrize("arg", ["0", "21", "2 3", "未知"])
def test_op_usage(query, arg):
    assert query("chuop " + arg).startswith("用法")
    ext._player.assert_not_awaited()


@pytest.mark.parametrize("cmd,game,lamp", [
    ("个人分析", ext.MAI, "AP"), ("中二个人分析", ext.CHU, "AJ"),
])
def test_profile(query, cmd, game, lamp):
    assert query(cmd) == "pic"
    fn, card, avatar = ext.render_image_async.await_args.args
    assert fn is ext.render_profile_card and avatar == "avatar"
    assert card.game == game and card.player_name == "Tester"
    assert card.genres[0]["genre"] == "原创" and card.combo_counts[lamp] == 2
    assert any(row["level"] == "14+" and row["played"] == 2 for row in card.levels)
    text = query(cmd + " 文字")
    assert "原创" in text and "14+：2 谱" in text and f"{lamp} 2" in text
    ext.render_image_async.assert_awaited_once()
    ext.render_image_async.return_value = None
    assert query(cmd) == text


def test_registration():
    tree = ast.parse((Path(__file__).parents[1] / "main.py").read_text("utf-8"))
    commands = {d.args[0].value: (node, d) for node in ast.walk(tree)
                if isinstance(node, ast.AsyncFunctionDef) for d in node.decorator_list
                if isinstance(d, ast.Call) and isinstance(d.func, ast.Name) and d.func.id == "command"}
    for name, aliases in {
        "chuop": {"中二op", "中二OP", "op分析", "overpower"},
        "个人分析": {"玩家画像", "舞萌画像", "maiprofile"},
        "中二个人分析": {"中二画像", "中二玩家画像", "chuprofile"},
    }.items():
        node, decorator = commands[name]
        assert ast.get_docstring(node)
        assert ast.literal_eval(next(k.value for k in decorator.keywords if k.arg == "alias")) == aliases
