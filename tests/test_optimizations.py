"""优化与缺陷修复回归测试：路由优先级、O(1) 索引、并发去重、全量等级进度与 DAG 边界。"""

from __future__ import annotations

import ast
import asyncio
import os
import time
from io import BytesIO
from pathlib import Path

from PIL import Image

from astrbot_plugin_hachikei_chunimai.clients.cover import CoverCache
from astrbot_plugin_hachikei_chunimai.commands.mai_table import mai_level_progress_handler
from astrbot_plugin_hachikei_chunimai.commands.score_common import resolve_lxns_player
from astrbot_plugin_hachikei_chunimai.core.context import PluginRuntime
from astrbot_plugin_hachikei_chunimai.core.models import BasicInfo, Chart, Music, Notes1, PlayInfoDev
from astrbot_plugin_hachikei_chunimai.data.mai_data import MusicDataManager, MusicList

_ROOT = Path(__file__).resolve().parent.parent


class _FakeResult:
    def __init__(self, text: str = "") -> None:
        self.text = text

    def message(self, text: str):
        self.text = text
        return self


class _FakeEvent:
    def __init__(self, msg: str, *, uid: str = "u1", platform: str = "aiocqhttp", msgs: list | None = None) -> None:
        self._msg = msg
        self._uid = uid
        self._platform = platform
        self._msgs = msgs or []

    def get_message_str(self) -> str:
        return self._msg

    def get_sender_id(self) -> str:
        return self._uid

    def get_platform_name(self) -> str:
        return self._platform

    def get_messages(self) -> list:
        return self._msgs

    def plain_result(self, text: str):
        return _FakeResult(text)

    def make_result(self):
        return _FakeResult()


def _sample_music(mid: str, title: str, *, mtype: str = "SD", level: str = "13+") -> Music:
    return Music(
        id=mid,
        title=title,
        type=mtype,
        ds=[8.0, 9.5, 11.5, 13.6],
        level=["8", "9+", "11+", level],
        cids=[1, 2, 3, 4],
        charts=[Chart(notes=Notes1(100, 20, 10, 5), charter="谱师A") for _ in range(4)],
        basic_info=BasicInfo(
            title=title, artist="曲师A", genre="流行", bpm=180, release_date="",
            **{"from": "FESTiVAL", "is_new": False},
        ),
    )


def test_resolve_lxns_player_prefers_explicit_friend_code():
    calls: list[str] = []

    class _FakeLxns:
        async def oauth_get_player(self, token, game):
            calls.append("oauth")
            return {"friend_code": 111, "name": "me"}

        async def chu_player_by_qq(self, qq):
            calls.append(f"qq:{qq}")
            return {"friend_code": 222, "name": "qq"}

        async def chu_player_by_fc(self, fc):
            calls.append(f"fc:{fc}")
            return {"friend_code": fc, "name": "target"}

    player, fc, use_oauth = asyncio.run(
        resolve_lxns_player(_FakeLxns(), "chunithm", lxns_token="tok", qq=12345, friend_code=999999)
    )
    assert player and player["name"] == "target"
    assert fc == 999999
    assert use_oauth is False
    assert calls == ["fc:999999"]


def test_resolve_credentials_strips_caller_tokens_when_at_mentioning(monkeypatch, tmp_path):
    class _Ctx:
        def get_config(self):
            return {"admins_id": []}

    rt = PluginRuntime(_Ctx(), {}, tmp_path)

    async def _run():
        await rt.user_store.set_divingfish_token("aiocqhttp:u1", "caller_df_tok")
        await rt.user_store.set_lxns_token("aiocqhttp:u1", "caller_lxns_tok", "ref", expires_at=time.time() + 3600)

        import astrbot_plugin_hachikei_chunimai.core.context as ctx_mod
        monkeypatch.setattr(ctx_mod, "extract_at_qq", lambda _ev: 888888)
        creds = await rt.resolve_credentials(_FakeEvent("b50 @888888", uid="u1"))
        assert creds.qq == 888888
        assert creds.df_token == ""
        assert creds.lxns_token == ""

        monkeypatch.setattr(ctx_mod, "extract_at_qq", lambda _ev: None)
        own = await rt.resolve_credentials(_FakeEvent("b50", uid="u1"))
        assert own.df_token == "caller_df_tok"
        assert own.lxns_token == "caller_lxns_tok"
        await rt.close()

    asyncio.run(_run())


def test_music_list_by_title_does_not_rebuild_for_duplicate_titles():
    ml = MusicList([
        _sample_music("100", "同名曲", mtype="SD"),
        _sample_music("10100", "同名曲", mtype="DX"),
    ])
    rebuild_calls = 0
    orig_rebuild = ml._rebuild_index

    def _counting_rebuild():
        nonlocal rebuild_calls
        rebuild_calls += 1
        orig_rebuild()

    ml._rebuild_index = _counting_rebuild
    for _ in range(5):
        assert ml.by_title("同名曲") is not None
        assert ml.by_id("10100") is not None
    assert rebuild_calls == 0

    ml.append(_sample_music("200", "新曲"))
    assert ml.by_title("新曲") is not None
    assert rebuild_calls == 0


