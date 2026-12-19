"""趣味功能：今日运势、随机推荐、随机选歌。"""

from __future__ import annotations

import random
import re
from typing import TYPE_CHECKING, Any

from ..core.event import plain_result
from ..core.utils import DIFF_LABEL_TO_INDEX, now_cn, qq_hash, secure_choice
from ..data.mai_data import MusicDataManager

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent

_FORTUNES = [
    ("大吉", "今天打 mai 一定会有好成绩！"),
    ("中吉", "稳扎稳打，今天适合刷分。"),
    ("小吉", "小心手滑，注意节奏。"),
    ("吉", "平平淡淡才是真。"),
    ("末吉", "今天可能不太顺利，休息一下吧。"),
]

_RANDOM_RE = re.compile(r"^[来随给]个(?:(dx|sd|标准))?([绿黄红紫白]?)([0-9]+\+?)$", re.I)


async def daily_fortune_handler(event: AstrMessageEvent, data_mgr: MusicDataManager, **_: Any):
    """每日运势。"""
    qq = str(event.get_sender_id())
    today = now_cn().strftime("%Y%m%d")
    seed = int(f"{qq_hash(qq)}{today}")
    rng = random.Random(seed)

    music = rng.choice(data_mgr.music_list) if data_mgr.music_list else None
    fortune = rng.choice(_FORTUNES)

    lines = [f"🎱 今日运势 — {fortune[0]}", fortune[1]]
    if music:
        lines.append(f"🎵 今日推荐：{music.title}")
    yield plain_result(event, "\n".join(lines))


async def mai_what_handler(event: AstrMessageEvent, data_mgr: MusicDataManager, **_: Any):
    """mai什么 — 随机推荐。"""
    rt = _.get("rt")
    if rt and event.get_message_str().strip().endswith("推分"):
        from .score_common import fetch_mai_all_scores
        from ..data.unified import bump_mai_ideal_achievement

        try:
            player = await fetch_mai_all_scores(rt, event)
        except Exception:
            player = None
        choices = []
        if player:
            for new, limit in [(False, 35), (True, 15)]:
                pool = sorted((s for s in player.scores if s.is_new == new), key=lambda s: -s.rating)
                floor = pool[limit - 1].rating if len(pool) >= limit else 0
                for score in pool[: limit + 20]:
                    target = bump_mai_ideal_achievement(score.achievements)
                    gain = MusicDataManager.compute_ra(
                        score.ds or 0, target, is_ap=score.fc in ("ap", "app")
                    ) - max(floor, score.rating)
                    if gain > 0:
                        choices.append(
                            f"{score.title} {score.level_label} · {score.achievements:.4f}% → {target}% · Rating +{gain:g}"
                        )
        if choices:
            yield plain_result(event, secure_choice(choices))
            return
    music = secure_choice(list(data_mgr.music_list)) if data_mgr.music_list else None
    if not music:
        yield plain_result(event, "曲库为空。")
        return

    levels = " / ".join(music.level)
    yield plain_result(
        event,
        f"🎵 随机推荐：{music.title}\n"
        f"  曲师: {music.basic_info.artist}\n"
        f"  难度: {levels}\n"
        f"  BPM: {music.basic_info.bpm}",
    )


async def random_song_handler(event: AstrMessageEvent, data_mgr: MusicDataManager, **_: Any):
    """来/随/给个 + 难度等级。"""
    text = event.get_message_str().strip()
    m = _RANDOM_RE.match(text)
    if not m:
        return

    type_filter = m.group(1).lower() if m.group(1) else None
    diff_char = m.group(2)
    level = m.group(3)

    type_map = {"dx": "DX", "sd": "SD", "标准": "SD"}
    music_type = type_map.get(type_filter) if type_filter else None
    diff_idx = DIFF_LABEL_TO_INDEX.get(diff_char)

    music = data_mgr.random_music(level=level, diff=diff_idx, type=music_type)
    if not music:
        yield plain_result(event, "未找到符合条件的歌曲。")
        return

    levels = " / ".join(music.level)
    yield plain_result(
        event,
        f"🎵 随机选歌：{music.title}\n  类型: {music.type} | 难度: {levels}",
    )


async def roll_handler(event):
    options = event.get_message_str().strip().split()[1:]
    if not options:
        value = random.randint(1, 100)
    elif len(options) == 1 and re.fullmatch(r"[+-]?\d+", options[0]):
        if len(options[0]) > 100 or int(options[0]) <= 0:
            yield plain_result(event, "请提供正整数上限。")
            return
        value = random.randint(1, int(options[0]))
    else:
        value = secure_choice(options)
    yield plain_result(event, str(value))


async def chu_what_handler(event, data_mgr):
    song = data_mgr.random_song()
    if not song:
        yield plain_result(event, "曲库为空。")
        return
    levels = " / ".join(str(d.get("level_value") or "-") for d in song.difficulties)
    yield plain_result(
        event, f"{song.id} · {song.title}\n{song.artist} · {song.genre} · BPM {song.bpm}\n定数 {levels}"
    )
