"""本地预览 CHUNITHM B30 图片渲染（全 50 首仿真数据 + 多难度/Clear/FC/Chain 覆盖），无需启动 AstrBot。

用法：
    python tools/preview_b30.py [输出路径]

默认输出到 /tmp/b30_preview.png，同时生成 /tmp/o30_preview.png。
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

from astrbot_plugin_hachikei_chunimai.commands.chu_score import rank_chu_o30  # noqa: E402
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore, chu_rating  # noqa: E402
from astrbot_plugin_hachikei_chunimai.render.b30 import B30PlayerMeta, render_b30  # noqa: E402


def _mock_cover(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
    im = Image.new("RGB", (180, 180), c1)
    d = ImageDraw.Draw(im)
    d.polygon([(0, 180), (180, 32), (180, 180)], fill=c2)
    d.ellipse([36, 36, 144, 144], outline=(255, 255, 255), width=6)
    return im


def sample_data():

    b30_titles = [
        "Grievous Lady", "TiamaT:F minor", "To:Be Continued", "Climax", "Viyella's Tears",
        "Trrricksters!!", "Elemental Creation", "ENDYMION", "Aether Crest: Celestial", "Titania",
        "祈 -我ら神祖と共に歩む者なり-", "Xevel", "Caliburne ~Story of the Legendary sword~",
        "World Vanquisher", "Schadenfreude", "Contrapasso -paradiso-", "Valkyrie", "Aleph-0",
        "Dreadnought", "BlythE", "Stargazer", "Oshama Scramble!", "Nhelv", "Xaleid◆scopiX",
        "Astral Quantization", "Fracture Ray", "Tempestissimo", "Calamity Fortune", "Re:End of a Dream",
        "Luminous Sky",
    ]
    n20_titles = [
        "Aurora Resonance", "Starlight Odyssey", "Hypernova Eclipse", "Prism Sanctuary", "Valkyrie Dawn",
        "Solar Flare Symphony", "Midnight Horizon", "Celestial Drift", "Chronos Requiem", "Ether Wing",
        "Nebula Pulse", "Twilight Mirage", "Cybernetic Pulse", "Polaris Oath", "Echoes of Astral",
        "Quantum Bloom", "Sapphire Mirage", "Horizon Diver", "Golden Ember", "Infinite Resonance",
    ]

    clears = ["catastrophy", "absolute", "brave", "hard", "clear", "failed"]
    fcs = ["alljusticecritical", "alljustice", "fullcombo", ""]
    chains = ["fullchain", "fullchain2", ""]
    diffs = [(4, "ULTIMA"), (3, "MASTER"), (3, "MASTER"), (2, "EXPERT"), (5, "WORLD'S END"), (1, "ADVANCED"), (0, "BASIC")]
    scores_pool = [1010000, 1009450, 1009000, 1008650, 1007820, 1006400, 1005120, 1003800, 1001250, 992400]

    bests: list[UnifiedScore] = []
    for i, title in enumerate(b30_titles):
        lv_idx, lv_lbl = diffs[i % len(diffs)]
        ds = round(15.2 - (i % 10) * 0.1, 1)
        sc = scores_pool[i % len(scores_pool)]
        ra = chu_rating(ds, sc)
        bests.append(
            UnifiedScore(
                music_id=800 + i,
                title=title,
                level_index=lv_idx,
                level_label=lv_lbl,
                ds=ds,
                rating=ra,
                score=sc,
                clear=clears[i % len(clears)],
                full_combo=fcs[i % len(fcs)],
                full_chain=chains[i % len(chains)],
            )
        )
    bests.sort(key=lambda s: -s.rating)

    new_bests: list[UnifiedScore] = []
    for i, title in enumerate(n20_titles):
        lv_idx, lv_lbl = diffs[(i + 1) % len(diffs)]
        ds = round(14.9 - (i % 8) * 0.1, 1)
        sc = scores_pool[(i + 1) % len(scores_pool)]
        ra = chu_rating(ds, sc)
        new_bests.append(
            UnifiedScore(
                music_id=1200 + i,
                title=title,
                level_index=lv_idx,
                level_label=lv_lbl,
                ds=ds,
                rating=ra,
                score=sc,
                clear=clears[(i + 1) % len(clears)],
                full_combo=fcs[(i + 1) % len(fcs)],
                full_chain=chains[(i + 2) % len(chains)],
            )
        )
    new_bests.sort(key=lambda s: -s.rating)

    palettes = [
        ((6, 182, 212), (99, 102, 241)),
        ((244, 63, 94), (251, 191, 36)),
        ((168, 85, 247), (56, 189, 248)),
        ((16, 185, 129), (245, 158, 11)),
        ((249, 115, 22), (236, 72, 153)),
    ]
    covers = {
        s.music_id: _mock_cover(*palettes[i % len(palettes)])
        for i, s in enumerate(bests + new_bests)
    }

    meta = B30PlayerMeta(
        prober="lxns",
        over_power=84512.30,
        over_power_progress=92.45,
        trophy_text="Over the Rainbow",
        trophy_color="rainbow",
        class_emblem_base=6,
        class_emblem_medal=4,
    )
    return [("Best 30", bests), ("New Best 20", new_bests)], covers, meta


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/b30_preview.png")
    sections, covers, meta = sample_data()
    img = render_b30("HachiKei 示例", 17.05, sections, covers, meta=meta)
    overall, rating = rank_chu_o30(sections[0][1] + sections[1][1], {})
    render_b30("HachiKei 示例", rating, [("O30 · 全曲 Best 30", overall)], covers,
               meta=meta).save("/tmp/o30_preview.png")
    img.convert("RGB").save(out, quality=92)
    print(f"B30 图已生成：{out} ({img.width}x{img.height})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
