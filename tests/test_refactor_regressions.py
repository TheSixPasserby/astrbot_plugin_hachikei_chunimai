"""重构修复回归测试：锁定本次架构优化修复的 10 个具体 bug 与关键行为。"""

from __future__ import annotations

import asyncio

from astrbot_plugin_hachikei_chunimai.commands.account import AccountService
from astrbot_plugin_hachikei_chunimai.commands.alias import (
    alias_agree_handler,
    alias_apply_handler,
    alias_local_apply_handler,
    alias_push_handler,
)
from astrbot_plugin_hachikei_chunimai.commands.help import HELP_SECTIONS, build_help_text
from astrbot_plugin_hachikei_chunimai.commands.mai_score import mai_ginfo_handler, mai_score_line_handler
from astrbot_plugin_hachikei_chunimai.commands.mai_table import mai_rating_table_handler, mai_rise_score_handler
from astrbot_plugin_hachikei_chunimai.commands.nlp import NlpService
from astrbot_plugin_hachikei_chunimai.core.models import BasicInfo, Chart, Music, Notes1, Stats
from astrbot_plugin_hachikei_chunimai.core.pending import PendingManager
from astrbot_plugin_hachikei_chunimai.core.storage import GroupConfigStore, UserStore
from astrbot_plugin_hachikei_chunimai.data.mai_data import AliasList, MusicDataManager, MusicList


class _FakeResult:
    def __init__(self, text: str = "") -> None:
        self.text = text

    def message(self, text: str):
        self.text = text
        return self

    def use_markdown(self, _flag: bool):
        return self

    def base64_image(self, b64: str):
        self.b64 = b64
        return self


class _FakeEvent:
    def __init__(self, msg: str, *, gid: str = "g1", uid: str = "1001", platform: str = "aiocqhttp") -> None:
        self._msg = msg
        self._gid = gid
        self._uid = uid
        self._platform = platform
        self.unified_msg_origin = f"{platform}:GroupMessage:{gid}" if gid else ""

    def get_message_str(self) -> str:
        return self._msg

    def get_group_id(self) -> str:
        return self._gid

    def get_sender_id(self) -> str:
        return self._uid

    def get_self_id(self) -> str:
        return "bot_self"

    def get_platform_name(self) -> str:
        return self._platform

    def get_messages(self) -> list:
        return []

    def plain_result(self, text: str):
        return _FakeResult(text)

    def make_result(self):
        return _FakeResult()


async def _collect(agen) -> list[str]:
    return [getattr(r, "text", str(r)) async for r in agen]


def _sample_music(mid: str = "10123", title: str = "测试曲目", *, zero_notes: bool = False) -> Music:
    notes = Notes1(0, 0, 0, 0) if zero_notes else Notes1(100, 20, 10, 5)
    return Music(
        id=mid,
        title=title,
        type="DX",
        ds=[8.0, 9.5, 11.5, 13.6],
        level=["8", "9+", "11+", "13+"],
        cids=[1, 2, 3, 4],
        charts=[Chart(notes=notes, charter="谱师A") for _ in range(4)],
        basic_info=BasicInfo(
            title=title, artist="曲师A", genre="流行", bpm=180, release_date="",
            **{"from": "FESTiVAL", "is_new": False},
        ),
        stats=[None, None, None, Stats(cnt=20000, fit_diff=13.5, avg=98.2, avg_dx=2100, std_dev=1.1, dist=[0] * 14)],
    )


def test_nlp_group_does_not_swallow_commands_when_guess_unsolved(tmp_path):
    """回归：群聊中未猜中猜歌时，不能吞掉今日mai / 定数表等自然语言指令。"""
    mgr = MusicDataManager(api=None, data_dir=tmp_path)
    mgr.music_list.append(_sample_music())

    class _Rt:
        music_data = mgr
        chu_data = None
        api = None
        lxns = None

        def is_group_disabled(self, _e): return False
        def resolve_game(self, _e): return "maimai"
        def get_qq(self, _e): return None
        def get_df_token(self, _e): return ""
        def get_prober(self, _e, _g): return "divingfish"

    svc = NlpService(_Rt())
    out_fortune = asyncio.run(_collect(svc.handle(_FakeEvent("今日mai", gid="12345"))))
    assert out_fortune and "今日运势" in out_fortune[0]

    out_table = asyncio.run(_collect(svc.handle(_FakeEvent("13+定数表", gid="12345"))))
    assert out_table and "13+ 定数表" in out_table[0]


