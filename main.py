"""插件入口：注册、生命周期与命令薄委托路由。"""

from __future__ import annotations

from astrbot.api import AstrBotConfig, logger
from astrbot.api.all import register
from astrbot.api.event import AstrMessageEvent, MessageEventResult
from astrbot.api.event.filter import EventMessageType, command, event_message_type
from astrbot.api.star import Context, Star, StarTools

from .commands.account import AccountService
from .commands.admin import AdminService
from .commands.alias import (
    AliasPushService,
    alias_agree_handler,
    alias_apply_handler,
    alias_local_apply_handler,
    alias_push_handler,
    alias_status_handler,
    update_alias_handler,
)
from .commands.chu_score import (
    chu_b30_handler,
    chu_id_handler,
    chu_minfo_handler,
    chu_score_line_handler,
    chu_search_artist_handler,
    chu_search_base_handler,
    chu_search_bpm_handler,
    chu_search_charter_handler,
    chu_search_handler,
)
from .commands.help import admin_help_handler, help_handler
from .commands.mai_guess import mai_guess_music_handler, mai_guess_pic_handler, mai_reset_guess_handler
from .commands.mai_score import (
    lxns_mai_b50_handler,
    lxns_mai_minfo_handler,
    mai_b50_handler,
    mai_ginfo_handler,
    mai_minfo_handler,
    mai_my_ranking_handler,
    mai_ranking_handler,
    mai_score_line_handler,
)
from .commands.mai_search import (
    mai_query_by_id_handler,
    mai_search_artist_handler,
    mai_search_base_handler,
    mai_search_bpm_handler,
    mai_search_charter_handler,
    mai_search_music_handler,
)
from .commands import prober_ext as extra, fun
from .commands.mai_table import mai_rating_table_handler, mai_rise_score_handler
from .commands.nlp import NlpService
from .commands.sync import SyncService
from .core.context import BIND_HINT, PluginRuntime
from .core.event import extract_at_targets, is_self_message, user_key


