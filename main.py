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
from .commands.chu_score import chu_b30_handler, chu_id_handler, chu_minfo_handler, chu_search_handler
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
from .commands.mai_table import mai_rating_table_handler, mai_rise_score_handler
from .commands.nlp import NlpService
from .commands.sync import SyncService
from .core.context import BIND_HINT, PluginRuntime
from .core.event import is_self_message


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

        self.account = AccountService(self.rt.user_store, self.rt.group_store, self.config, self.rt.lxns)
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

    async def _route_b50(self, event: AstrMessageEvent, game: str):
        creds = await self.rt.resolve_credentials(event)
        prober = self.rt.get_prober(event, "maimai") if game == "maimai" else "lxns"
        logger.info(
            f"[B50] game={game}, prober={prober}, qq={creds.qq}, "
            f"has_lxns_token={bool(creds.lxns_token)}, has_df_token={bool(creds.df_token)}"
        )
        if not creds.has_any:
            yield self._message(self._BIND_HINT)
            return
        if err := self._ready_error(game):
            yield self._message(err)
            return
        if game == "chunithm":
            async for r in chu_b30_handler(
                event, self.rt.lxns, self.rt.chu_data,
                qq=creds.qq, lxns_token=creds.lxns_token, cover_cache=self.rt.chu_covers,
            ):
                yield r
        elif prober == "lxns":
            async for r in lxns_mai_b50_handler(
                event, self.rt.lxns, qq=creds.qq, music_data=self.rt.music_data,
                lxns_token=creds.lxns_token, cover_cache=self.rt.mai_covers,
            ):
                yield r
        else:
            async for r in mai_b50_handler(
                event, self.rt.api, self.rt.music_data,
                qq=creds.qq, token=creds.df_token, cover_cache=self.rt.mai_covers,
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
        if game == "chunithm":
            async for r in chu_minfo_handler(
                event, self.rt.lxns, self.rt.chu_data, qq=creds.qq, lxns_token=creds.lxns_token
            ):
                yield r
        elif prober == "lxns":
            async for r in lxns_mai_minfo_handler(
                event, self.rt.lxns, qq=creds.qq, music_data=self.rt.music_data, lxns_token=creds.lxns_token
            ):
                yield r
        else:
            async for r in mai_minfo_handler(
                event, self.rt.api, self.rt.music_data, qq=creds.qq, token=creds.df_token
            ):
                yield r

    async def _run_mai_alias_cmd(self, event: AstrMessageEvent, handler, **kwargs):
        if self.rt.is_group_disabled(event):
            return
        if self.rt.resolve_game(event) != "maimai":
            yield self._message("CHUNITHM 别名功能暂未实现。")
            return
        async for r in handler(event, **kwargs):
            yield r

    # ================================================================
    # 账号 / 管理 / 帮助
    # ================================================================

    @command("更改游戏", alias={"game", "切换游戏"})
    async def _switch_game(self, event: AstrMessageEvent):
        """切换个人或群默认查询游戏（舞萌/中二）。"""
        async for r in self.admin.switch_game(event):
            yield r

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

    @command("account", alias={"绑定账号", "账号状态", "我的绑定"})
    async def _account_status(self, event: AstrMessageEvent):
        """查看当前账号的绑定状态与指引。"""
        async for r in self.account.account_status(event):
            yield r

    @command("help", alias={"帮助"})
    async def _help(self, event: AstrMessageEvent):
        """查看插件完整指令帮助图与文本菜单。"""
        if self.rt.is_group_disabled(event):
            return
        current_game = self.rt.resolve_game(event)
        gid = self.rt.group_id(event)
        group_game = self.rt.group_store.get_group_game_mode(gid) if gid else None
        async for r in help_handler(event, current_game, group_game):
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
        async for r in mai_ginfo_handler(event, self.rt.api, self.rt.music_data):
            yield r

    @command("mailine")
    async def _mai_scoreline(self, event: AstrMessageEvent):
        """计算舞萌 DX 歌曲达成率容错分数线。"""
        if self.rt.is_group_disabled(event):
            return
        if err := self._ready_error("maimai"):
            yield self._message(err)
            return
        async for r in mai_score_line_handler(event, self.rt.music_data):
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

    @command("chuminfo")
    async def _chu_minfo(self, event: AstrMessageEvent):
        """查询中二节奏单曲个人游玩成绩。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in self._route_minfo(event, "chunithm"):
            yield r

    @command("chusearch")
    async def _chu_search(self, event: AstrMessageEvent):
        """按曲名关键词搜索中二节奏歌曲。"""
        if self.rt.is_group_disabled(event):
            return
        if err := self._ready_error("chunithm"):
            yield self._message(err)
            return
        async for r in chu_search_handler(event, self.rt.chu_data):
            yield r

    @command("chuid")
    async def _chu_id(self, event: AstrMessageEvent):
        """按歌曲 ID 查询中二节奏歌曲详情。"""
        if self.rt.is_group_disabled(event):
            return
        if err := self._ready_error("chunithm"):
            yield self._message(err)
            return
        async for r in chu_id_handler(event, self.rt.chu_data):
            yield r

    # ================================================================
    # 无前缀通用路由命令
    # ================================================================

    @command("b50")
    async def _b50(self, event: AstrMessageEvent):
        """查询当前默认游戏的 Best 分表（舞萌 B50 / 中二 B30）。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in self._route_b50(event, self.rt.resolve_game(event)):
            yield r

    @command("minfo")
    async def _minfo(self, event: AstrMessageEvent):
        """查询当前默认游戏的单曲个人成绩。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in self._route_minfo(event, self.rt.resolve_game(event)):
            yield r

    @command("ginfo")
    async def _ginfo(self, event: AstrMessageEvent):
        """查询舞萌 DX 单曲谱面全服统计详情。"""
        if self.rt.is_group_disabled(event):
            return
        if self.rt.resolve_game(event) == "chunithm":
            yield self._message("CHUNITHM 暂不支持 ginfo。")
            return
        if err := self._ready_error("maimai"):
            yield self._message(err)
            return
        async for r in mai_ginfo_handler(event, self.rt.api, self.rt.music_data):
            yield r

    @command("分数线")
    async def _scoreline(self, event: AstrMessageEvent):
        """计算舞萌 DX 达成率容错分数线。"""
        if self.rt.is_group_disabled(event):
            return
        if self.rt.resolve_game(event) == "chunithm":
            yield self._message("CHUNITHM 暂不支持分数线。")
            return
        if err := self._ready_error("maimai"):
            yield self._message(err)
            return
        async for r in mai_score_line_handler(event, self.rt.music_data):
            yield r

    @command("查歌")
    async def _search(self, event: AstrMessageEvent):
        """按曲名关键词搜索当前默认游戏的歌曲。"""
        if self.rt.is_group_disabled(event):
            return
        game = self.rt.resolve_game(event)
        if err := self._ready_error(game):
            yield self._message(err)
            return
        handler = chu_search_handler if game == "chunithm" else mai_search_music_handler
        data_mgr = self.rt.chu_data if game == "chunithm" else self.rt.music_data
        async for r in handler(event, data_mgr):
            yield r

    @command("id")
    async def _query_id(self, event: AstrMessageEvent):
        """按歌曲 ID 查询当前默认游戏的歌曲详情。"""
        if self.rt.is_group_disabled(event):
            return
        game = self.rt.resolve_game(event)
        if err := self._ready_error(game):
            yield self._message(err)
            return
        handler = chu_id_handler if game == "chunithm" else mai_query_by_id_handler
        data_mgr = self.rt.chu_data if game == "chunithm" else self.rt.music_data
        async for r in handler(event, data_mgr):
            yield r

    @command("ranking", alias={"查看排名", "查看排行"})
    async def _ranking(self, event: AstrMessageEvent):
        """查看水鱼查分器舞萌 Rating 排行榜。"""
        if self.rt.is_group_disabled(event):
            return
        if self.rt.resolve_game(event) == "maimai":
            async for r in mai_ranking_handler(event, self.rt.api):
                yield r
        else:
            yield self._message("CHUNITHM 暂无全局排行榜，请使用 `chub30` 查看个人 Rating 构成。")

    @command("myranking", alias={"我的排名"})
    async def _my_ranking(self, event: AstrMessageEvent):
        """查看个人在水鱼查分器的 Rating 排名。"""
        if self.rt.is_group_disabled(event):
            return
        qq = self.rt.get_qq(event)
        if qq is None:
            yield self._message("⚠️ 未绑定 QQ 号，请先执行 `绑定QQ <你的QQ号>` 绑定。")
            return
        if self.rt.resolve_game(event) == "maimai":
            async for r in mai_my_ranking_handler(event, self.rt.api, qq=qq):
                yield r
        else:
            yield self._message("CHUNITHM 暂无全局排行榜，请使用 `chub30` 查看个人 Rating 构成。")

    # --- 搜索（mai 前缀） ---

    @command("maisearch")
    async def _mai_search(self, event: AstrMessageEvent):
        """按曲名关键词搜索舞萌 DX 歌曲。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in mai_search_music_handler(event, self.rt.music_data):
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
        async for r in mai_query_by_id_handler(event, self.rt.music_data):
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

    # --- 牌桌 ---

    @command("maitable")
    async def _mai_table(self, event: AstrMessageEvent):
        """查看舞萌 DX 指定等级定数表。"""
        if self.rt.is_group_disabled(event):
            return
        async for r in mai_rating_table_handler(event, self.rt.music_data):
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
        if self.rt.resolve_game(event) == "maimai":
            async for r in update_alias_handler(event, self.rt.music_data):
                yield r
        else:
            yield self._message("CHUNITHM 别名功能暂未实现。")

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
