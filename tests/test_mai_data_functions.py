"""mai_data 纯函数测试：achievements_label / compute_ra / cross / in_or_equal。"""

from astrbot_plugin_hachikei_chunimai.data.mai_data import (
    MusicDataManager,
    achievements_label,
    cross,
    in_or_equal,
)


def test_achievements_label_thresholds():
    assert achievements_label(100.5) == "SSS+"
    assert achievements_label(100.0) == "SSS"
    assert achievements_label(99.5) == "SS+"
    assert achievements_label(99.0) == "SS"
    assert achievements_label(98.0) == "S+"
    assert achievements_label(97.0) == "S"
    assert achievements_label(94.0) == "AAA"
    assert achievements_label(90.0) == "AA"
    assert achievements_label(80.0) == "A"
    assert achievements_label(75.0) == "BBB"
    assert achievements_label(70.0) == "BB"
    assert achievements_label(60.0) == "B"
    assert achievements_label(50.0) == "C"
    assert achievements_label(49.99) == "D"


def test_compute_ra_basic():
    compute_ra = MusicDataManager.compute_ra
    # 现行 maimai DX 单曲 Ra = floor(ds * min(ach, 100.5) / 100 * factor) (+1 if AP)
    # 13.6 * 1.005 * 22.4 = 306.1632 -> 306
    assert compute_ra(13.6, 100.5) == 306
    # AP +1 奖励（CiRCLE 起）
    assert compute_ra(13.6, 100.5, is_ap=True) == 307
    # 封顶 100.5%
    assert compute_ra(13.6, 101.0) == 306
    # SSS: 13.6 * 1.0 * 21.6 = 293.76 -> 293
    assert compute_ra(13.6, 100.0) == 293
    # SS+: 13.6 * 0.995 * 21.1 = 285.5252 -> 285
    assert compute_ra(13.6, 99.5) == 285
    # SS: 13.6 * 0.99 * 20.8 = 280.0512 -> 280
    assert compute_ra(13.6, 99.0) == 280
    # S+: 13.6 * 0.98 * 20.3 = 270.5584 -> 270
    assert compute_ra(13.6, 98.0) == 270
    # S: 13.6 * 0.97 * 20.0 = 263.84 -> 263
    assert compute_ra(13.6, 97.0) == 263
    # AAA: 13.6 * 0.94 * 16.8 = 214.7712 -> 214
    assert compute_ra(13.6, 94.0) == 214
    # 低分 (<10% 返回 0)
    assert compute_ra(13.6, 5.0) == 0


def test_compute_ra_never_negative():
    compute_ra = MusicDataManager.compute_ra
    assert compute_ra(5.0, 5.0) == 0
    assert compute_ra(3.0, 0.0) == 0
    assert compute_ra(-1.0, 100.0) == 0


def test_cross_exact_match():
    ret, diffs = cross(["1", "2", "3", "4"], "3", [0, 1, 2, 3])
    assert ret is True
    assert diffs == [2]


def test_cross_list_match():
    ret, diffs = cross(["1", "2", "3", "4"], ["2", "4"], [0, 1, 2, 3])
    assert ret is True
    assert diffs == [1, 3]


def test_cross_tuple_range():
    ret, diffs = cross([10.0, 11.0, 12.0, 13.0], (11.0, 12.5), [0, 1, 2, 3])
    assert ret is True
    assert diffs == [1, 2]


def test_cross_empty_elem_returns_all():
    ret, diffs = cross(["1", "2"], "", [0, 1])
    assert ret is True
    assert diffs == [0, 1]


def test_in_or_equal():
    assert in_or_equal("a", "a") is True
    assert in_or_equal("a", ["a", "b"]) is True
    assert in_or_equal("c", ["a", "b"]) is False
    assert in_or_equal(11.5, (11.0, 12.0)) is True
    assert in_or_equal(13.0, (11.0, 12.0)) is False
    assert in_or_equal("x", ...) is True
