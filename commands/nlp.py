"""自然语言消息路由：猜歌答案、分数计算、运势、别名查歌等。"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ..core.event import is_group_message, is_self_message
from .alias import alias_query_handler
from .chu_score import chu_alias_query_handler, chu_search_alias_handler
from .fun import daily_fortune_handler, mai_what_handler, random_song_handler
from .mai_guess import mai_guess_solve_handler
from .mai_score import mai_score_calc_handler, mai_score_line_handler
from .mai_search import mai_search_alias_handler
from .mai_table import (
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
_RANDOM_PREFIX_RE = re.compile(r"^[来随给]个")
_TABLE_RE = re.compile(r"^(?!更新).+?定数表$")
_PROGRESS_RE = re.compile(r"进度\s*$")
_RISE_RE = re.compile(r"^我要在")
_ALIAS_QUERY_RE = re.compile(r"有什么别[名称]$")
_ALIAS_SEARCH_RE = re.compile(r"(是什么歌|是啥歌)$")


class NlpService:
    """自然语言路由服务：处理不带命令前缀的消息。"""

    def __init__(self, runtime: PluginRuntime) -> None:
        self.rt = runtime

    async def handle(self, event: AstrMessageEvent):
        """路由自然语言消息（不含账号/同步的 pending 监听）。"""
        if self.rt.is_group_disabled(event) or is_self_message(event):
            return

        text = event.get_message_str().strip()
        if not text:
            return
        game = self.rt.resolve_game(event)

        if game == "maimai":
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

            if _MAI_WHAT_RE.match(text):
                async for r in mai_what_handler(event, self.rt.music_data):
                    yield r
                return

            if _RANDOM_PREFIX_RE.match(text):
                async for r in random_song_handler(event, self.rt.music_data):
                    yield r
                return

            if text.startswith("分数线"):
                async for r in mai_score_line_handler(event, self.rt.music_data):
                    yield r
                return

            if _TABLE_RE.match(text):
                async for r in mai_rating_table_handler(event, self.rt.music_data):
                    yield r
                return

            if _PROGRESS_RE.search(text):
                qq = self.rt.get_qq(event)
                df_token = self.rt.get_df_token(event)
                if text[:1].isdigit():
                    async for r in mai_level_progress_handler(
                        event, self.rt.api, self.rt.music_data, qq=qq, token=df_token
                    ):
                        yield r
                else:
                    async for r in mai_plate_progress_handler(
                        event, self.rt.api, self.rt.music_data, qq=qq, token=df_token
                    ):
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

        if _ALIAS_QUERY_RE.search(text):
            if game == "chunithm":
                async for r in chu_alias_query_handler(event, self.rt.chu_data):
                    yield r
            else:
                async for r in alias_query_handler(event, self.rt.music_data):
                    yield r
            return

        if _ALIAS_SEARCH_RE.search(text):
            if game == "chunithm":
                async for r in chu_search_alias_handler(event, self.rt.chu_data):
                    yield r
            else:
                async for r in mai_search_alias_handler(event, self.rt.music_data):
                    yield r
            return
