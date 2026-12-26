"""本地预览 B50 图片渲染（全 50 首仿真数据 + 多难度/星数/徽章覆盖），无需启动 AstrBot。

用法：
    python tools/preview_b50.py [输出路径] [prism|circle|magical]

默认输出到 /tmp/b50_preview.png。
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_ROOT.parent))
if "astrbot_plugin_hachikei_chunimai" not in sys.modules:
    spec = importlib.util.spec_from_file_location(
        "astrbot_plugin_hachikei_chunimai",
        _ROOT / "__init__.py",
        submodule_search_locations=[str(_ROOT)],
    )
    if spec and spec.loader:
        mod = importlib.util.module_from_spec(spec)
        sys.modules["astrbot_plugin_hachikei_chunimai"] = mod
        spec.loader.exec_module(mod)

from PIL import Image, ImageDraw  # noqa: E402

from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore  # noqa: E402
from astrbot_plugin_hachikei_chunimai.render.b50 import B50PlayerMeta, render_b50  # noqa: E402


def _mock_cover(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
    im = Image.new("RGB", (180, 180), c1)
    d = ImageDraw.Draw(im)
    d.polygon([(0, 180), (180, 40), (180, 180)], fill=c2)
    d.ellipse([36, 36, 144, 144], outline=(255, 255, 255), width=6)
    return im


def sample_data(theme="circle"):

    sample_titles = [
        "系ぎて", "SUPER AMBULANCE", "マツヨイナイトバグ", "Love's Theme of BADASS ～バッド・アス 愛のテーマ～",
        "Don't Fight The Music", "ULTRA SYNERGY MATRIX", "Luminaria", "一か罰",
        "INFINITE ENERZY -Overdoze-", "NightTheater", "病み垢ステロイド", "熱異常",
        "#狂った民族２ PRAVARGYAZOOQA", "頓珍漢の宴", "Lunatic Vibes", "Last Kingdom",
        "Doll Judgment", "Rainbow Rush Story", "エゴロック", "OMAKENO Stroke",
        "ピポピポ -PeoplePeople-", "Rush-Hour", "あつすぎのうた", "Hello, Hologram",
        "星界ちゃんと可不ちゃんのおつかい合騒曲", "Estahv", "偉大なる悪魔は実は大天使",
        "How To Make 音ゲー～曲！", "Knight Rider", "ここからはじまるプロローグ。",
        "ずんだパーリナイ", "enchanted wanderer", "チェルカ／エソテリカ", "QZKago Requiem", "PANDORA PARADOXXX",
    ]
    new_titles = [
        "Synthesis.", "Ref:rain (for 7th Heaven)", "DATAERROR", "Supersonic Generation",
        "超最終鬼畜妹フランドール・S", "きゅびびびびずむ", "ありきたりな恋の歌", "Luminescence",
        "ウタヒメナイトストーム", "メズマライザー", "Leave All Behind", "Feel The Luv",
        "モエチャッカファイア", "Unfinished Epic", "Zitronectar",
    ]

    rates = ["sssp", "sssp", "sss", "ssp", "ss", "sp", "s"]
    fcs = ["app", "ap", "fcp", "fc", ""]
    fss = ["fsdp", "fsd", "fsp", "fs", "sync", ""]
    diffs = [(4, "RE:MASTER"), (3, "MASTER"), (3, "MASTER"), (2, "EXPERT"), (1, "ADVANCED"), (0, "BASIC")]

    sd: list[UnifiedScore] = []
    for i, t in enumerate(sample_titles):
        lv_idx, lv_lbl = diffs[i % len(diffs)]
        ra = 332 - i // 2
        ds = round(14.6 - (i % 7) * 0.1, 1)
        ach = 100.8421 - (i % 6) * 0.3125
        sd.append(UnifiedScore(
            music_id=10000 + i,
            title=t,
            level_index=lv_idx,
            level_label=lv_lbl,
            ds=ds,
            rating=ra,
            type="dx" if i % 3 else "std",
            achievements=ach,
            dx_score=2920 if i % 4 == 0 else (2850 if i % 4 == 1 else (2760 if i % 4 == 2 else 2500)),
            max_dx_score=3000,
            rate=rates[i % len(rates)],
            fc=fcs[i % len(fcs)],
            fs=fss[i % len(fss)],
        ))

    dx: list[UnifiedScore] = []
    for i, t in enumerate(new_titles):
        lv_idx, lv_lbl = diffs[i % len(diffs)]
        dx.append(UnifiedScore(
            music_id=11000 + i,
            title=t,
            level_index=lv_idx,
            level_label=lv_lbl,
            ds=round(14.3 - (i % 5) * 0.1, 1),
            rating=320 - i,
            type="dx",
            achievements=100.7123 - i * 0.08,
            dx_score=2930 if i % 3 == 0 else 2840,
            max_dx_score=3000,
            rate=rates[i % len(rates)],
            fc=fcs[(i + 1) % len(fcs)],
            fs=fss[(i + 2) % len(fss)],
        ))

    palettes = [
        ((56, 189, 248), (129, 140, 248)),
        ((244, 114, 182), (251, 191, 36)),
        ((16, 185, 129), (59, 130, 246)),
        ((168, 85, 247), (236, 72, 153)),
        ((249, 115, 22), (239, 68, 68)),
    ]
    covers = {
        s.music_id: _mock_cover(*palettes[i % len(palettes)])
        for i, s in enumerate(sd + dx)
    }

    total_rating = int(sum(s.rating for s in sd) + sum(s.rating for s in dx))
    meta = B50PlayerMeta(
        prober="lxns",
        theme=theme,
        course_rank=13 if theme == "magical" else 22,
        class_rank=17,
        trophy_text="CiRCLE PLUS 玩家",
    )
    return total_rating, [("旧版本 BEST 35", sd), ("当前版本 BEST 15", dx)], covers, meta


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/b50_preview.png")
    rating, sections, covers, meta = sample_data(sys.argv[2] if len(sys.argv) > 2 else "circle")
    img = render_b50("HachiKei 示例", rating, sections, covers, meta=meta)
    img.convert("RGB").save(out, quality=92)
    print(f"B50 图已生成：{out} ({img.width}x{img.height})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
