"""commands.fun 趣味功能测试。"""

import random

from astrbot_plugin_hachikei_chunimai.commands.fun import _FORTUNES


def test_fortunes_non_empty():
    assert len(_FORTUNES) == 5
    assert all(label and text for label, text in _FORTUNES)


def test_fortunes_deterministic():
    r1 = random.Random(12345).choice(_FORTUNES)
    r2 = random.Random(12345).choice(_FORTUNES)
    assert r1 == r2