def test_pending_manager_replaces_and_cancels_tasks():
    async def _run():
        pm: PendingManager[str] = PendingManager()
        fired = []

        async def _cb1():
            fired.append("first")

        async def _cb2():
            fired.append("second")

        pm.start("u1", "a", ttl_seconds=0.05, on_timeout=_cb1)
        pm.start("u1", "b", ttl_seconds=0.2, on_timeout=_cb2)
        assert pm.peek("u1") == "b"
        await asyncio.sleep(0.08)
        assert fired == []  # 旧超时任务已被取消
        pm.cancel_all()
        assert len(pm) == 0

    asyncio.run(_run())


def test_account_try_df_token_concurrent_safe_and_status_checks_df_token(tmp_path):
    async def _run():
        us = UserStore(tmp_path)
        gs = GroupConfigStore(tmp_path)
        svc = AccountService(us, gs, {}, None)
        ev_start = _FakeEvent("绑定水鱼", uid="u42")
        _ = await _collect(svc.bind_divingfish(ev_start))
        assert svc.has_pending_df("aiocqhttp:u42")

        valid_token = "t" * 60
        out = await _collect(svc.try_pending(_FakeEvent(f"@bot {valid_token}", uid="u42")))
        assert any("绑定成功" in m for m in out)
        assert not svc.has_pending_df("aiocqhttp:u42")

        status = await _collect(svc.account_status(_FakeEvent("账号状态", uid="u42")))
        assert "还没有绑定任何查分方式" not in status[0]
        svc.cancel_all()

    asyncio.run(_run())


def test_remove_lxns_token_cleans_refresh_and_empty_record(tmp_path):
    async def _run():
        us = UserStore(tmp_path)
        await us.set_lxns_token("k1", "acc", "ref", expires_at=99999.0)
        await us.remove_lxns_token("k1")
        assert us.get_lxns_token("k1") == ""
        assert us.get_lxns_refresh_token("k1") == ""
        assert us.get_lxns_expires_at("k1") == 0.0
        assert "k1" not in us._data

    asyncio.run(_run())


def test_ginfo_zero_dist_no_unbound_local_error(tmp_path):
    mgr = MusicDataManager(api=None, data_dir=tmp_path)
    mgr.music_list.append(_sample_music())
    out = asyncio.run(_collect(mai_ginfo_handler(_FakeEvent("maiginfo 10123 紫"), None, mgr)))
    assert out and "全球统计" in out[0]


def test_scoreline_english_command_and_zero_notes_guard(tmp_path):
    mgr = MusicDataManager(api=None, data_dir=tmp_path)
    mgr.music_list.append(_sample_music("10123", "零物量测试", zero_notes=True))
    out_zero = asyncio.run(_collect(mai_score_line_handler(_FakeEvent("mailine 100.5% 10123 紫"), mgr)))
    assert out_zero and "总物量为 0" in out_zero[0]

    mgr.music_list.clear()
    mgr.music_list.append(_sample_music("10123", "正常曲目", zero_notes=False))
    out_ok = asyncio.run(_collect(mai_score_line_handler(_FakeEvent("mailine 100.0% 10123 紫"), mgr)))
    assert out_ok and "允许 TAP GREAT" in out_ok[0]


def test_maitable_and_mairise_english_commands_and_lxns_path(tmp_path):
    mgr = MusicDataManager(api=None, data_dir=tmp_path)
    mgr.music_list.append(_sample_music("10123", "测试曲目"))
    out_table = asyncio.run(_collect(mai_rating_table_handler(_FakeEvent("maitable 13+"), mgr)))
    assert out_table and "13+ 定数表" in out_table[0]

    class FakeLxns:
        async def oauth_get_player(self, token, game):
            return {"friend_code": 123456, "name": "p"}

        async def oauth_get_bests(self, token, game):
            return {
                "standard": [],
                "dx": [{"id": 123, "song_name": "测试曲目", "type": "dx", "level_index": 3, "achievements": 98.0, "dx_rating": 270}],
            }

    out_rise = asyncio.run(_collect(mai_rise_score_handler(
        _FakeEvent("mairise 13+ 1"), None, mgr, prober="lxns", lxns=FakeLxns(), lxns_token="tok"
    )))
    assert out_rise and "测试曲目" in out_rise[0]


