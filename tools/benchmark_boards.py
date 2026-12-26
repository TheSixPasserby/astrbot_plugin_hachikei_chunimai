"""离线分表基准，复用预览数据。python tools/benchmark_boards.py --runs 7"""

import argparse
from statistics import median
from time import perf_counter

import preview_b30
import preview_b50
from astrbot_plugin_hachikei_chunimai.render.image_utils import card_to_base64


def measure(label, render, rating, sections, covers, meta, runs):
    timings = []
    for _ in range(runs + 1):
        start = perf_counter()
        with render("HachiKei 示例", rating, sections, covers, meta=meta) as image:
            drawn = perf_counter()
            payload = card_to_base64(image)
            done = perf_counter()
        timings.append(((drawn-start)*1000, (done-drawn)*1000, (done-start)*1000))
    draw, encode, total = map(median, zip(*timings[1:]))
    print(f"{label:4} 首次绘制 {timings[0][0]:6.1f} ms | 重复绘制 {draw:6.1f} ms | "
          f"编码 + Base64 {encode:6.1f} ms | 总计 {total:6.1f} ms | Base64 {len(payload)/1048576:.2f} MiB")


def main():
    parser = argparse.ArgumentParser(description="分别统计首次绘制和多轮重复请求的中位数，不含网络与下载。")
    parser.add_argument("--runs", type=int, default=7)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs 必须为正整数")
    measure("B50", preview_b50.render_b50, *preview_b50.sample_data(), args.runs)
    sections, covers, meta = preview_b30.sample_data()
    measure("B30", preview_b30.render_b30, 17.05, sections, covers, meta, args.runs)
    overall, rating = preview_b30.rank_chu_o30(sections[0][1] + sections[1][1], {})
    measure("O30", preview_b30.render_b30, rating, [("O30 · 全曲 Best 30", overall)], covers, meta, args.runs)


if __name__ == "__main__":
    main()
