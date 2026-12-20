"""自然语言消息路由：猜歌答案、分数计算、运势、别名查歌等。"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ..core.event import group_id, is_group_message, is_self_message
from .arcade import ArcadeService
from .mai_letter import LetterGameService
from .alias import alias_query_handler
from .chu_score import chu_alias_query_handler, chu_score_line_handler, chu_search_alias_handler
from . import prober_ext as extra
from ..data.filters import parse_mai_filter, parse_chu_filter
from .fun import _RANDOM_RE, chu_what_handler, daily_fortune_handler, mai_what_handler, random_song_handler
from .mai_guess import mai_guess_solve_handler
from .mai_score import mai_score_calc_handler, mai_score_line_handler
from .mai_search import mai_search_alias_handler
from .mai_table import (
    _LEVEL_PROG_RE,
    _PLATE_RE,
    mai_level_progress_handler,
    mai_plate_progress_handler,
    mai_rating_table_handler,
    mai_rise_score_handler,
)

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent
    from ..core.context import PluginRuntime

_SCORE_CALC_RE = re.compile(r"^[\d.]+的[\d.]+是多少分$")
_FORTUNE_RE = re.compile(r"^(今日mai|今日舞萌|今日运势)$")
_MAI_WHAT_RE = re.compile(r"^.*mai.*什么")
_RISE_RE = re.compile(r"^我要在")
_ALIAS_QUERY_RE = re.compile(r"有什么别[名称]$")
_ALIAS_SEARCH_RE = re.compile(r"(是什么歌|是啥歌)$")


class NlpService:
    """自然语言路由服务：处理不带命令前缀的消息。"""

    def __init__(self, runtime: PluginRuntime) -> None:
        self.rt = runtime
        self.letter = LetterGameService(runtime)
        self.arcade = ArcadeService(getattr(runtime, "arcade_store", None))

    async def handle(self, event: AstrMessageEvent):
        """路由自然语言消息（不含账号/同步的 pending 监听）。"""
        if self.rt.is_group_disabled(event) or is_self_message(event):
            return

        text = event.get_message_str().strip()
        if not text:
            return
        if is_group_message(event) and not text.startswith("/"):
            if self.letter.has_active(group_id(event)):
                action = None
                if text == "不玩了":
                    action = "stop", ""
                elif match := re.fullmatch(r"开字母\s*(.+)", text):
                    action = "letter", match[1]
                elif match := re.fullmatch(r"开歌\s*(#?\d+\s+.+)", text):
                    action = "song", match[1]
                if action:
                    async for result in self.letter.play(event, *action):
                        yield result
                    return
            if self.arcade.store is not None and not (
                text == "j" and getattr(event, "is_at_or_wake_command", False)
            ):
                async for result in self.arcade.try_nlp(event):
                    yield result
                    return
        # 群聊中先尝试匹配猜歌答案；仅在确实猜中并产出消息时才拦截，未猜中则继续走后续 NLP 规则
        if is_group_message(event):
            solved = False
            async for r in mai_guess_solve_handler(event, self.rt.music_data):
                solved = True
                yield r
            if solved:
                return

        if _SCORE_CALC_RE.match(text):
            async for r in mai_score_calc_handler(event, self.rt.music_data):
                yield r
            return

        if _FORTUNE_RE.match(text):
            async for r in daily_fortune_handler(event, self.rt.music_data):
                yield r
            return

        if _MAI_WHAT_RE.match(text) and not text.endswith(("有什么歌", "是什么歌")):
            async for r in mai_what_handler(event, self.rt.music_data, rt=self.rt):
                yield r
            return

        if _RANDOM_RE.fullmatch(text):
            async for r in random_song_handler(event, self.rt.music_data):
                yield r
            return

        if text.startswith("分数线"):
            async for r in mai_score_line_handler(event, self.rt.music_data):
                yield r
            return

        if text.endswith("进度") and (_PLATE_RE.fullmatch(text) or _LEVEL_PROG_RE.fullmatch(text)):
            prober = self.rt.get_prober(event, "maimai") if hasattr(self.rt, "get_prober") else "divingfish"
            if hasattr(self.rt, "resolve_credentials"):
                creds = await self.rt.resolve_credentials(event)
                qq, df_token, lxns_token = creds.qq, creds.df_token, creds.lxns_token
            else:
                qq = self.rt.get_qq(event)
                df_token = self.rt.get_df_token(event)
                lxns_token = ""
            lxns = getattr(self.rt, "lxns", None)
            if text[:1].isdigit():
                async for r in mai_level_progress_handler(
                    event, self.rt.api, self.rt.music_data,
                    qq=qq, token=df_token, prober=prober, lxns=lxns, lxns_token=lxns_token,
                ):
                    yield r
            else:
                async for r in mai_plate_progress_handler(
                    event, self.rt.api, self.rt.music_data,
                    qq=qq, token=df_token, cover_cache=getattr(self.rt, "mai_covers", None),
                    prober=prober, lxns=lxns, lxns_token=lxns_token,
                ):
                    yield r
            return

        if match := re.fullmatch(r"我要上\s*([0-9]{4,5}(?:\s*(?:不看拟合|原定数))?(?:\s*(?:文字|纯文本|text))?)", text, re.I):
            async for r in extra.rating_plan_handler(event, self.rt, match[1], game="maimai"):
                yield r
            return

        if match := re.fullmatch(r"中二我要上\s*([0-9]{1,2}(?:\.[0-9]+)?(?:\s+(?:o30|b50))?(?:\s*(?:文字|纯文本|text))?)", text, re.I):
            async for r in extra.rating_plan_handler(event, self.rt, match[1], game="chunithm"):
                yield r
            return

        if _RISE_RE.match(text):
            prober = self.rt.get_prober(event, "maimai")
            creds = await self.rt.resolve_credentials(event)
            async for r in mai_rise_score_handler(
                event,
                self.rt.api,
                self.rt.music_data,
                prober=prober,
                lxns=self.rt.lxns,
                lxns_token=creds.lxns_token,
                qq=creds.qq,
                token=creds.df_token,
            ):
                yield r
            return

        if text.startswith("中二分数线"):
            async for r in chu_score_line_handler(event, self.rt.chu_data):
                yield r
            return

        # 整条消息必须完全解析，避免聊天片段或已有的显式指令被再次消费。
        if text.startswith("/") or text.isdigit() or len(text) > 160:
            return
        if text == "秋什么" and not getattr(event, "is_at_or_wake_command", False):
            async for r in chu_what_handler(event, self.rt.chu_data):
                yield r
            return
        history = re.fullmatch(r"(中二|舞萌)?(.+?)定数历史", text)
        if history and text not in ("更新定数历史", "中二定数历史", "舞萌定数历史") and history[2].strip():
            target = "chunithm" if history[1] == "中二" else "maimai"
            async for result in extra.ds_history_handler(event, self.rt, history[2], game=target):
                yield result
            return
        jp = re.fullmatch(r"(中二|舞萌)?((?:日服|jp)\s*\d{1,2}(?:\+|\.\d)?)定数表(?:\s+(\d+))?", text, re.I)
        if jp:
            target = "chunithm" if jp[1] == "中二" else "maimai"
            arg = jp[2] + (" " + jp[3] if jp[3] else "")
            if target == "chunithm":
                route = extra.chu_ds_table_handler(event, self.rt, arg)
            else:
                route = mai_rating_table_handler(event, self.rt.music_data, self.rt.mai_covers, rt=self.rt, arg=arg)
            async for result in route:
                yield result
            return
        dan = re.fullmatch(
            r"随机(超上级?|[红紫](?:超上|初|中|上)级|(?:expert|master)\s*(?:超上|初|中|上)级|真?[初二三四五六七八九十]段|[真里]皆传)",
            text,
            re.I,
        )
        if dan:
            async for r in extra.random_dan_handler(event, self.rt, dan[1]):
                yield r
            return
        suffix = re.fullmatch(
            r"(.+?)(未完成表|完成表|分数列表|定数表|有什么歌|b40|b30|o30|b50|50)(?:\s+(\d+))?", text, re.I
        )
        pick = text.startswith("随个") and not _RANDOM_RE.fullmatch(text)
        if suffix or pick:
            arg, kind, page = suffix.groups() if suffix else (text[2:], "有什么歌", None)
            kind = kind.lower()
            target = "chunithm" if kind in ("b30", "o30") else "maimai"
            if arg.startswith("中二"):
                target, arg = "chunithm", arg[2:].strip()
            elif kind in ("完成表", "未完成表") and parse_mai_filter(arg).unmatched:
                target = "chunithm"
            if page and kind != "分数列表":
                return
            if arg in ("舞萌", "中二") and kind == "定数表":
                return
            if kind == "50" and arg.lower() in ("r", "b", "ap", "mai", "maib", "歌", "最近", "cb"):
                return
            q = (parse_chu_filter if target == "chunithm" else parse_mai_filter)(arg)
            if not q.summary or q.unmatched:
                return
            if kind == "定数表":
                route = (
                    extra.chu_ds_table_handler(event, self.rt, arg)
                    if target == "chunithm"
                    else mai_rating_table_handler(
                        event, self.rt.music_data, getattr(self.rt, "mai_covers", None), rt=self.rt
                    )
                )
            elif kind in ("完成表", "未完成表"):
                route = extra.completion_table_handler(event, self.rt, arg, game=target, unfinished=kind == "未完成表")
            elif kind == "分数列表":
                route = extra.score_list_handler(event, self.rt, arg + (" " + page if page else ""), game=target)
            elif kind == "有什么歌":
                route = extra.search_handler(event, self.rt, arg, game=target, pick=pick)
            else:
                route = extra.custom_best_handler(
                    event, self.rt, arg, game=target, size=int(kind[-2:]), overall=kind == "o30",
                )
            async for r in route:
                yield r
            return

        query = _ALIAS_QUERY_RE.search(text)
        match = query or _ALIAS_SEARCH_RE.search(text)
        if not match:
            return
        key = text[:match.start()].strip()
        chu = key.startswith("中二")
        if not key.removeprefix("中二").strip():
            return
        if not chu:
            mai = self.rt.music_data
            if query:
                key = re.sub(r"^id\s?", "", key)
                found = any(mai.resolve_music(key))
            else:
                found = mai.find_music_by_alias(key) or mai.find_music_by_keyword(key)
            if not found:
                mgr = self.rt.chu_data
                chu = bool(mgr.resolve_song(key) if query else mgr.find_by_keyword(key))
        if chu:
            handler = chu_alias_query_handler if query else chu_search_alias_handler
            data = self.rt.chu_data
        else:
            handler = alias_query_handler if query else mai_search_alias_handler
            data = self.rt.music_data
        async for result in handler(event, data):
            yield result
