"""离线生成 扩展图表 示例，复用 B50 的模拟曲绘。"""

from dataclasses import asdict, replace
from tempfile import TemporaryDirectory
from preview_b50 import _mock_cover
from astrbot_plugin_hachikei_chunimai.render.completion import CompletionItem, render_completion_table
from astrbot_plugin_hachikei_chunimai.render.trend import TrendPoint, render_rating_trend


from astrbot_plugin_hachikei_chunimai.render.canvas import ASSETS_DIR
from astrbot_plugin_hachikei_chunimai.render.sprites import load_game_sprite
from astrbot_plugin_hachikei_chunimai.render.plate_preview import render_plate_card, render_plate_gallery


from astrbot_plugin_hachikei_chunimai.data.ds_history import DSHistoryManager
from astrbot_plugin_hachikei_chunimai.commands.prober_ext import history_card_data, rating_plan_card_data, rating_table_data
from astrbot_plugin_hachikei_chunimai.render.rating_table import render_rating_table_card
from astrbot_plugin_hachikei_chunimai.data.rating_planner import plan_mai_rating, plan_chu_rating
from astrbot_plugin_hachikei_chunimai.data.player_stats import compute_player_stats
from astrbot_plugin_hachikei_chunimai.render.profile_card import ProfileCardData, render_profile_card
from astrbot_plugin_hachikei_chunimai.render.rating_plan import render_rating_plan_card
from astrbot_plugin_hachikei_chunimai.render.ds_history import render_ds_history_card


from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore
from astrbot_plugin_hachikei_chunimai.render.dan import DanCourseCardData, DanTrackCard, render_dan_card
from astrbot_plugin_hachikei_chunimai.render.ginfo import GinfoCardData, render_ginfo_card
from astrbot_plugin_hachikei_chunimai.render.song_card import SongCardData, SongCardDifficulty, render_song_card


from astrbot_plugin_hachikei_chunimai.data.b50_analysis import analyze_best_pool
from astrbot_plugin_hachikei_chunimai.data.chu_op import analyze_chu_op
from astrbot_plugin_hachikei_chunimai.data.player_compare import compare_players
from astrbot_plugin_hachikei_chunimai.data.plate_roadmap import plan_plate_roadmap
from astrbot_plugin_hachikei_chunimai.render.b50_analysis_card import BestAnalysisCardData, render_best_analysis_card
from astrbot_plugin_hachikei_chunimai.render.chu_op_card import ChuOPCardData, render_chu_op_card
from astrbot_plugin_hachikei_chunimai.render.compare_card import CompareCardData, render_compare_card
from astrbot_plugin_hachikei_chunimai.render.plate_roadmap_card import PlateRoadmapCardData, render_plate_roadmap_card
from astrbot_plugin_hachikei_chunimai.render.scoreline_card import ScorelineCardData, ScorelineItem, render_scoreline_card


def preview_analysis(game, tag, scores, covers):
    chu = game == "chunithm"
    if chu:
        report = analyze_chu_op(scores, scores)
        render_chu_op_card(ChuOPCardData(player_name="Hachikei", **asdict(report)), covers).save(
            "/tmp/chu_op_card_preview.png")
    other = [replace(s, achievements=99.82, score=1006200) for s in scores]
    duel = compare_players(scores, other, game=game, left_name="Hachikei", right_name="Orbit",
                           left_rating=15.65 if chu else 14820, right_rating=15.49 if chu else 14750)
    render_compare_card(CompareCardData(**asdict(duel))).save(f"/tmp/compare_card_{tag}_preview.png")
    route = plan_plate_roadmap(scores, scores, game=game, plate_name="MASTER", goal="sss")
    render_plate_roadmap_card(PlateRoadmapCardData(player_name="Hachikei", **asdict(route)),
                              covers=covers).save(f"/tmp/plate_roadmap_card_{tag}_preview.png")
    pools = {"O30": scores} if chu else {"B35": scores[:35], "B15": scores[35:]}
    report = analyze_best_pool(pools, game=game, mode="o30" if chu else "b50", player_name="Hachikei")
    render_best_analysis_card(BestAnalysisCardData(**asdict(report))).save(
        f"/tmp/b50_analysis_card_{tag}_preview.png")
    rows = (("JUSTICE", 250, "10.0"), ("ATTACK", 4, "510.0"), ("MISS", 2, "1010.0")) if chu else (
        ("TAP GREAT", 25, "0.0200%"), ("TAP GOOD", 10, "0.0500%"), ("TAP MISS", 5, "0.1000%"))
    line = ScorelineCardData(
        game=game, music_id=834, title="Prism Orbit", level_label="14+", ds=14.8,
        chart_type="" if chu else "DX", target_label="1,007,500" if chu else "100.5000%",
        budget_label="2,500 分" if chu else "0.5000%",
        note_stats=(("TOTAL", 1000), ("TAP", 800), ("HOLD", 200)) if chu else
                   (("TOTAL", 820), ("TAP", 700), ("HOLD", 100), ("BREAK", 20)),
        rows=tuple(ScorelineItem(name, f"≤ {count}", "-" + loss, color)
                   for (name, count, loss), color in zip(rows, ("great", "good", "miss"))),
        tips=("每行独立计算，混合判定共用容错空间。",),
    )
    render_scoreline_card(line, covers[1]).save(f"/tmp/scoreline_card_{tag}_preview.png")


