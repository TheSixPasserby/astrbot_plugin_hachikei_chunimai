"""把两套曲库和查分器记录转换为单曲卡片。"""

from ..core.event import image_result
from ..core.logging import get_logger
from ..data.mai_data import achievements_label
from ..data.unified import from_chunithm, from_divingfish_chart, from_lxns_maimai
from ..render.song_card import SongCardData, SongCardDifficulty, render_song_card
from .score_common import render_image_async

logger = get_logger(__name__)


def fitted_ds(song, i):
    stats = getattr(song, "stats", None) or []
    stat = stats[i] if i < len(stats) else None
    return stat.get("fit_diff") if isinstance(stat, dict) else getattr(stat, "fit_diff", None)


def build_card(song, mgr, game, records, history):
    chu = game == "chunithm"
    info = song if chu else song.basic_info
    aliases = getattr(mgr, "get_aliases" if chu else "get_aliases_for_music", None)
    card = SongCardData(game, song.id, song.title, info.artist, info.genre, info.bpm,
                        str(info.version), "" if chu else song.type, aliases(song.id) if aliases else [])
    jp = {}
    if history:
        try:
            snapshot = history.get_history(game, song.id, song)
            if snapshot:
                jp = {r.diff_index: r.jp_ds for r in snapshot.rows}
        except Exception:
            logger.warning("单曲卡日服定数不可用")
    scores = {}
    for record in records:
        if chu:
            score = from_chunithm(record)
        else:
            score = from_lxns_maimai(record) if isinstance(record, dict) else from_divingfish_chart(record)
            score.rate = score.rate or achievements_label(score.achievements)
        scores[score.level_index] = score
    if chu:
        for diff in song.difficulties:
            if diff.get("disabled"):
                continue
            i = diff["difficulty"]
            raw = diff.get("notes")
            notes = dict(raw) if isinstance(raw, dict) else {}
            if isinstance(raw, int):
                notes["total"] = raw
            if notes and "total" not in notes:
                notes["total"] = sum(notes.get(key) or 0 for key in ("tap", "hold", "slide", "air", "flick"))
            card.difficulties.append(SongCardDifficulty(
                i, diff.get("level", "?"), diff.get("level_value"), jp_ds=jp.get(i),
                charter=diff.get("note_designer") or "", notes=notes, score=scores.get(i)))
    else:
        for i, ds in enumerate(song.ds):
            chart = song.charts[i] if i < len(song.charts) else None
            notes = {}
            if chart:
                keys = ("tap", "hold", "slide", "touch", "break") if len(chart.notes) == 5 else (
                    "tap", "hold", "slide", "break")
                notes = dict(zip(keys, chart.notes), total=sum(chart.notes))
                if i in scores:
                    scores[i].max_dx_score = notes["total"] * 3
            card.difficulties.append(SongCardDifficulty(
                i, song.level[i], ds, fitted_ds(song, i), jp.get(i),
                chart.charter if chart else "", notes, scores.get(i)))
    return card


async def song_picture(event, mgr, song, game, cover_cache, ds_history, records=()):
    if cover_cache is None:
        return None
    try:
        card = build_card(song, mgr, game, records, ds_history)
        cover = await cover_cache.get(int(song.id))
        pic = await render_image_async(render_song_card, card, cover, label="单曲卡")
        if pic:
            return image_result(event, pic)
    except Exception:
        logger.exception("单曲卡不可用，回退文字")
    return None