def test_cover_cache_deduplicates_concurrent_downloads_and_refreshes_expired_avatar(tmp_path):
    fetch_count = 0

    def _png_bytes(color: tuple[int, int, int]) -> bytes:
        buf = BytesIO()
        Image.new("RGB", (8, 8), color).save(buf, "PNG")
        return buf.getvalue()

    cache = CoverCache(tmp_path, concurrency=4, timeout=3)

    async def _fake_fetch(url, **kw):
        nonlocal fetch_count
        fetch_count += 1
        await asyncio.sleep(0.02)
        return _png_bytes((10, 200, 30) if fetch_count <= 2 else (200, 10, 30))

    cache._fetch = _fake_fetch

    async def _run():
        imgs = await asyncio.gather(*(cache.get(777) for _ in range(6)))
        assert len(imgs) == 6
        assert fetch_count == 1

        # 头像 TTL 过期刷新
        av1 = await cache.get_image_url("https://example.com/a.png", cache_key="user_a", ttl_seconds=60)
        assert av1 is not None and av1.getpixel((0, 0))[:3] == (10, 200, 30)
        assert fetch_count == 2

        av_path = tmp_path.parent / "avatars" / "user_a.png"
        # 未过期直接命中缓存
        av2 = await cache.get_image_url("https://example.com/a.png", cache_key="user_a", ttl_seconds=60)
        assert av2 is not None and av2.getpixel((0, 0))[:3] == (10, 200, 30)
        assert fetch_count == 2

        # 模拟文件过期
        old = time.time() - 120
        os.utime(av_path, (old, old))
        av3 = await cache.get_image_url("https://example.com/a.png", cache_key="user_a", ttl_seconds=60)
        assert av3 is not None and av3.getpixel((0, 0))[:3] == (200, 10, 30)
        assert fetch_count == 3

    asyncio.run(_run())


def test_level_progress_uses_full_records_when_token_present(tmp_path):
    called: list[str] = []
    mgr = MusicDataManager(api=None, data_dir=tmp_path)
    mgr.music_list.append(_sample_music("10123", "测试曲A", mtype="DX", level="13+"))

    class _FakeDF:
        async def query_player_records(self, *, import_token=None, oauth_token=None, plate=None, **kw):
            called.append(f"records:{import_token}")
            return [
                PlayInfoDev(
                    achievements=100.6,
                    ds=13.6,
                    dxScore=2500,
                    fc="ap",
                    fs="",
                    level="13+",
                    level_index=3,
                    level_label="MASTER",
                    ra=306,
                    rate="sssp",
                    song_id=10123,
                    title="测试曲A",
                    type="DX",
                )
            ]

        async def query_user_b50(self, **kw):
            called.append("b50")
            raise AssertionError("绑定 token 查自己等级进度时应优先调用全量 query_player_records")

    async def _collect():
        return [r.text async for r in mai_level_progress_handler(_FakeEvent("13+sss进度"), _FakeDF(), mgr, token="tok123")]

    out = asyncio.run(_collect())
    assert called == ["records:tok123"]
    assert out and "已达到 SSS: 1 首" in out[0]


def test_render_b30_respects_dag_boundary():
    tree = ast.parse((_ROOT / "render" / "b30.py").read_text(encoding="utf-8"))
    forbidden = ("chu_data", "mai_data", "clients", "commands")
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            for mod in forbidden:
                assert mod not in node.module, f"render/b30.py 违规导入 {node.module}"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                for mod in forbidden:
                    assert mod not in alias.name, f"render/b30.py 违规导入 {alias.name}"


def test_rating_boundaries_and_canvas():
    from PIL import ImageDraw
    from astrbot_plugin_hachikei_chunimai.data.unified import chu_rating
    from astrbot_plugin_hachikei_chunimai.render import b30, b50, badges, canvas
    from astrbot_plugin_hachikei_chunimai.render.font import get_font

    for base in (14000, 15000, 16000):
        for i in range(4):
            for value in (base + 250*i, base + 250*i + 249):
                assert badges._rating_stars(value) == i + 1
                assert badges.render_rating_plate(value).size == (216, 50)
    assert badges._rating_stars(13999) == 0
    assert badges._rating_stars(18000) == 4
    assert badges._RATING_TIERS[0][0] == 16000
    assert chu_rating(14.2, 1009000) == 16.35
    assert b30._select_table_ds_rows(99)[-1] == 15.4
    assert b50._select_table_ds_rows(999)[-1] == 15.0
    assert b50.render_b50("玩家", 0, [], {}).width == b30.render_b30("玩家", 0, [], {}).width
    transparent = Image.new("RGBA", (20, 20))
    assert canvas.round_clip(transparent, (20, 20), 4).getbbox() is None
    assert canvas.truncate_text(ImageDraw.Draw(transparent), "长标题", get_font(16), 1) == ""


def test_cancelled_cover_waiter_and_close(tmp_path):
    async def run():
        cache = CoverCache(tmp_path)
        started = asyncio.Event()

        async def download(mid):
            started.set()
            await asyncio.Event().wait()

        cache._download_once = download
        waiter = asyncio.create_task(cache.download(1))
        await started.wait()
        waiter.cancel()
        await asyncio.gather(waiter, return_exceptions=True)
        assert not cache._inflight[1].cancelled()
        await cache.close()
        assert not cache._inflight

    asyncio.run(run())


def test_validation_preserves_rebound_token_and_non_auth_errors(tmp_path):
    from astrbot_plugin_hachikei_chunimai.core.errors import ServerError, TokenError

    async def run():
        rt = PluginRuntime(None, {}, tmp_path)
        for key in ("old", "bad", "network"):
            await rt.user_store.set_lxns_token(key, key)

        async def validate(token, game):
            if token == "old":
                await rt.user_store.set_lxns_token("old", "new")
            if token == "network":
                raise ServerError("invalid response")
            raise TokenError()

        rt.lxns.oauth_get_player = validate
        assert await rt.validate_lxns_tokens() == {"bad"}
        assert rt.user_store.get_all_lxns_tokens() == {"old": "new", "network": "network"}
        await rt.close()

    asyncio.run(run())