def main():
    for game, tag, bounds, floors in (
        ("maimai", "mai", (135, 149), {"b35": 309, "b15": 296}),
        ("chunithm", "chu", (135, 150), {"o30": 16.20}),
    ):
        matrix = rating_table_data(game, bounds, floors)
        render_rating_table_card(matrix).save(f"/tmp/rating_table_{tag}_preview.png")

    # 离线曲库元数据仅用于预览。定数由随包历史快照展开。
    samples = [
        ("maimai", "8", "mai", "Kai/クラシック「G線上のアリア」", "maimai", "150"),
        ("chunithm", "2184", "chu", "fallen shepherd ft. RabbiTon Strings", "VARIETY", "440"),
    ]
    with TemporaryDirectory() as root:
        history = DSHistoryManager(root)
        for game, sid, tag, artist, category, bpm in samples:
            card = history_card_data(history.get_history(game, sid))
            card = replace(card, artist=artist, category=category, bpm=bpm)
            jacket = _mock_cover((241, 113, 159) if tag == "mai" else (92, 56, 231), (22, 119, 193))
            chu = tag == "chu"
            song = SongCardData(game, sid, card.title, artist, category, bpm,
                                "X-VERSE-X" if chu else "CiRCLE", "" if chu else "DX",
                                ["Prism Orbit", "星轨"])
            for i, ds in enumerate([4.0, 8.5, 12.8, 13.9, 14.7]):
                notes = dict(tap=550, hold=150, slide=190, total=1000)
                notes.update(dict(air=80, flick=30) if chu else {"touch": 80, "break": 30})
                score = UnifiedScore(int(sid), card.title, i, score=1009200, rating=ds+2.0 if chu else 310,
                                     full_combo="alljustice", full_chain="fullchain", clear="clear",
                                     achievements=100.5234, rate="sssp", fc="app", fs="fsdp",
                                     dx_score=2925, max_dx_score=3000)
                song.difficulties.append(SongCardDifficulty(
                    i, str(int(ds)) + ("+" if ds % 1 >= .6 else ""), ds, None if chu else ds+.12,
                    ds+.2 if i == 3 else ds, "星野 / Hachikei", notes, score if i in (2, 3) else None))
            render_song_card(song, jacket).save(f"/tmp/song_card_{tag}_preview.png")
            render_ds_history_card(card, jacket).save(f"/tmp/ds_history_{tag}_preview.png")

    groups = []
    covers = {}
    for j in range(5):
        items = []
        for k in range(12 - j):
            i = j * 12 + k
            covers[i] = _mock_cover((60 + i * 19 % 170, 70 + i * 37 % 160, 190), (15, 35 + i * 17 % 160, 110))
            items.append(
                CompletionItem(
                    i,
                    "Prism Orbit",
                    2 + i % 3,
                    14.9 - j / 10,
                    "dx" if i % 2 else "sd",
                    i % 5 < 3,
                    i % 5 != 4,
                    ["sssp", "sss", "sss", "ssp", ""][i % 5],
                    ["app", "fc", "ap", "", ""][i % 5],
                )
            )
        groups.append((f"{14.9 - j / 10:.1f}", items))
    for name, title, mode in [
        ("completion", "晓将完成表", "completion"),
        ("dstable", "14+ 定数表", "ds_table"),
    ]:
        visible = groups if mode == "completion" else groups[:4]
        rows = [item for _, group in visible for item in group]
        pills = [
            ("SSS+", sum(t.rate == "sssp" for t in rows)),
            ("SSS", sum(t.rate in ("sss", "sssp") for t in rows)),
            ("FC", sum(bool(t.fc) for t in rows)),
            ("AP", sum(t.fc.startswith("ap") for t in rows)),
        ]
        render_completion_table(
            title,
            "Hachikei  ·  maimai DX 2027  /  CiRCLE",
            visible,
            covers,
            mode=mode,
            total_count=len(rows),
            completed_count=sum(t.completed for t in rows),
            extra_pills=pills if mode == "completion" else [("谱面", len(rows))],
        ).save(f"/tmp/{name}_preview.png")
    plate = load_game_sprite(ASSETS_DIR, "mai/plate_default.png")
    desc = "ORANGE PLUS 全曲达成 SSS"
    render_plate_card("晓将", 6117, plate, desc, "実績").save("/tmp/plate_card_preview.png")
    entries = [(6116+i, "晓"+goal, f"ORANGE PLUS 全曲达成 {rank}", plate)
               for i, (goal, rank) in enumerate(zip(("极", "将", "神", "舞舞"), ("FC", "SSS", "AP", "FDX")))]
    render_plate_gallery("舞萌牌子列表   1/1", entries).save("/tmp/plate_gallery_preview.png")
    for chu in (False, True):
        tag, game = ("chu", "chunithm") if chu else ("mai", "maimai")
        scores = [
            UnifiedScore(
                i, ("Prism Orbit", "星轨", "Blue Horizon", "花吹雪")[i % 4] + f" #{i}", 3,
                ds=13 + i % 21 / 10, genre=("VARIETY", "原创", "POPS")[i % 3],
                rating=15 + i % 10 / 10 if chu else 290 + i % 12,
                score=1002500 + i % 8 * 900, full_combo=("AJ", "FC", "")[i % 3],
                achievements=99 + i % 6 * .31, fc=("AP", "FC", "")[i % 3], fs="FS",
                dx_score=2800 + i % 10 * 20, max_dx_score=3000, type="DX", is_new=i >= 35,
            ) for i in covers
        ]
        preview_analysis(game, tag, scores, covers)
        plan = (plan_chu_rating(scores, 16.0) if chu else
                plan_mai_rating(scores[:35], scores[35:], 14900))
        render_rating_plan_card(rating_plan_card_data(plan, "Hachikei"), covers).save(
            f"/tmp/rating_plan_{tag}_preview.png")
        summary = compute_player_stats(scores, game=game, player_name="Hachikei", rating=plan.current_rating)
        render_profile_card(ProfileCardData(**asdict(summary))).save(f"/tmp/profile_card_{tag}_preview.png")
        sample = [(ds, [replace(t, fc="alljustice" if t.completed else "") for t in row])
                  for ds, row in groups] if chu else groups
        rows = [t for _, row in sample for t in row]
        render_completion_table(
            "VERSE全SSS进度表" if chu else "晓将完成表", "Hachikei", sample, covers,
            game="chunithm" if chu else "maimai", total_count=len(rows),
            completed_count=sum(t.completed for t in rows),
            plate_image=None if chu else plate,
            trophy_banner=("[VERSE] ALL SSS 进度", "gold") if chu else None,
            extra_pills=[("SSS", sum(t.completed for t in rows))],
        ).save("/tmp/chu_completion_preview.png" if chu else "/tmp/completion_plate_preview.png")
    points = [
        TrendPoint(f"06/{i + 1:02}", 15000 + v)
        for i, v in enumerate([0, 7, 7, 30, 44, 38, 49, 64, 62, 85, 100, 110, 119, 132, 147, 141, 140, 142])
    ]
    render_rating_trend("Hachikei", "maimai", points, subtitle="底分趋势  ·  06/01 — 06/18").save(
        "/tmp/trend_preview.png"
    )
    render_ginfo_card(
        GinfoCardData(
            song_id="834", title="PANDORA PARADOXXX", artist="削除", chart_type="SD",
            diff_index=3, level_label="14+", ds=14.9, fit_diff=14.96, jp_ds=15.0,
            charter="譜面-100号", play_count=48219, avg_ach=98.45, avg_dx=2610.5, std_dev=2.14,
            rank_dist=[("SSS+", 14.2), ("SSS", 21.5), ("SS+", 18.8), ("SS", 15.3), ("S+", 11.4), ("S", 8.2), ("AAA", 5.1), ("AA", 2.9), ("A", 1.5), ("≤BBB", 1.1)],
            fc_dist=[("FC", 11.8), ("FC+", 6.4), ("AP", 3.2), ("AP+", 1.1)],
        ),
        _mock_cover((145, 76, 224), (24, 58, 128)),
    ).save("/tmp/ginfo_preview.png")
    render_dan_card(
        DanCourseCardData(
            course_name="里皆传", hp=10, great=-1, good=-3, miss=-10, heal=0, ds_range="14.6 ~ 15.0",
            player_name="Hachikei", estimate="有望完走",
            tracks=[
                DanTrackCard(1, 834, "PANDORA PARADOXXX", "SD", 4, "15", 15.0, 100.5123, "sssp", "ap"),
                DanTrackCard(2, 11553, "Latent Kingdom", "DX", 3, "14+", 14.7, 100.6234, "sssp", "fc"),
                DanTrackCard(3, 11619, "raputa", "DX", 3, "14+", 14.8, 100.4123, "sss", ""),
                DanTrackCard(4, 11663, "系ぎて", "DX", 4, "15", 15.0, None, "", ""),
            ],
        ),
        {mid: _mock_cover((88 + i * 35, 64, 210), (24, 120, 190)) for i, mid in enumerate((834, 11553, 11619, 11663))},
    ).save("/tmp/dan_preview.png")


if __name__ == "__main__":
    main()
