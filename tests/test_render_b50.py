"""render.b50 图片渲染与徽章绘制测试。"""

from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore, compute_dx_stars
from astrbot_plugin_hachikei_chunimai.render.b50 import B50PlayerMeta, render_b50
from astrbot_plugin_hachikei_chunimai.render.badges import (
    render_chart_type_pill,
    render_course_badge,
    render_default_avatar,
    render_dx_stars,
    render_fc_badge,
    render_fs_badge,
    render_rank_badge,
    render_rating_plate,
)


def _make_score(
    mid: int,
    title: str,
    rating: float,
    *,
    lv: int = 3,
    rate: str = "ssp",
    fc: str = "fc",
    fs: str = "",
    dx_score: int = 0,
    max_dx_score: int = 0,
) -> UnifiedScore:
    return UnifiedScore(
        music_id=mid,
        title=title,
        level_index=lv,
        level_label="MASTER",
        ds=13.8,
        rating=rating,
        type="dx",
        achievements=100.5123,
        dx_score=dx_score,
        max_dx_score=max_dx_score,
        rate=rate,
        fc=fc,
        fs=fs,
    )


def test_render_b50_returns_image():
    sd = [_make_score(10000 + i, f"曲{i}", 290 + i) for i in range(3)]
    dx = [_make_score(11000 + i, f"DX曲{i}", 310) for i in range(2)]
    img = render_b50("玩家", 15000, [("SD", sd), ("DX", dx)], {})
    assert img.width == 1800
    assert img.height > 400


def test_render_b50_height_grows_with_scores():
    few = [_make_score(10000 + i, f"曲{i}", 290) for i in range(2)]
    many = [_make_score(10000 + i, f"曲{i}", 290) for i in range(10)]
    img_few = render_b50("玩家", 100, [("SD", few)], {})
    img_many = render_b50("玩家", 100, [("SD", many)], {})
    assert img_many.height > img_few.height


def test_render_b50_full_50_cards_and_fallback_without_assets(monkeypatch):
    sd = [
        _make_score(
            10000 + i,
            f"超长歌名测试曲目_{i}_ABCDEFGHIJKLMNOPQRSTUVWXYZ",
            310 + (i % 10),
            lv=i % 5,
            rate=("sssp", "sss", "ssp", "sp", "aaa")[i % 5],
            fc=("app", "ap", "fcp", "fc", "")[i % 5],
            fs=("fsdp", "fsd", "fsp", "fs", "sync", "")[i % 6],
            dx_score=2920,
            max_dx_score=3000,
        )
        for i in range(35)
    ]
    dx = [_make_score(11000 + i, f"新版本_{i}", 315, lv=i % 5) for i in range(15)]
    meta = B50PlayerMeta(prober="lxns", course_rank=21, trophy_text="真皆传")

    img = render_b50("测试玩家🌟", 15680, [("旧版本 Best 35", sd), ("当前版本 Best 15", dx)], {}, meta=meta)
    assert img.size[0] == 1800
    assert img.size[1] > 1800

    # 验证缺失背景素材文件时仍能无缝渐变降级
    import astrbot_plugin_hachikei_chunimai.render.b50 as b50_mod
    b50_mod._load_asset_image.cache_clear()
    monkeypatch.setattr(b50_mod, "_ASSETS_DIR", b50_mod._ASSETS_DIR / "_nonexistent")
    fallback_img = render_b50("降级玩家", 14200, [("SD", sd[:5])], {})
    assert fallback_img.width == 1800
    b50_mod._load_asset_image.cache_clear()


def test_compute_dx_stars_and_badges():
    assert compute_dx_stars(None, 3000) == 0
    assert compute_dx_stars(2910, 3000) == 5
    assert compute_dx_stars(2850, 3000) == 4
    assert compute_dx_stars(2790, 3000) == 3
    assert compute_dx_stars(2700, 3000) == 2
    assert compute_dx_stars(2550, 3000) == 1
    assert compute_dx_stars(2000, 3000) == 0

    for r in (0, 1000, 2000, 4000, 7000, 10000, 12000, 13000, 14000, 14500, 15500):
        assert render_rating_plate(r).size == (216, 50)
    for rank in (1, 10, 12, 21, 22):
        assert render_course_badge(rank) is not None
    assert render_course_badge(0) is None
    assert render_chart_type_pill("dx").width > 0
    assert render_chart_type_pill("sd").width > 0
    for rate in ("sssp", "sss", "ssp", "ss", "sp", "s", "aaa", "d"):
        assert render_rank_badge(rate).size == (64, 24)
    for fc in ("", "fc", "fcp", "ap", "app"):
        assert render_fc_badge(fc).size == (44, 24)
    for fs in ("", "sync", "fs", "fsp", "fsd", "fsdp"):
        assert render_fs_badge(fs).size == (46, 24)
    for stars in range(6):
        assert render_dx_stars(stars).height == 16
    assert render_default_avatar(104).size == (104, 104)