def test_alias_english_commands_and_add_local_alias(tmp_path):
    async def _run():
        mgr = MusicDataManager(api=None, data_dir=tmp_path)
        music = _sample_music("10123", "别名测试曲")
        mgr.music_list.append(music)

        out = await _collect(alias_local_apply_handler(_FakeEvent("aliaslocal 10123 测试外号"), mgr))
        assert out and "已添加" in out[0]
        assert "测试外号" in mgr.get_aliases_for_music("10123")

        gs = GroupConfigStore(tmp_path)
        out_push = await _collect(alias_push_handler(_FakeEvent("aliastoggle on", gid="g88"), gs))
        assert out_push and "已开启" in out_push[0]
        assert gs.is_alias_push_enabled("g88")

        # 非数字用户 ID 不崩溃
        out_apply = await _collect(alias_apply_handler(_FakeEvent("aliasadd 10123 新外号", uid="abc_user"), None, mgr))
        assert out_apply and "非纯数字" in out_apply[0]
        out_vote = await _collect(alias_agree_handler(_FakeEvent("aliasvote TAG1", uid="abc_user"), None))
        assert out_vote and "非纯数字" in out_vote[0]

    asyncio.run(_run())


def test_build_help_text_generated_from_help_sections():
    text = build_help_text("chunithm", "maimai")
    assert "CHUNITHM" in text and "群默认: **maimai DX**" in text
    for sec in HELP_SECTIONS.values():
        assert sec["title"] in text
        for cmd in sec["commands"]:
            assert cmd["cmd"] in text


def test_music_and_alias_list_safe_lookup():
    ml = MusicList([_sample_music("10123", "曲A")])
    assert ml.by_id("10123") is not None
    assert ml.by_id("bad_id") is None
    assert ml.by_title("曲A") is not None

    al = AliasList()
    assert al.by_id("not_a_number") == []


def test_appearance_commands_and_persistence(tmp_path):
    async def run():
        users = UserStore(tmp_path)
        groups = GroupConfigStore(tmp_path)
        service = AccountService(users, groups, {}, None)
        uid = "aiocqhttp:1001"
        await groups.set_group_game_mode("g1", "chunithm")
        cases = [
            (service.set_icon, "设置头像", "123", "mai_icon_id"),
            (service.set_plate, "设置牌子", "456", "chu_plate_id"),
            (service.set_plate, "设置牌子 舞萌", "789", "mai_plate_id"),
            (service.set_frame, "设置背景框", "12", "mai_frame_id"),
            (service.set_theme, "切换主题", "魔法", "b50_theme"),
        ]
        for handler, cmd, value, key in cases:
            await _collect(handler(_FakeEvent(f"{cmd} {value}")))
            assert users.get_pref(uid, key) == ("magical" if value == "魔法" else value)
        copy = users.get_prefs(uid)
        copy.clear()
        assert len(users.get_prefs(uid)) == 5
        assert UserStore(tmp_path).get_prefs(uid) == users.get_prefs(uid)
        assert users.get_pref("other", "b50_theme", "prism") == "prism"
        assert "magical" in (await _collect(service.account_status(_FakeEvent("账号状态"))))[0]
        for handler, cmd, _, key in cases:
            before = users.get_pref(uid, key)
            await _collect(handler(_FakeEvent(f"{cmd} ../invalid")))
            assert users.get_pref(uid, key) == before
            await _collect(handler(_FakeEvent(f"{cmd} 重置")))
            assert users.get_pref(uid, key) == ""
        assert uid not in UserStore(tmp_path)._data

    asyncio.run(run())


def test_player_asset_cache_isolation_and_failure():
    from unittest.mock import AsyncMock
    from astrbot_plugin_hachikei_chunimai.commands.score_common import fetch_player_asset

    async def run():
        cache = AsyncMock()
        cache.get_image_url.side_effect = TimeoutError
        for game in ("maimai", "chunithm"):
            assert await fetch_player_asset(cache, game, "plate", {"id": 42}) is None
            cache.get_image_url.assert_called_with(
                f"https://assets2.lxns.net/{game}/plate/42.png",
                cache_key=f"lxns_{game}_plate_42", timeout=3.0,
            )
        assert await fetch_player_asset(cache, "maimai", "frame", "../1") is None
        assert cache.get_image_url.await_count == 2

    asyncio.run(run())
