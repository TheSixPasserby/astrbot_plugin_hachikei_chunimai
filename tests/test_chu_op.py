"""CHUNITHM OP anchors, song/chart denominators, and recommendation scope."""

from dataclasses import replace

import pytest

from astrbot_plugin_hachikei_chunimai.data.chu_op import (
    analyze_chu_op, compute_chu_max_op, compute_chu_op, format_chu_op_summary,
)
from astrbot_plugin_hachikei_chunimai.data.unified import UnifiedScore, from_chunithm


def chart(music_id=1, level=3, ds=13.2, score=None, **kw):
    return UnifiedScore(music_id, f"歌曲{music_id}", level, ds=ds, score=score, **kw)


@pytest.mark.parametrize(("score", "expected"), [
    (500_000, 0), (975_000, 66), (990_000, 69), (1_000_000, 71),
    (1_005_000, 73.5), (1_007_499, 75.95), (1_007_500, 76),
    (1_007_501, 76.0015), (1_009_000, 78.25), (1_009_999, 79.7485),
    (1_010_000, 81),
])
def test_score_anchors(score, expected):
    assert compute_chu_op(13.2, score) == expected


@pytest.mark.parametrize(("fc", "clear", "bonus"), [
    ("", "absolute", 0), ("fullchain", "clear", 0),
    ("fc", "", .5), ("FULL_COMBO", "hard", .5), ("", "fullcombo", .5),
    ("alljustice", "", 1), (" AJ ", "FC", 1),
    ("fc", "all justice critical", 1.25), ("AjC", "AJ", 1.25),
])
def test_combo_awards_only_highest_tier(fc, clear, bonus):
    assert compute_chu_op(13.2, 1_007_500, fc, clear) == 76 + bonus


@pytest.mark.parametrize("ds", [1, 7.3, 12.4, 14.9, 15.6])
def test_ajc_identity(ds):
    assert compute_chu_op(ds, 1_010_000) == compute_chu_max_op(ds) == round((ds + 3) * 5, 4)
    assert compute_chu_op(ds, 1_009_999, "ajc") < compute_chu_max_op(ds)


@pytest.mark.parametrize("ds", [None, 0, -1, float("nan"), float("inf"), "?", False])
def test_invalid_chart_constant(ds):
    assert compute_chu_op(ds, 1_010_000) == compute_chu_max_op(ds) == 0


@pytest.mark.parametrize("score", [None, -1, 1_010_001, float("nan"), "1000000"])
def test_invalid_score_does_not_earn_combo_bonus(score):
    assert compute_chu_op(13.2, score, "ajc") == 0


def test_song_winner_and_denominator_can_come_from_different_charts():
    # EXPERT leads at 65; played MASTER caps at 85, unplayed ULTIMA at 90.
    exp = chart(1, 2, 10, 1_010_000)
    mas = chart(1, 3, 14, 925_000)  # 55 OP
    catalog = [chart(1, 4, 15), chart(2, 3, 12, 1_010_000)]
    report = analyze_chu_op([mas, exp], catalog)
    assert (report.played_count, report.catalog_count) == (1, 2)
    assert (report.total_op, report.max_total_op) == (65, 90 + 75)
    assert report.op_percent == pytest.approx(39.3939)
    leader, = report.top_entries
    assert (leader.music_id, leader.level_label, leader.full_combo, leader.op_ratio) == (
        1, "EXPERT", "AJC", 1.0)
    recommendation, = report.potential_entries
    assert (recommendation.level_label, recommendation.current_op, recommendation.max_op) == (
        "MASTER", 55, 85)
    assert recommendation.potential_gain == 30  # Actual song-level upside is 20.
    assert recommendation.op_ratio == pytest.approx(55 / 85)

    separate = analyze_chu_op([mas, exp], catalog, per_song_best=False)
    assert (separate.played_count, separate.catalog_count) == (2, 4)
    assert (separate.total_op, separate.max_total_op) == (65 + 55, 65 + 85 + 90 + 75)


