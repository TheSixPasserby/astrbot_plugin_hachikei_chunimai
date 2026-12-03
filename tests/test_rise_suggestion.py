"""推分建议 _rise_suggestion 纯函数测试。"""

from astrbot_plugin_hachikei_chunimai.commands.mai_table import _rise_suggestion
from astrbot_plugin_hachikei_chunimai.data.mai_data import MusicDataManager


class _Chart:
    def __init__(self, song_id, level_index, achievements, ra, title):
        self.song_id = song_id
        self.level_index = level_index
        self.achievements = achievements
        self.ra = ra
        self.title = title


class _Music:
    def __init__(self, id_, ds, level):
        self.id = str(id_)
        self.ds = ds
        self.level = level


def _music(ds, level):
    return _Music(1, ds, level)


def test_level_index_locked_not_other_difficulty():
    music = _music(ds=[8.0, 9.0, 10.0, 13.6, 0.0], level=["1", "2", "3", "4", "5"])
    old_ra = MusicDataManager.compute_ra(13.6, 98.0)  # 270
    chart = _Chart("1", level_index=3, achievements=98.0, ra=old_ra, title="Song")
    sug = _rise_suggestion(chart, music, level=None)
    assert sug is not None
    gain, title, lv, got_old_ra, new_ra = sug
    assert got_old_ra == 270
    assert new_ra == MusicDataManager.compute_ra(13.6, 99.0) == 280
    assert gain == 10


def test_out_of_range_level_index_returns_none():
    music = _music(ds=[10.0, 11.0, 12.0, 13.0], level=["1", "2", "3", "4"])
    chart = _Chart("1", level_index=9, achievements=99.0, ra=100, title="Song")
    assert _rise_suggestion(chart, music, level=None) is None


def test_negative_level_index_returns_none():
    music = _music(ds=[10.0], level=["1"])
    chart = _Chart("1", level_index=-1, achievements=99.0, ra=100, title="Song")
    assert _rise_suggestion(chart, music, level=None) is None


def test_level_filter_applied_after_lock():
    music = _music(ds=[10.0, 12.0], level=["10", "12"])
    chart = _Chart("1", level_index=1, achievements=99.0, ra=247, title="Song")
    assert _rise_suggestion(chart, music, level="10") is None
    assert _rise_suggestion(chart, music, level="12") is not None


def test_no_suggestion_when_new_ra_not_higher():
    music = _music(ds=[13.6], level=["13+"])
    chart = _Chart("1", level_index=0, achievements=100.5, ra=306, title="Song")
    assert _rise_suggestion(chart, music, level=None) is None


def test_song_not_found_handled_by_caller():
    music = _music(ds=[], level=[])
    chart = _Chart("1", level_index=0, achievements=99.0, ra=100, title="Song")
    assert _rise_suggestion(chart, music, level=None) is None
