import asyncio
from types import SimpleNamespace as NS

from astrbot_plugin_hachikei_chunimai.commands.nlp import NlpService
from astrbot_plugin_hachikei_chunimai.core.storage import ArcadeStore


def test_store(tmp_path):
    async def run():
        store = ArcadeStore(tmp_path)
        assert (await store.add_arcade("g", "立丰", ["lf"]))[0]
        assert (await store.add_arcade("b", "立丰"))[0]
        assert not (await store.add_arcade("g", "LF"))[0]
        assert not (await store.add_arcade("g", "A", ["b", "B"]))[0]
        assert (await store.add_arcade("g", "A"))[0]
        assert not (await store.add_alias("g", "A", "LF"))[0]
        assert not (await store.add_alias("g", "A", "立丰"))[0]
        assert not (await store.remove_alias("g", "lf", "A"))[0]
        assert await store.set_count("g", "LF", 150) == ("立丰", 99)
        assert await store.delta_count("g", "lf", -120) == ("立丰", 0)
        await asyncio.gather(*(store.delta_count("g", "lf", 1, "test") for _ in range(10)))
        saved = ArcadeStore(tmp_path)
        assert saved.resolve("g", "lf")[1]["updated_by"] == "test"
        assert saved.resolve("g", "立丰")[1]["count"] == 10
        assert saved.resolve("b", "立丰")[1]["count"] == 0
        assert (await saved.remove_arcade("g", "LF"))[0]
        assert not ArcadeStore(tmp_path).resolve("g", "立丰")
    asyncio.run(run())


def event(text, gid="g"):
    return NS(get_group_id=lambda: gid, get_sender_id=lambda: "u", get_message_str=lambda: text, plain_result=str)


async def reply(gen):
    return "".join([s async for s in gen])


def test_commands(tmp_path):
    async def run():
        svc = NlpService(NS(arcade_store=ArcadeStore(tmp_path))).arcade
        assert "群聊" in await reply(svc.query(event("j", "")))
        assert "群聊" in await reply(svc.manage(event("排卡管理", "")))
        assert "暂无" in await reply(svc.query(event("j")))
        assert "添加机厅" in await reply(svc.manage(event("排卡管理")))
        for args, expected in [("添加机厅 A a1", "已添加"), ("查看别名 A", "a1"),
                               ("添加别名 A a2", "a2"), ("删除别名 A a1", "已删除"),
                               ("删除别名 a2", "已删除"), ("删除机厅 A", "已删除")]:
            assert expected in await reply(svc.manage(event("排卡管理 " + args)))
        for key, args in [("添加机厅", "A"), ("添加别名", "A AA"), ("删除别名", "AA"), ("删除机厅", "A")]:
            assert "已" in await reply(svc.manage(event("cmd " + args), key))
    asyncio.run(run())


def test_nlp(tmp_path):
    async def run():
        store = ArcadeStore(tmp_path)
        nlp = NlpService(NS(arcade_store=store, music_data=NS(guess_manager=NS(is_active=lambda gid: False)), is_group_disabled=lambda e: False))
        assert not await reply(nlp.handle(event("j")))
        await store.add_arcade("g", "立丰", ["dyc"])
        await store.add_arcade("g", "另一家", ["dyc1"])
        for text, count in [("立丰几", 0), ("立丰10", 10), ("dyc+1", 11), ("dyc-1", 10),
                            ("dyc++", 11), ("dyc--", 10), ("DYC 5", 5), ("j", 5), ("J", 5),
                            ("立丰几人", 5), ("立丰多少人", 5), ("立丰+999", 99), ("立丰-999", 0)]:
            assert f"{count} 人" in await reply(nlp.handle(event(text)))
        assert "另一家" in await reply(nlp.handle(event("dyc13")))
        store.resolve("g", "立丰")[1]["updated_at"] = 1.0
        assert "非今日数据" in await reply(nlp.handle(event("立丰几")))
        for text in ["立丰今天几人", "今天立丰10", "立丰100", "立丰几？", "聊天", "别家3", "jazz"]:
            assert not await reply(nlp.handle(event(text)))
    asyncio.run(run())
