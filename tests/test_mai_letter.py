import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

from astrbot_plugin_hachikei_chunimai.commands import mai_letter
from astrbot_plugin_hachikei_chunimai.commands.nlp import NlpService


def event(text, gid="g"):
    return NS(get_group_id=lambda: gid, get_message_str=lambda: text, plain_result=str, send=AsyncMock())


def router(n=10):
    info = NS(genre="东方Project", version="", is_new=False)
    songs = [NS(id=i, title="Aa-歌!" if i == 1 else f"Music {i}", level=["14" if i == 1 else "13"],
                ds=[14 if i == 1 else 13], basic_info=info, charts=[], type="DX") for i in range(1, n+1)]
    mgr = NS(music_list=songs, guess_data=songs, get_aliases_for_music=lambda i: [f"Alias{i}"])
    return NlpService(NS(music_data=mgr, is_group_disabled=lambda e: False, is_guess_enabled=lambda e: True,
                         resolve_game=lambda e: "chunithm"))


async def reply(gen):
    return "".join([s async for s in gen])


def test_start_and_cleanup():
    async def run():
        service = router().letter
        assert "群聊" in await reply(service.start(event("mailetter", "")))
        service.rt.is_guess_enabled = lambda e: False
        assert "关闭" in await reply(service.start(event("mailetter")))
        service.rt.is_guess_enabled = lambda e: True
        assert "0/8" in await reply(service.start(event("mailetter")))
        assert len({m.id for m in service.games.peek("g").songs}) == 8
        assert "进行中" in await reply(service.start(event("mailetter")))
        assert "0/1" in await reply(service.start(event("舞萌开字母 14", "b")))
        tasks = [entry.task for entry in service.games._entries.values()]
        service.cancel_all()
        await asyncio.sleep(0)
        assert all(t.done() for t in tasks) and not service.has_active("g")
    asyncio.run(run())


def test_letters():
    async def run():
        nlp = router()
        assert "**-*!" in await reply(nlp.letter.start(event("舞萌开字母 14")))
        assert "单个" in await reply(nlp.handle(event("开字母 aa")))
        result = await reply(nlp.handle(event("开字母a")))
        assert "Aa-*!" in result and "命中 2" in result
        assert "已开字符" in await reply(nlp.handle(event("开字母 A")))
        assert "通关" in await reply(nlp.handle(event("开字母 歌")))
        assert not nlp.letter.has_active("g")
    asyncio.run(run())


def test_songs_and_stop():
    async def run():
        nlp = router(3)
        await reply(nlp.letter.start(event("mailetter")))
        assert "序号" in await reply(nlp.handle(event("开歌 4 wrong")))
        assert "猜错" in await reply(nlp.handle(event("开歌 1 wrong")))
        a, b, c = nlp.letter.games.peek("g").songs
        assert a.title in await reply(nlp.handle(event(f"开歌#1 ALIAS{a.id}")))
        assert "已经" in await reply(nlp.handle(event(f"开歌 1 {a.id}")))
        assert "2/3" in await reply(nlp.handle(event(f"开歌 2 {b.title.lower()}")))
        assert "通关" in await reply(nlp.handle(event(f"开歌 3 {c.id}")))
        await reply(nlp.letter.start(event("mailetter")))
        result = await reply(nlp.handle(event("不玩了")))
        assert result.count("未解出") == 3 and not nlp.letter.has_active("g")
    asyncio.run(run())


def test_timeout(monkeypatch):
    async def run():
        service = router(1).letter
        e = event("mailetter")
        await reply(service.start(e))
        await service.games._entries["g"].task
        assert "时间到" in e.send.await_args.args[0] and not service.has_active("g")
    monkeypatch.setattr(mai_letter, "TIMEOUT", 0)
    asyncio.run(run())
