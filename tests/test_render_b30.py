"""render.b30 图片渲染与 CHUNITHM 徽章绘制测试。"""

from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore
from astrbot_plugin_hachikei_chunimai.render.b30 import B30PlayerMeta, render_b30
from astrbot_plugin_hachikei_chunimai.render.badges import (
    render_chu_chain_badge,
    render_chu_class_badge,
    render_chu_clear_badge,
    render_chu_default_avatar,
    render_chu_diff_pill,
    render_chu_fc_badge,
    render_chu_rating_plate,
)


def _make(
    mid: int,
    title: str,
    rating: float,
    *,
    lv: int = 3,
    score: int = 1009000,
    clear: str = "absolute",
    fc: str = "fullcombo",
    chain: str = "fullchain",
) -> UnifiedScore:
    return UnifiedScore(
        music_id=mid,
        title=title,
        level_index=lv,
        level_label="MASTER",
        ds=14.2,
        rating=rating,
        score=score,
        clear=clear,
        full_combo=fc,
        full_chain=chain,
    )


def test_render_b30_returns_image():
    bests = [_make(800 + i, f"曲{i}", 13.0 + i * 0.1) for i in range(3)]
    img = render_b30("玩家", 15.0, [("Best 30", bests)], {})
    assert img.width == 1800
    assert img.height > 400


def test_render_b30_height_grows():
    few = [_make(800 + i, f"曲{i}", 13.0) for i in range(2)]
    many = [_make(800 + i, f"曲{i}", 13.0) for i in range(10)]
    img_few = render_b30("玩家", 15.0, [("Best 30", few)], {})
    img_many = render_b30("玩家", 15.0, [("Best 30", many)], {})
    assert img_many.height > img_few.height


def test_render_b30_full_50_cards_and_fallback_without_assets(monkeypatch):
    bests = [
        _make(
            800 + i,
            f"超长中二曲名测试_{i}_ABCDEFGHIJKLMNOPQRSTUVWXYZ",
            16.50 + (i % 10) * 0.05,
            lv=i % 6,
            score=(1010000, 1009450, 1008000, 1006000, 1001000, 992000)[i % 6],
            clear=("catastrophy", "absolute", "brave", "hard", "clear", "failed")[i % 6],
            fc=("alljusticecritical", "alljustice", "fullcombo", "")[i % 4],
            chain=("fullchain", "fullchain2", "")[i % 3],
        )
        for i in range(30)
    ]
    new_bests = [_make(1200 + i, f"新版本曲目_{i}", 16.40, lv=i % 6) for i in range(20)]
    meta = B30PlayerMeta(
        prober="lxns",
        over_power=84512.30,
        over_power_progress=92.45,
        trophy_text="Over the Rainbow",
        trophy_color="rainbow",
        class_emblem_base=6,
        class_emblem_medal=4,
    )

    img = render_b30(
        "测试玩家🌟",
        17.05,
        [("Best 30", bests), ("New Best 20", new_bests)],
        {},
        meta=meta,
    )
    assert img.width == 1800
    assert img.height > 1800

    # 验证缺失背景素材文件时仍能无缝极光渐变降级
    import astrbot_plugin_hachikei_chunimai.render.b30 as b30_mod
    b30_mod._load_asset_image.cache_clear()
    monkeypatch.setattr(b30_mod, "_ASSETS_DIR", b30_mod._ASSETS_DIR / "_nonexistent")
    fallback_img = render_b30("降级玩家", 15.80, [("Best 30", bests[:5])], {})
    assert fallback_img.width == 1800
    b30_mod._load_asset_image.cache_clear()


def test_chu_rating_plate_and_badges():
    for r in (0.0, 2.5, 5.0, 8.5, 11.0, 12.5, 13.8, 14.9, 15.6, 16.0, 16.3, 16.6, 16.8, 17.15):
        assert render_chu_rating_plate(r).size == (240, 52)
    assert render_chu_class_badge(0) is None
    for base in (1, 2, 3, 4, 5, 6):
        badge = render_chu_class_badge(base, class_medal=min(5, base))
        assert badge is not None and badge.height == 38
    for lv in range(6):
        assert render_chu_diff_pill(lv).size == (44, 18)
    for fc in ("alljusticecritical", "alljustice", "fullcombo", ""):
        assert render_chu_fc_badge(fc).size == (50, 24)
    for clear in ("catastrophy", "absolute", "brave", "hard", "clear", "failed", ""):
        assert render_chu_clear_badge(clear).size == (52, 20)
    for chain in ("fullchain", "fullchain2", ""):
        assert render_chu_chain_badge(chain).size == (54, 24)
    assert render_chu_default_avatar(128).size == (128, 128)