def test_same_chart_uses_best_actual_play_not_highest_raw_score_or_synthetic_lamp():
    lower_aj = chart(score=1_007_500, full_combo="aj")
    higher_score = replace(lower_aj, score=1_007_999, full_combo="")
    for records in ([lower_aj, higher_score], [higher_score, lower_aj, lower_aj]):
        report = analyze_chu_op(records, per_song_best=False)
        assert report.total_op == 77
        assert report.played_count == report.catalog_count == 1
        assert report.top_entries[0].score == 1_007_500


def test_known_catalog_constant_wins_and_missing_record_constants_can_be_enriched():
    records = [chart(1, ds=None, score=1_007_500), chart(2, ds=10, score=1_010_000)]
    catalog = [chart(1, ds=13), chart(2, ds=12)]
    report = analyze_chu_op(iter(records), iter(catalog))
    assert report.total_op == 75 + 75 and report.max_total_op == 80 + 75
    assert report.played_count == report.catalog_count == 2
    assert records[0].ds is None


def test_potential_is_sorted_played_only_deduped_and_can_improve_song():
    rows = [
        chart(1, 1, 3, 100_000), chart(1, 2, 9, 100_000), chart(1, 3, 10, 1_010_000),
        chart(2, 3, 13, 950_000), chart(2, 4, 15, 925_000),
        chart(3, 3, 14, 990_000), chart(4, 3, 12, 0),
    ]
    p = analyze_chu_op(rows)
    # Both lower charts of #1 have room on paper but neither can beat its MASTER.
    assert [(e.music_id, e.level_index, e.potential_gain) for e in p.potential_entries] == [
        (2, 4, 30), (3, 3, 12)]
    # No loss of global totals through presentation limits, including zero.
    for n in (-1, 0, 1):
        short = analyze_chu_op(reversed(rows), top_n=n)
        assert (short.total_op, short.max_total_op) == (p.total_op, p.max_total_op)
        assert short.top_entries == p.top_entries[:max(0, n)]
        assert short.potential_entries == p.potential_entries[:max(0, n)]


def test_worlds_end_bad_ds_and_invalid_indices_do_not_enter_either_count():
    rows = [chart(1, 5, 14, 1_010_000), chart(2, -1, 14, 1_010_000),
            chart(3, 8, 14, 1_010_000), chart(4, ds=float("inf"), score=975_000),
            chart(5, ds=0, score=975_000)]
    report = analyze_chu_op(rows, rows)
    assert report == analyze_chu_op([])
    assert (report.total_op, report.max_total_op, report.op_percent) == (0, 0, 0)
    assert report.top_entries == report.potential_entries == ()


def test_catalog_without_plays_empty_and_chinese_summary():
    blank = analyze_chu_op([], [chart(), chart(music_id=2, score=1_010_000)])
    assert blank.total_op == blank.played_count == blank.op_percent == 0
    assert blank.max_total_op == 162 and blank.catalog_count == 2
    assert "暂无有效游玩成绩" in format_chu_op_summary(blank)
    text = format_chu_op_summary(analyze_chu_op([chart(score=1_007_501)]), "小明")
    for expected in ("小明", "76.0015 / 81", "1 / 1", "歌曲1", "MASTER", "+4.9985"):
        assert expected in text


def test_ambiguous_zero_requires_play_evidence_and_missing_score_stays_unplayed():
    absent = from_chunithm({"id": 1}, ds=13.2)
    assert absent.score == 0  # The adapter maps a missing score to zero.
    failed = chart(2, score=0, clear="failed")
    p = analyze_chu_op([absent, failed, chart(3, score=None)])
    assert (p.played_count, p.catalog_count, p.total_op) == (1, 3, 0)
    assert [e.music_id for e in p.top_entries] == [2]
    assert p.potential_entries[0].potential_gain == 81