@register(
    "astrbot_plugin_hachikei_chunimai",
    "TheSixPasserby",
    "maimai DX / CHUNITHM 综合助手：查分、搜歌、猜歌、牌桌、别名。",
    "0.5.2",
    "",
)
class MaiChuPlugin(Star):
    """maimai DX / CHUNITHM 综合助手插件。"""

    _BIND_HINT = BIND_HINT

    def __init__(self, context: Context, config: AstrBotConfig | dict) -> None:
        super().__init__(context)
        self.config = config if isinstance(config, dict) else {}
        data_dir = StarTools.get_data_dir(plugin_name="astrbot_plugin_hachikei_chunimai")

        self.rt = PluginRuntime(context, self.config, data_dir)
        self.alias_push = AliasPushService(self.rt.api, self.config.get("alias_push_uuid", ""))

        self.account = AccountService(self.rt.user_store, self.rt.group_store, self.config, self.rt.lxns, runtime=self.rt)
        self.sync = SyncService(self.rt)
        self.admin = AdminService(self.rt)
        self.nlp = NlpService(self.rt)

    # --- 生命周期 ---

    async def initialize(self) -> None:
        expired = await self.rt.initialize()
        if expired:
            self.account.mark_expired_tokens(expired)
        if self.config.get("enable_alias_push") and self.config.get("alias_push_uuid"):
            await self.alias_push.start(self.context, self.rt.group_store)
        logger.info("maimai DX / CHUNITHM 插件已加载")

    async def terminate(self) -> None:
        self.account.cancel_all()
        self.sync.cancel_all()
        self.nlp.letter.cancel_all()
        await self.alias_push.stop()
        await self.rt.close()
        logger.info("插件已卸载")

    # --- 通用路由辅助 ---

    @staticmethod
    def _message(text: str) -> MessageEventResult:
        return MessageEventResult().message(text)

    def _ready_error(self, game: str) -> str | None:
        if game == "chunithm" and not self.rt.chu_ready():
            return "⚠️ CHUNITHM 曲库未就绪，请稍后重试或让管理员更新数据。"
        if game == "maimai" and not self.rt.music_ready():
            return "⚠️ maimai 曲库未就绪，请稍后重试或让管理员更新数据。"
        return None

    async def _route_b50(
        self, event: AstrMessageEvent, game: str, *,
        ap_only: bool = False, chu_b50: bool = False, chu_o30: bool = False,
    ):
        creds = await self.rt.resolve_credentials(event)
        prober = self.rt.get_prober(event, "maimai") if game == "maimai" and not ap_only else "lxns"
        has_explicit_query = len(event.get_message_str().strip().split(maxsplit=1)) > 1
        logger.info(
            f"[B50] game={game}, prober={prober}, qq={creds.qq}, "
            f"has_lxns_token={bool(creds.lxns_token)}, has_df_token={bool(creds.df_token)}"
        )
        if not creds.has_any and not has_explicit_query:
            yield self._message(self._BIND_HINT)
            return
        if err := self._ready_error(game):
            yield self._message(err)
            return
        prefs = self.rt.user_store.get_prefs(user_key(event))
        targets = extract_at_targets(event)
        if has_explicit_query or (targets and any(uid != str(event.get_self_id()) for uid in targets)):
            prefs = {k: v for k, v in prefs.items() if k == "b50_theme"}
        if game == "chunithm":
            async for r in chu_b30_handler(
                event, self.rt.lxns, self.rt.chu_data,
                qq=creds.qq, lxns_token=creds.lxns_token, cover_cache=self.rt.chu_covers,
                user_prefs=prefs, b50=chu_b50, o30=chu_o30,
            ):
                yield r
        elif prober == "lxns":
            async for r in lxns_mai_b50_handler(
                event, self.rt.lxns, qq=creds.qq, music_data=self.rt.music_data,
                lxns_token=creds.lxns_token, cover_cache=self.rt.mai_covers, ap_only=ap_only,
                user_prefs=prefs,
            ):
                yield r
        else:
            async for r in mai_b50_handler(
                event, self.rt.api, self.rt.music_data,
                qq=creds.qq, token=creds.df_token, cover_cache=self.rt.mai_covers,
                user_prefs=prefs,
            ):
                yield r

    async def _route_minfo(self, event: AstrMessageEvent, game: str):
        creds = await self.rt.resolve_credentials(event)
        prober = self.rt.get_prober(event, "maimai") if game == "maimai" else "lxns"
        logger.info(
            f"[minfo] game={game}, prober={prober}, qq={creds.qq}, "
            f"has_lxns_token={bool(creds.lxns_token)}, has_df_token={bool(creds.df_token)}"
        )
        if not creds.has_any:
            yield self._message(self._BIND_HINT)
            return
        if err := self._ready_error(game):
            yield self._message(err)
            return
        options = self._card_options(game)
        if game == "chunithm":
            async for r in chu_minfo_handler(
                event, self.rt.lxns, self.rt.chu_data, qq=creds.qq, lxns_token=creds.lxns_token, **options
            ):
                yield r
        elif prober == "lxns":
            async for r in lxns_mai_minfo_handler(
                event, self.rt.lxns, qq=creds.qq, music_data=self.rt.music_data, lxns_token=creds.lxns_token, **options
            ):
                yield r
        else:
            async for r in mai_minfo_handler(
                event, self.rt.api, self.rt.music_data, qq=creds.qq, token=creds.df_token, **options
            ):
                yield r

    def _card_options(self, game):
        cache = self.rt.chu_covers if game == "chunithm" else self.rt.mai_covers
        return dict(cover_cache=cache, ds_history=self.rt.ds_history)

    async def _run_mai_alias_cmd(self, event: AstrMessageEvent, handler, **kwargs):
        if self.rt.is_group_disabled(event):
            return
        async for r in handler(event, **kwargs):
            yield r

    # ================================================================
    # 账号 / 管理 / 帮助
    # ================================================================

    @command("switchprober", alias={"切换查分器", "更改查分器"})
    async def _switch_prober(self, event: AstrMessageEvent):
        """切换当前群聊使用的 maimai 查分器（水鱼/落雪）。"""
        async for r in self.admin.switch_prober(event):
            yield r

    @command("绑定QQ")
    async def _bind_qq(self, event: AstrMessageEvent):
        """绑定用于查分的 QQ 号码。"""
        async for r in self.account.bind_qq(event):
            yield r

    @command("unbindqq", alias={"解绑QQ", "解绑QQ号"})
    async def _unbind_qq(self, event: AstrMessageEvent):
        """解除已绑定的 QQ 号码。"""
        async for r in self.account.unbind_qq(event):
            yield r

    @command("bindlxns", alias={"绑定落雪"})
    async def _bind_lxns(self, event: AstrMessageEvent):
        """绑定落雪查分器账号（OAuth 授权）。"""
        async for r in self.account.bind_lxns(event):
            yield r

    @command("unbindlxns", alias={"解绑落雪"})
    async def _unbind_lxns(self, event: AstrMessageEvent):
        """解除已绑定的落雪查分器账号。"""
        async for r in self.account.unbind_lxns(event):
            yield r

    @command("binddf", alias={"绑定水鱼"})
    async def _bind_divingfish(self, event: AstrMessageEvent):
        """绑定水鱼查分器 Import-Token。"""
        async for r in self.account.bind_divingfish(event):
            yield r

    @command("unbinddf", alias={"解绑水鱼"})
    async def _unbind_divingfish(self, event: AstrMessageEvent):
        """解除已绑定的水鱼查分器凭据。"""
        async for r in self.account.unbind_divingfish(event):
            yield r

    @command("设置头像", alias={"seticon"})
    async def _set_icon(self, event: AstrMessageEvent):
        """设置或重置分表头像。"""
        async for result in self.account.set_icon(event):
            yield result

    @command("设置牌子", alias={"setplate"})
    async def _set_plate(self, event: AstrMessageEvent):
        """设置或重置分表牌子。"""
        async for result in self.account.set_plate(event):
            yield result

    @command("设置背景框", alias={"setframe"})
    async def _set_frame(self, event: AstrMessageEvent):
        """设置或重置分表背景框。"""
        async for result in self.account.set_frame(event):
            yield result

    @command("设置主题", alias={"settheme", "切换主题"})
    async def _set_theme(self, event: AstrMessageEvent):
        """设置或重置分表主题。"""
        async for result in self.account.set_theme(event):
            yield result

    @command("account", alias={"绑定账号", "账号状态", "我的绑定"})
    async def _account_status(self, event: AstrMessageEvent):
        """查看当前账号的绑定状态与指引。"""
        async for r in self.account.account_status(event):
            yield r

    @command("help", alias={"帮助"})
    async def _help(self, event: AstrMessageEvent):
        """查看帮助图，发送 help 中二 或 help chu 使用深色主题。"""
        if self.rt.is_group_disabled(event):
            return
        args = event.get_message_str().strip().lower().split()
        theme = "chunithm" if args[1:] in (["中二"], ["chu"]) else "maimai"
        async for r in help_handler(event, theme):
            yield r

    @command("ahelp", alias={"管理帮助"})
    async def _admin_help(self, event: AstrMessageEvent):
        """查看管理员专用指令帮助菜单。"""
        if not self.rt.is_admin(event):
            return
        async for r in admin_help_handler(event):
            yield r

    @command("插件状态")
    async def _plugin_status(self, event: AstrMessageEvent):
        """管理员查看各子系统与数据源就绪状态。"""
        async for r in self.admin.plugin_status(event):
            yield r

    @command("gametoggle", alias={"开启功能", "关闭功能", "maitoggle"})
    async def _toggle_maimai(self, event: AstrMessageEvent):
        """管理员开启或关闭当前群的插件功能。"""
        async for r in self.admin.toggle_maimai(event):
            yield r

    @command("switchalias", alias={"更改别名源", "切换别名源"})
    async def _switch_alias_source(self, event: AstrMessageEvent):
        """管理员切换歌曲别名数据源（水鱼/落雪）。"""
        async for r in self.admin.switch_alias_source(event):
            yield r

    @command("maiupdate", alias={"更新maimai数据"})
    async def _update_data(self, event: AstrMessageEvent):
        """管理员手动刷新 maimai 与 CHUNITHM 曲库及别名。"""
        async for r in self.admin.update_data(event):
            yield r

    @command("qqpanel", alias={"同步QQ指令", "注册QQ指令"})
    async def _sync_qqbot_panel(self, event: AstrMessageEvent):
        """管理员同步常用命令至 QQ 官方机器人指令面板。"""
        async for r in self.admin.sync_qqbot_panel(event):
            yield r

    # ================================================================
    # maimai 专属命令
    # ================================================================

    @command("maib50")
    async def _mai_b50(self, event: AstrMessageEvent):
        """查询舞萌 DX Best 50 成绩分表。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in self._route_b50(event, "maimai"):
            yield r

    @command("ap50")
    async def _ap50(self, event: AstrMessageEvent):
        """查询落雪舞萌全完美成绩分表，可指定好友码。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in self._route_b50(event, "maimai", ap_only=True):
            yield r

    @command("maiminfo")
    async def _mai_minfo(self, event: AstrMessageEvent):
        """查询舞萌 DX 单曲个人游玩成绩。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in self._route_minfo(event, "maimai"):
            yield r

    @command("maiginfo")
    async def _mai_ginfo(self, event: AstrMessageEvent):
        """查询舞萌 DX 单曲谱面全服统计详情。"""
        if self.rt.is_group_disabled(event):
            return
        if err := self._ready_error("maimai"):
            yield self._message(err)
            return
        async for r in mai_ginfo_handler(
            event, self.rt.api, self.rt.music_data, **self._card_options("maimai")
        ):
            yield r

    @command("mailine")
    async def _mai_scoreline(self, event: AstrMessageEvent):
        """计算舞萌 DX 歌曲达成率容错分数线。"""
        if self.rt.is_group_disabled(event):
            return
        if err := self._ready_error("maimai"):
            yield self._message(err)
            return
        async for r in mai_score_line_handler(event, self.rt.music_data, cover_cache=getattr(self.rt, "mai_covers", None)):
            yield r

    # ================================================================
    # CHUNITHM 专属命令
    # ================================================================

    @command("chub30", alias={"b30"})
    async def _chu_b30(self, event: AstrMessageEvent):
        """查询中二节奏 Best 30 成绩分表。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in self._route_b50(event, "chunithm"):
            yield r

    @command("o30", alias={"chuo30", "中二o30"})
    async def _chu_o30(self, event: AstrMessageEvent):
        """查询中二节奏不分新旧版本的全曲最佳 30 谱面。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in self._route_b50(event, "chunithm", chu_o30=True):
            yield r

    @command("ra表", alias={"rating表", "定数分数表", "mairatable"})
    async def _mai_rating_table(self, event: AstrMessageEvent):
        """查询舞萌 DX定数与评级对应的单曲 Rating。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.rating_table_handler(event, self.rt, game="maimai"):
            yield result

    @command("推分规划", alias={"规划推分", "推分路线", "maiplan"})
    async def _mai_plan(self, event: AstrMessageEvent):
        """按目标 Rating 规划舞萌 DX 推分路线。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.rating_plan_handler(event, self.rt, game="maimai"):
            yield result

    @command("中二ra表", alias={"中二rating表", "中二定数分数表", "churatable"})
    async def _chu_rating_table(self, event: AstrMessageEvent):
        """查询中二节奏定数与评级对应的单曲 Rating。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.rating_table_handler(event, self.rt, game="chunithm"):
            yield result

    @command("中二推分规划", alias={"中二规划推分", "中二推分路线", "chuplan"})
    async def _chu_plan(self, event: AstrMessageEvent):
        """按目标 Rating 规划中二节奏 O30 或 B50 推分路线。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.rating_plan_handler(event, self.rt, game="chunithm"):
            yield result

    @command("对比", alias={"pk", "maipk", "舞萌对比"})
    async def _mai_player_compare(self, event: AstrMessageEvent):
        """对比舞萌共同谱面胜负。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.player_compare_handler(event, self.rt, game="maimai"):
            yield result

    @command("清牌路线", alias={"牌子路线", "攻坚路线", "plateroadmap"})
    async def _mai_plate_roadmap(self, event: AstrMessageEvent):
        """规划舞萌清牌顺序。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.plate_roadmap_handler(event, self.rt, game="maimai"):
            yield result

    @command("b50分析", alias={"成分分析", "底分体检", "maianalyze"})
    async def _mai_best_analysis(self, event: AstrMessageEvent):
        """分析舞萌 B35 与 B15。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.best_analysis_handler(event, self.rt, game="maimai"):
            yield result

    @command("中二对比", alias={"chupk", "中二pk"})
    async def _chu_player_compare(self, event: AstrMessageEvent):
        """对比中二共同谱面胜负。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.player_compare_handler(event, self.rt, game="chunithm"):
            yield result

    @command("中二清牌路线", alias={"中二称号路线", "中二攻坚路线", "churoadmap"})
    async def _chu_plate_roadmap(self, event: AstrMessageEvent):
        """规划中二称号攻略顺序。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.plate_roadmap_handler(event, self.rt, game="chunithm"):
            yield result

    @command("o30分析", alias={"中二分析", "中二体检", "chuanalyze"})
    async def _chu_best_analysis(self, event: AstrMessageEvent):
        """分析中二 O30 或 B50。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.best_analysis_handler(event, self.rt, game="chunithm"):
            yield result

    @command("chuop", alias={"中二op", "中二OP", "op分析", "overpower"})
    async def _chu_op(self, event: AstrMessageEvent):
        """统计中二节奏 Over Power 并列出补分谱面。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.chu_op_handler(event, self.rt):
            yield result

    @command("个人分析", alias={"玩家画像", "舞萌画像", "maiprofile"})
    async def _mai_profile(self, event: AstrMessageEvent):
        """生成舞萌 DX 玩家画像。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.player_profile_handler(event, self.rt, game="maimai"):
            yield result

    @command("中二个人分析", alias={"中二画像", "中二玩家画像", "chuprofile"})
    async def _chu_profile(self, event: AstrMessageEvent):
        """生成中二节奏玩家画像。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.player_profile_handler(event, self.rt, game="chunithm"):
            yield result

    @command("churise", alias={"中二推分"})
    async def _chu_rise(self, event: AstrMessageEvent):
        """按等级查看中二节奏推分建议。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.chu_rise_score_handler(event, self.rt):
            yield result

    @command("chub50", alias={"中二b50"})
    async def _chu_b50(self, event: AstrMessageEvent):
        """查询中二节奏 Best 30 和 New 20 分表。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in self._route_b50(event, "chunithm", chu_b50=True):
            yield r

    @command("查称号", alias={"tsearch"})
    async def _mai_trophies(self, event: AstrMessageEvent):
        """按关键词和页码查舞萌称号及解锁条件。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in extra.collection_handler(event, self.rt, trophies=True):
            yield r

    @command("中二查称号")
    async def _chu_trophies(self, event: AstrMessageEvent):
        """按关键词和页码查中二称号及解锁条件。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in extra.collection_handler(event, self.rt, game="chunithm", trophies=True):
            yield r

    @command("头像列表")
    async def _icons(self, event: AstrMessageEvent):
        """浏览舞萌头像，可加 chu 查询中二角色。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in extra.collection_handler(event, self.rt):
            yield r

    @command("中二头像列表")
    async def _characters(self, event: AstrMessageEvent):
        """按关键词和页码查中二角色。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in extra.collection_handler(event, self.rt, game="chunithm"):
            yield r

    @command("拟合定数查歌")
    async def _fit_ds(self, event: AstrMessageEvent):
        """按水鱼拟合定数范围查询舞萌谱面。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in extra.fit_ds_handler(event, self.rt):
            yield r

    @command("chuminfo", alias={"中二minfo"})
    async def _chu_minfo(self, event: AstrMessageEvent):
        """查询中二节奏单曲个人游玩成绩。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in self._route_minfo(event, "chunithm"):
            yield r

    @command("chusearch", alias={"中二查歌"})
    async def _chu_search(self, event: AstrMessageEvent):
        """按曲名关键词搜索中二节奏歌曲。"""
        if self.rt.is_group_disabled(event):
            return
        if err := self._ready_error("chunithm"):
            yield self._message(err)
            return
        async for r in chu_search_handler(event, self.rt.chu_data, **self._card_options("chunithm")):
            yield r

    @command("chuid", alias={"中二id"})
    async def _chu_id(self, event: AstrMessageEvent):
        """按歌曲 ID 查询中二节奏歌曲详情。"""
        if self.rt.is_group_disabled(event):
            return
        if err := self._ready_error("chunithm"):
            yield self._message(err)
            return
        async for r in chu_id_handler(event, self.rt.chu_data, **self._card_options("chunithm")):
            yield r

    @command("chuline", alias={"中二分数线"})
    async def _chu_scoreline(self, event: AstrMessageEvent):
        """计算中二节奏目标分数容错分数线。"""
        if self.rt.is_group_disabled(event):
            return
        if err := self._ready_error("chunithm"):
            yield self._message(err)
            return
        async for r in chu_score_line_handler(event, self.rt.chu_data, cover_cache=getattr(self.rt, "chu_covers", None)):
            yield r

    @command("chubase", alias={"中二定数查歌"})
    async def _chu_base(self, event: AstrMessageEvent):
        """按定数或范围搜索中二节奏谱面。"""
        if self.rt.is_group_disabled(event):
            return
        if err := self._ready_error("chunithm"):
            yield self._message(err)
            return
        async for r in chu_search_base_handler(event, self.rt.chu_data):
            yield r

    @command("chubpm", alias={"中二bpm查歌"})
    async def _chu_bpm(self, event: AstrMessageEvent):
        """按 BPM 或范围搜索中二节奏歌曲。"""
        if self.rt.is_group_disabled(event):
            return
        if err := self._ready_error("chunithm"):
            yield self._message(err)
            return
        async for r in chu_search_bpm_handler(event, self.rt.chu_data):
            yield r

    @command("chuartist", alias={"中二曲师查歌"})
    async def _chu_artist(self, event: AstrMessageEvent):
        """按曲师名称搜索中二节奏歌曲。"""
        if self.rt.is_group_disabled(event):
            return
        if err := self._ready_error("chunithm"):
            yield self._message(err)
            return
        async for r in chu_search_artist_handler(event, self.rt.chu_data):
            yield r

    @command("chucharter", alias={"中二谱师查歌"})
    async def _chu_charter(self, event: AstrMessageEvent):
        """按谱师名称搜索中二节奏谱面。"""
        if self.rt.is_group_disabled(event):
            return
        if err := self._ready_error("chunithm"):
            yield self._message(err)
            return
        async for r in chu_search_charter_handler(event, self.rt.chu_data):
            yield r

    # ================================================================
    # 舞萌无前缀命令
    # ================================================================

    @command("b50")
    async def _b50(self, event: AstrMessageEvent):
        """查询舞萌 DX Best 50 分表。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in self._route_b50(event, "maimai"):
            yield r

    @command("minfo")
    async def _minfo(self, event: AstrMessageEvent):
        """查询舞萌 DX 单曲个人成绩。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in self._route_minfo(event, "maimai"):
            yield r

    @command("ginfo")
    async def _ginfo(self, event: AstrMessageEvent):
        """查询舞萌 DX 单曲谱面全服统计详情。"""
        if self.rt.is_group_disabled(event):
            return
        if err := self._ready_error("maimai"):
            yield self._message(err)
            return
        async for r in mai_ginfo_handler(
            event, self.rt.api, self.rt.music_data, **self._card_options("maimai")
        ):
            yield r

    @command("分数线")
    async def _scoreline(self, event: AstrMessageEvent):
        """计算舞萌 DX 达成率/分数容错线。"""
        if self.rt.is_group_disabled(event):
            return
        game = "maimai"
        if err := self._ready_error(game):
            yield self._message(err)
            return
        async for r in mai_score_line_handler(event, self.rt.music_data, cover_cache=getattr(self.rt, "mai_covers", None)):
            yield r

    @command("查歌")
    async def _search(self, event: AstrMessageEvent):
        """按曲名关键词搜索舞萌 DX 歌曲。"""
        if self.rt.is_group_disabled(event):
            return
        game = "maimai"
        if err := self._ready_error(game):
            yield self._message(err)
            return
        async for r in mai_search_music_handler(event, self.rt.music_data, **self._card_options(game)):
            yield r

    @command("id")
    async def _query_id(self, event: AstrMessageEvent):
        """按歌曲 ID 查询舞萌 DX 歌曲详情。"""
        if self.rt.is_group_disabled(event):
            return
        game = "maimai"
        if err := self._ready_error(game):
            yield self._message(err)
            return
        async for r in mai_query_by_id_handler(event, self.rt.music_data, **self._card_options(game)):
            yield r

    @command("ranking", alias={"查看排名", "查看排行"})
    async def _ranking(self, event: AstrMessageEvent):
        """查看水鱼查分器舞萌 Rating 排行榜。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in mai_ranking_handler(event, self.rt.api):
            yield r

    @command("myranking", alias={"我的排名"})
    async def _my_ranking(self, event: AstrMessageEvent):
        """查看个人在水鱼查分器的 Rating 排名。"""
        if self.rt.is_group_disabled(event):
            return
        creds = await self.rt.resolve_credentials(event)
        if not creds.has_divingfish:
            yield self._message(self._BIND_HINT)
            return
        async for r in mai_my_ranking_handler(event, self.rt.api, qq=creds.qq, token=creds.df_token):
            yield r

    # --- 搜索（mai 前缀） ---

    @command("maisearch")
    async def _mai_search(self, event: AstrMessageEvent):
        """按曲名关键词搜索舞萌 DX 歌曲。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in mai_search_music_handler(event, self.rt.music_data, **self._card_options("maimai")):
            yield r

    @command("maibase")
    async def _mai_base(self, event: AstrMessageEvent):
        """按定数或定数范围搜索舞萌 DX 歌曲。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in mai_search_base_handler(event, self.rt.music_data):
            yield r

    @command("maibpm")
    async def _mai_bpm(self, event: AstrMessageEvent):
        """按 BPM 或 BPM 范围搜索舞萌 DX 歌曲。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in mai_search_bpm_handler(event, self.rt.music_data):
            yield r

    @command("maiartist")
    async def _mai_artist(self, event: AstrMessageEvent):
        """按曲师名称搜索舞萌 DX 歌曲。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in mai_search_artist_handler(event, self.rt.music_data):
            yield r

    @command("maicharter")
    async def _mai_charter(self, event: AstrMessageEvent):
        """按谱师名称搜索舞萌 DX 谱面。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in mai_search_charter_handler(event, self.rt.music_data):
            yield r

    @command("maiid")
    async def _mai_id(self, event: AstrMessageEvent):
        """按歌曲 ID 查询舞萌 DX 谱面详情。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in mai_query_by_id_handler(event, self.rt.music_data, **self._card_options("maimai")):
            yield r

    # --- 猜歌 ---

    @command("maiguess")
    async def _mai_guess(self, event: AstrMessageEvent):
        """开始一局舞萌 DX 文字提示猜歌游戏。"""
        if self.rt.is_group_disabled(event) or not self.rt.is_guess_enabled(event):
            return
        async for r in mai_guess_music_handler(event, self.rt.music_data):
            yield r

    @command("maiguesspic")
    async def _mai_guess_pic(self, event: AstrMessageEvent):
        """开始一局舞萌 DX 曲绘局部猜歌游戏。"""
        if self.rt.is_group_disabled(event) or not self.rt.is_guess_enabled(event):
            return
        async for r in mai_guess_pic_handler(event, self.rt.music_data):
            yield r

    @command("maiguessreset")
    async def _mai_guess_reset(self, event: AstrMessageEvent):
        """强制结束当前群聊的猜歌对局。"""
        async for r in mai_reset_guess_handler(event, self.rt.music_data):
            yield r

    @command("maiguesstoggle")
    async def _mai_guess_toggle(self, event: AstrMessageEvent):
        """管理员开启或关闭当前群的猜歌功能。"""
        async for r in self.admin.toggle_guess(event):
            yield r

    @command("定数历史", alias={"maids"})
    async def _mai_history(self, event: AstrMessageEvent):
        """查看舞萌歌曲历代定数与日服变化。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.ds_history_handler(event, self.rt):
            yield result

    @command("中二定数历史", alias={"chuds"})
    async def _chu_history(self, event: AstrMessageEvent):
        """查看中二歌曲历代定数与日服变化。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.ds_history_handler(event, self.rt, game="chunithm"):
            yield result

    @command("更新定数历史")
    async def _refresh_history(self, event: AstrMessageEvent):
        """管理员更新舞萌与中二定数历史。"""
        async for result in extra.refresh_ds_history_handler(event, self.rt):
            yield result

    # --- 牌桌 ---

    @command("maitable", alias={"舞萌定数表"})
    async def _mai_table(self, event: AstrMessageEvent):
        """查看舞萌 DX 指定等级定数表。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in mai_rating_table_handler(event, self.rt.music_data, self.rt.mai_covers, rt=self.rt):
            yield r

    @command("mairise")
    async def _mai_rise(self, event: AstrMessageEvent):
        """根据个人成绩生成舞萌 DX 推分建议。"""
        if self.rt.is_group_disabled(event):
            return
        prober = self.rt.get_prober(event, "maimai")
        creds = await self.rt.resolve_credentials(event)
        if not creds.has_any:
            yield self._message(self._BIND_HINT)
            return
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

    # --- 别名 ---

    @command("aliasupdate", alias={"更新别名库"})
    async def _update_alias(self, event: AstrMessageEvent):
        """管理员手动刷新本地歌曲别名库。"""
        if not self.rt.is_admin(event):
            yield self._message("需要管理员权限。")
            return
        async for r in update_alias_handler(event, self.rt.music_data):
            yield r

    @command("aliasadd", alias={"添加别名", "增加别名", "增添别名", "添加别称"})
    async def _add_alias(self, event: AstrMessageEvent):
        """为舞萌 DX 歌曲提交新的公共别名投票。"""
        async for r in self._run_mai_alias_cmd(
            event, alias_apply_handler, api=self.rt.api, data_mgr=self.rt.music_data,
            uuid=self.config.get("alias_push_uuid", ""),
        ):
            yield r

    @command("aliaslocal", alias={"添加本地别名", "添加本地别称"})
    async def _add_local_alias(self, event: AstrMessageEvent):
        """添加仅在本插件本地生效的歌曲别名。"""
        async for r in self._run_mai_alias_cmd(
            event, alias_local_apply_handler, data_mgr=self.rt.music_data,
        ):
            yield r

    @command("aliasvote", alias={"同意别名", "同意别称"})
    async def _agree_alias(self, event: AstrMessageEvent):
        """投票同意待审核的歌曲别名申请。"""
        async for r in self._run_mai_alias_cmd(
            event, alias_agree_handler, api=self.rt.api,
        ):
            yield r

    @command("aliasstatus", alias={"当前投票", "当前别名投票", "当前别称投票"})
    async def _alias_status(self, event: AstrMessageEvent):
        """查看当前正在进行投票的歌曲别名。"""
        async for r in self._run_mai_alias_cmd(
            event, alias_status_handler, api=self.rt.api,
        ):
            yield r

    @command("aliastoggle", alias={"开启别名推送", "关闭别名推送"})
    async def _toggle_alias_push(self, event: AstrMessageEvent):
        """管理员开启或关闭当前群的别名变更推送。"""
        async for r in alias_push_handler(event, self.rt.group_store):
            yield r

    @command("b40", alias={"maib40"})
    async def _extra_b40(self, event: AstrMessageEvent):
        """按旧版系数查询舞萌四十首最佳成绩。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.mai_b40_handler(event, self.rt):
            yield result

    @command("r50", alias={"recent", "最近50"})
    async def _extra_r50(self, event: AstrMessageEvent):
        """查询落雪最近五十次游玩。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.recent_50_handler(event, self.rt):
            yield result

    @command("歌50", alias={"song50"})
    async def _extra_song50(self, event: AstrMessageEvent):
        """用单曲成绩模拟五十首成绩。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.song_50_handler(event, self.rt):
            yield result

    @command("随心配", alias={"cb50"})
    async def _extra_custom_best(self, event: AstrMessageEvent):
        """按组合条件生成最佳成绩图。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.custom_best_handler(event, self.rt):
            yield result

    @command("scorelist", alias={"分数列表"})
    async def _extra_scorelist(self, event: AstrMessageEvent):
        """分页查看条件成绩列表。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.score_list_handler(event, self.rt):
            yield result

    @command("cscorelist")
    async def _extra_cscorelist(self, event: AstrMessageEvent):
        """分页查看中二成绩列表。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.score_list_handler(event, self.rt, game="chunithm"):
            yield result

    @command("查牌子")
    async def _plate_info(self, event: AstrMessageEvent):
        """按名称或 ID 查牌子。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.plate_info_handler(event, self.rt):
            yield result

    @command("牌子列表")
    async def _mai_plates(self, event: AstrMessageEvent):
        """浏览舞萌牌子。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.plate_info_handler(event, self.rt, game="maimai"):
            yield result

    @command("中二牌子列表")
    async def _chu_plates(self, event: AstrMessageEvent):
        """浏览中二牌子。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.plate_info_handler(event, self.rt, game="chunithm"):
            yield result

    @command("中二完成表")
    async def _chu_complete(self, event: AstrMessageEvent):
        """查看中二完成表。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.completion_table_handler(event, self.rt, game="chunithm"):
            yield result

    @command("中二未完成表")
    async def _chu_unfinished(self, event: AstrMessageEvent):
        """查看中二未完成谱面。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.completion_table_handler(event, self.rt, game="chunithm", unfinished=True):
            yield result

    @command("中二牌子完成表", alias={"中二称号完成表"})
    async def _chu_trophy(self, event: AstrMessageEvent):
        """查看中二版本或等级称号进度。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.completion_table_handler(event, self.rt, game="chunithm"):
            yield result

    @command("完成表")
    async def _extra_completed(self, event: AstrMessageEvent):
        """查看条件完成表。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.completion_table_handler(event, self.rt):
            yield result

    @command("未完成表")
    async def _extra_unfinished(self, event: AstrMessageEvent):
        """查看未完成谱面。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.completion_table_handler(event, self.rt, unfinished=True):
            yield result

    @command("中二进度表", alias={"cprogress"})
    async def _extra_chu_progress(self, event: AstrMessageEvent):
        """查看中二条件进度。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.completion_table_handler(event, self.rt, game="chunithm"):
            yield result

    @command("中二定数表", alias={"chutable"})
    async def _extra_chu_table(self, event: AstrMessageEvent):
        """查看中二定数表。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.chu_ds_table_handler(event, self.rt):
            yield result

    @command("trend", alias={"底分趋势"})
    async def _extra_trend(self, event: AstrMessageEvent):
        """查看落雪底分变化。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.rating_trend_handler(event, self.rt):
            yield result

    @command("sjcj", alias={"随机成绩"})
    async def _extra_sjcj(self, event: AstrMessageEvent):
        """随机抽取舞萌成绩。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.random_score_handler(event, self.rt):
            yield result

    @command("段位表", alias={"dan"})
    async def _extra_dan(self, event: AstrMessageEvent):
        """查看舞萌段位规则和课题曲。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.dan_course_handler(event, self.rt):
            yield result

    @command("随机段位", alias={"randomdan"})
    async def _extra_random_dan(self, event: AstrMessageEvent):
        """随机生成四曲段位挑战。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.random_dan_handler(event, self.rt):
            yield result

    @command("maijacket", alias={"获取封面", "封面", "chujacket", "中二封面"})
    async def _extra_maijacket(self, event: AstrMessageEvent):
        """查看舞萌或中二高清封面和谱师。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.mai_jacket_handler(event, self.rt):
            yield result

    @command("maiping", alias={"服务器状态", "ping查分器"})
    async def _extra_maiping(self, event: AstrMessageEvent):
        """检测水鱼、落雪与本地曲库模块运行状态。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.server_status_handler(event, self.rt):
            yield result

    @command("正则查歌", alias={"regexsearch"})
    async def _extra_regex_search(self, event: AstrMessageEvent):
        """用正则表达式查歌。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.search_handler(event, self.rt, kind="regex"):
            yield result

    @command("版本查歌", alias={"versearch"})
    async def _extra_version_search(self, event: AstrMessageEvent):
        """按版本查歌。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.search_handler(event, self.rt, kind="version"):
            yield result

    @command("条件搜索", alias={"filtersearch", "搜索"})
    async def _extra_filter_search(self, event: AstrMessageEvent):
        """按组合条件查歌。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in extra.search_handler(event, self.rt):
            yield result

    @command("roll", alias={"帮我选"})
    async def _extra_roll(self, event: AstrMessageEvent):
        """掷骰子或随机选择选项。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in fun.roll_handler(event):
            yield result

    @command("秋什么", alias={"chuwhat"})
    async def _extra_chu_what(self, event: AstrMessageEvent):
        """随机推荐一首中二乐曲。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in fun.chu_what_handler(event, self.rt.chu_data):
            yield result

    @command("设置查分器", alias={"setprober", "舞萌数据源", "中二数据源"})
    async def _extra_set_prober(self, event: AstrMessageEvent):
        """设置个人查分器偏好。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in self.account.set_prober(event, "maimai"):
            yield result

    @command("mailetter", alias={"舞萌开字母", "开字母游戏"})
    async def _mailetter(self, event: AstrMessageEvent):
        """按条件开始群聊开字母游戏。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in self.nlp.letter.start(event):
            yield result

    @command("openletter", alias={"开字母"})
    async def _openletter(self, event: AstrMessageEvent):
        """揭露一个字符。"""
        if self.rt.is_group_disabled(event):
            return
        parts = event.get_message_str().split(maxsplit=1)
        arg = parts[1] if len(parts) > 1 else ""
        async for result in self.nlp.letter.play(event, "letter", arg):
            yield result

    @command("opensong", alias={"开歌"})
    async def _opensong(self, event: AstrMessageEvent):
        """按序号猜曲名、别名或编号。"""
        if self.rt.is_group_disabled(event):
            return
        parts = event.get_message_str().split(maxsplit=1)
        arg = parts[1] if len(parts) > 1 else ""
        async for result in self.nlp.letter.play(event, "song", arg):
            yield result

    @command("letterstop", alias={"不玩了", "结束开字母", "退出开字母"})
    async def _letterstop(self, event: AstrMessageEvent):
        """结束开字母并公布答案。"""
        if self.rt.is_group_disabled(event):
            return
        async for result in self.nlp.letter.play(event, "stop"):
            yield result

    # --- 同步数据 ---

    @command("syncdata", alias={"同步数据"})
    async def _sync_data(self, event: AstrMessageEvent):
        """通过街机二维码同步成绩至水鱼或落雪查分器。"""
        async for r in self.sync.start(event):
            yield r

    # --- 全局消息监听（pending + 自然语言路由） ---

    @event_message_type(EventMessageType.ALL)
    async def _on_message(self, event: AstrMessageEvent):
        if self.rt.is_group_disabled(event) or is_self_message(event):
            return

        handled = False
        async for r in self.account.try_pending(event):
            handled = True
            yield r
        if handled:
            return

        async for r in self.sync.try_pending(event):
            handled = True
            yield r
        if handled:
            return

        async for r in self.nlp.handle(event):
            yield r
