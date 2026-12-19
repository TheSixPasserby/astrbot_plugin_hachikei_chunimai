import pytest
from astrbot_plugin_hachikei_chunimai.data import filters as f
from astrbot_plugin_hachikei_chunimai.data.unified import (
    UnifiedScore,
    bump_mai_ideal_achievement,
    bump_chu_ideal_score,
    compute_mai_b40_ra,
)


@pytest.mark.parametrize("key", list(f.VERSION_MAP))
def test_versions(key):
    q = f.parse_mai_filter(key + "代")
    assert q.version_labels == f.VERSION_MAP[key] and not q.unmatched


@pytest.mark.parametrize("key", f.CHU_VERSIONS)
def test_chu_versions(key):
    q = f.parse_chu_filter(key.lower())
    assert q.version_labels == [key] and not q.unmatched


@pytest.mark.parametrize("chu", [False, True])
def test_genres(chu):
    parse = f.parse_chu_filter if chu else f.parse_mai_filter
    for alias, canonical in f.GENRES[chu].items():
        assert parse(alias).genres == [canonical]


def test_parse():
    q = f.parse_mai_filter("真超檄红谱白谱13+14 13.5-14.0 dx谱 新歌 理想拟合随机全含new")
    assert q.versions == list("真超檄") and q.diffs == [2, 4] and q.levels == ["13+", "14"]
    assert (q.ds_min, q.ds_max, q.chart_type, q.is_new) == (13.5, 14, "dx", True)
    assert q.random_pick and q.ideal and q.fit_ds and q.full_pool and q.include_new and not q.unmatched
    assert f.parse_mai_filter("舞萌舞舞").plate_goal == "舞舞"
    assert f.parse_mai_filter("晓将").min_rank == "sss"
    assert f.parse_mai_filter("紫代").versions == ["紫"]
    assert f.parse_mai_filter("旧框标准旧曲").is_new is False
    assert f.parse_mai_filter("dx框").era == "dx_cab"
    assert f.parse_mai_filter("dx2026").era == "dx2026"
    assert f.parse_mai_filter("14.3").ds_min == 14.3
    assert f.parse_chu_filter("彩绿黑谱彩谱").diffs == [4, 5]
    assert f.parse_chu_filter("谱师:Jack").charter == "jack"
    assert all(f.parse_mai_filter(x).charter for x in f.ART)
    assert not f.parse_mai_filter("50").summary
    assert f.parse_mai_filter("大家今晚吃什么").unmatched


@pytest.mark.parametrize(
    "word,value,ok",
    [
        ("寸", 96.9, True),
        ("寸", 97, False),
        ("锁", 99.94, False),
        ("名刀", 100.45, True),
        ("纯sss", 100.5, False),
        ("仅ss", 99.49, True),
        ("大将", 100.4999, False),
        ("100.4999%", 100.5, False),
        ("丢人", 94, True),
        ("牛逼", 100.5, True),
        ("理论", 100.9999, True),
    ],
)
def test_mai_status(word, value, ok):
    assert (
        f.match_mai_score(f.parse_mai_filter(word), UnifiedScore(1, "a", 3, ds=14, achievements=value)) == ok
    )


def test_lamps():
    s = UnifiedScore(1, "x", 3, fc="app", fs="fsdp", dx_score=97, max_dx_score=100)
    assert f.match_mai_score(f.parse_mai_filter("理论极神舞舞fdx+5星"), s)
    assert not f.match_mai_score(f.parse_mai_filter("4星"), s)
    s.full_combo = "alljusticecritical"
    s.clear = "hard"
    s.full_chain = "fullchain2"
    assert f.match_chu_score(f.parse_chu_filter("ajc aj 全连 fullchain hard 通关"), s)


@pytest.mark.parametrize(
    "word,value,ok",
    [
        ("寸", 989500, True),
        ("锁", 989799, False),
        ("锁", 1008800, True),
        ("纯sss", 1009000, False),
        ("1004999", 1005000, False),
        ("理论", 1010000, True),
        ("越级", 950000, False),
        ("鸟加", 1009000, True),
    ],
)
def test_chu_status(word, value, ok):
    assert f.match_chu_score(f.parse_chu_filter(word), UnifiedScore(1, "x", 3, score=value)) == ok


def test_bump():
    assert [bump_mai_ideal_achievement(x) for x in (0, 80, 90, 94, 97, 98, 99, 99.5, 100, 101)] == [
        80,
        90,
        94,
        97,
        98,
        99,
        99.5,
        100,
        100.5,
        100.5,
    ]
    assert [
        bump_chu_ideal_score(x) for x in (0, 975000, 990000, 1000000, 1005000, 1007500, 1009000, 1010000)
    ] == [975000, 990000, 1000000, 1005000, 1007500, 1009000, 1010000, 1010000]
    assert compute_mai_b40_ra(14, 100.5) == 196
    assert compute_mai_b40_ra(10, 100) == 135
    assert compute_mai_b40_ra(10, 97) == 121
