"""插件运行时上下文：聚合子系统、配置、凭据解析与生命周期管理。"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, ClassVar

from .errors import TokenError
from .event import extract_at_qq, group_id, user_key
from .logging import get_logger
from .storage import ArcadeStore, GroupConfigStore, UserStore

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent

logger = get_logger(__name__)

BIND_HINT = (
    "⚠️ 还没有绑定任何查询方式，请先执行下面任一命令：\n"
    "• `绑定QQ <你的QQ号>` — 按 QQ 号查分（最简单）\n"
    "• `绑定水鱼` — 绑定水鱼 Import-Token，无需 QQ 即可查分\n"
    "• `绑定落雪` — 授权落雪查分器\n"
    "发送 `绑定账号` 可随时查看当前绑定状态与解绑命令。"
)


@dataclass(slots=True)
class UserCredentials:
    qq: int | None
    df_token: str
    lxns_token: str

    @property
    def has_any(self) -> bool:
        return self.qq is not None or bool(self.df_token) or bool(self.lxns_token)

    @property
    def has_divingfish(self) -> bool:
        return self.qq is not None or bool(self.df_token)


class PluginRuntime:
    """插件级单一运行时上下文，消除 main.py 与各 service 之间零散的回调胶水。"""

    _build_services: ClassVar[Callable]
    _qr_factory: ClassVar[Callable]

    @classmethod
    def configure_factories(cls, build_services: Callable, qr_factory: Callable) -> None:
        """由包入口注入工厂，业务依赖随运行时实例创建。"""
        cls._build_services = staticmethod(build_services)
        cls._qr_factory = staticmethod(qr_factory)

    def __init__(self, context: Any, config: dict | None, data_dir: Path) -> None:
        self.context = context
        self.config: dict = config if isinstance(config, dict) else {}
        self.data_dir = Path(data_dir)

        self.bot_name: str = self.config.get("bot_name", "mai-bot")
        self.enable_reply: bool = bool(self.config.get("enable_reply", True))
        self.timeout: int = self._int_config("request_timeout_seconds", 30)
        self.http_proxy: str = self.config.get("http_proxy", "") or ""

        self.user_store = UserStore(self.data_dir)
        self.group_store = GroupConfigStore(self.data_dir)
        self.arcade_store = ArcadeStore(self.data_dir)
        self._build_services(self)

        self.music_data_ready = False
        self.chu_data_ready = False
        self.qr_sync: Any = None
        self._refresh_locks: dict[str, asyncio.Lock] = {}

        self.admin_ids: list[str] = []
        try:
            bot_config = context.get_config()
            self.admin_ids = [str(a) for a in bot_config.get("admins_id", [])]
        except Exception:
            pass

    def _int_config(self, key: str, default: int) -> int:
        try:
            return int(self.config.get(key, default))
        except (ValueError, TypeError):
            return default

    # --- 就绪状态 ---

    def music_ready(self) -> bool:
        return self.music_data_ready and len(self.music_data.music_list) > 0

    def chu_ready(self) -> bool:
        return self.chu_data_ready and len(self.chu_data.songs) > 0

    # --- 身份 / 权限 / 路由 ---

    @staticmethod
    def user_key(event: AstrMessageEvent) -> str:
        return user_key(event)

    @staticmethod
    def group_id(event: AstrMessageEvent) -> str:
        return group_id(event)

    def is_admin(self, event: AstrMessageEvent) -> bool:
        return str(event.get_sender_id()) in self.admin_ids

    def is_group_disabled(self, event: AstrMessageEvent) -> bool:
        gid = self.group_id(event)
        return bool(gid) and self.group_store.is_group_disabled(gid)

    def is_guess_enabled(self, event: AstrMessageEvent) -> bool:
        if not self.config.get("enable_guess_game", True):
            return False
        gid = self.group_id(event)
        return not gid or self.group_store.is_guess_enabled(gid)

    def resolve_game(self, event: AstrMessageEvent) -> str:
        """解析当前用户的查询游戏。优先级：个人设置 > 群默认 > maimai。"""
        ukey = self.user_key(event)
        personal = self.user_store.get_game_mode(ukey)
        if personal:
            return personal
        gid = self.group_id(event)
        if gid:
            return self.group_store.get_group_game_mode(gid)
        return "maimai"

    def get_prober(self, event: AstrMessageEvent, game: str) -> str:
        gid = self.group_id(event)
        pref = self.user_store.get_pref(self.user_key(event), f"prober_{game}")
        if pref in ("divingfish", "lxns"):
            return pref
        return self.group_store.get_prober(game, gid)

    def get_qq(self, event: AstrMessageEvent) -> int | None:
        """获取用户的 QQ 号：优先从 @提及 获取，其次从绑定记录获取。"""
        at_qq = extract_at_qq(event)
        if at_qq is not None:
            return at_qq
        qq = self.user_store.get_qq(self.user_key(event))
        if qq and qq.isdigit():
            return int(qq)
        return None

    def get_df_token(self, event: AstrMessageEvent) -> str:
        try:
            return self.user_store.get_divingfish_token(self.user_key(event)) or ""
        except Exception:
            return ""

    async def get_lxns_token(self, event: AstrMessageEvent) -> str:
        """获取用户的有效落雪 token：过期时加 per-user 锁刷新，有效期内直接复用。"""
        ukey = self.user_key(event)
        token = self.user_store.get_lxns_token(ukey)
        if not token:
            return ""

        expires_at = self.user_store.get_lxns_expires_at(ukey)
        if expires_at and time.time() < expires_at - 60:
            return token

        lock = self._refresh_locks.setdefault(ukey, asyncio.Lock())
        async with lock:
            token = self.user_store.get_lxns_token(ukey)
            if not token:
                return ""
            expires_at = self.user_store.get_lxns_expires_at(ukey)
            if expires_at and time.time() < expires_at - 60:
                return token

            refresh_token = self.user_store.get_lxns_refresh_token(ukey)
            client_id = self.config.get("lxns_client_id", "")
            client_secret = self.config.get("lxns_client_secret", "")
            if refresh_token and client_id and client_secret:
                try:
                    new_token, new_refresh, expires_in = await self.lxns.oauth_refresh(
                        refresh_token, client_id, client_secret
                    )
                    if token != self.user_store.get_lxns_token(ukey):
                        return self.user_store.get_lxns_token(ukey)
                    new_expires = time.time() + expires_in
                    await self.user_store.set_lxns_token(
                        ukey, new_token, new_refresh, expires_at=new_expires
                    )
                    return new_token
                except Exception as e:
                    logger.debug(f"OAuth token 刷新失败，使用现有 token: {e}")

            return token

    async def resolve_credentials(self, event: AstrMessageEvent) -> UserCredentials:
        at_qq = extract_at_qq(event)
        if at_qq is not None:
            # 显式 @他人 时不得携带调用者自己的 token，避免覆盖目标好友查询
            return UserCredentials(qq=at_qq, df_token="", lxns_token="")
        lxns_token = await self.get_lxns_token(event)
        return UserCredentials(
            qq=self.get_qq(event),
            df_token=self.get_df_token(event),
            lxns_token=lxns_token,
        )

    # --- 生命周期 ---

    async def initialize(self) -> set[str]:
        """初始化 API、曲库、QR 同步与落雪 token 校验，返回失效的 user_key 集合。"""
        token = self.config.get("mai_divingfish_token", "")
        use_yuzuchan_proxy = bool(self.config.get("use_yuzuchan_proxy", False))
        self.api.configure(token=token, use_proxy=use_yuzuchan_proxy)

        lxns_key = self.config.get("lxns_dev_key", "")
        self.lxns.configure(dev_key=lxns_key)

        mai_alias_src = self.config.get("mai_alias_source", "yuzuchan")
        self.music_data.configure_alias(source=mai_alias_src, lxns=self.lxns)

        await asyncio.gather(*(asyncio.to_thread(self.ds_history.load, g) for g in ("maimai", "chunithm")))
        mai_task = self.music_data.load_all()
        chu_task = self.chu_data.load_all()
        mai_res, chu_res = await asyncio.gather(mai_task, chu_task, return_exceptions=True)
        if isinstance(mai_res, Exception):
            logger.error(f"加载歌曲数据失败: {mai_res}")
        else:
            self.music_data_ready = len(self.music_data.music_list) > 0
        if isinstance(chu_res, Exception):
            logger.error(f"加载 CHUNITHM 数据失败: {chu_res}")
        else:
            self.chu_data_ready = len(self.chu_data.songs) > 0

        try:
            QRSyncService = self._qr_factory
            df_client_id = self.config.get("divingfish_client_id", "")
            df_client_secret = self.config.get("divingfish_client_secret", "")
            self.qr_sync = QRSyncService(
                timeout=self.timeout,
                proxy=self.http_proxy,
                df_client_id=df_client_id,
                df_client_secret=df_client_secret,
            )
            logger.info("QR 同步服务已初始化（maimai-py）")
        except Exception as e:
            logger.warning(f"QR 同步服务初始化失败（maimai-py 未安装？）: {e}")

        if self.config.get("enable_qqbot_cmd_sync", True):
            try:
                await self.sync_qqbot_commands(force=False)
            except Exception as e:
                logger.warning(f"同步 QQ 官方机器人指令面板失败（已忽略）: {e}")

        return await self.validate_lxns_tokens()

    def discover_qqbot_credentials(self) -> list[tuple[str, str]]:
        """发现当前 AstrBot 中已启用的 QQ 官方机器人凭据（按 appid 去重）。"""
        found: list[tuple[str, str]] = []
        seen_appids: set[str] = set()

        def _record(appid: Any, secret: Any) -> None:
            aid = str(appid or "").strip()
            sec = str(secret or "").strip()
            if aid and sec and aid not in seen_appids:
                seen_appids.add(aid)
                found.append((aid, sec))

        # plugin_manager.reload() 早于 platform_manager.initialize()，优先读取全局配置
        cfg_candidates: list[Any] = []
        try:
            cfg_candidates.append(self.context.get_config())
        except Exception:
            pass
        cfg_candidates.append(getattr(self.context, "_config", None))
        pm = getattr(self.context, "platform_manager", None)
        if pm is not None:
            cfg_candidates.append(getattr(pm, "astrbot_config", None))

        for cfg in cfg_candidates:
            if not hasattr(cfg, "get"):
                continue
            platforms = cfg.get("platform")
            if not isinstance(platforms, list):
                continue
            for item in platforms:
                if not isinstance(item, dict) or not item.get("enable", False):
                    continue
                if item.get("type") not in ("qq_official", "qq_official_webhook"):
                    continue
                _record(item.get("appid"), item.get("secret"))

        # 补充检查已初始化的平台适配器实例（运行期热重载场景）
        if pm is not None:
            insts = []
            try:
                insts = pm.get_insts() or []
            except Exception:
                insts = []
            for inst in insts:
                meta = getattr(inst, "meta", None)
                meta_obj = meta() if callable(meta) else meta
                ptype = getattr(meta_obj, "name", None) or getattr(inst, "type", None)
                if ptype not in ("qq_official", "qq_official_webhook"):
                    continue
                _record(getattr(inst, "appid", None), getattr(inst, "secret", None))

        return found

    async def sync_qqbot_commands(self, *, force: bool = False) -> dict[str, dict[str, str]]:
        """将常用命令同步到已启用的 QQ 官方机器人指令面板，返回 appid -> {scope: status}。"""
        creds = self.discover_qqbot_credentials()
        if not creds:
            return {}
        summary: dict[str, dict[str, str]] = {}
        for appid, secret in creds:
            results = await self.qqbot_panel.sync_commands(appid, secret, force=force)
            summary[appid] = results
            logger.info(f"QQ 官方机器人指令面板同步结果 (appid={appid}): {results}")
        return summary

    async def validate_lxns_tokens(self) -> set[str]:
        """插件重载时验证所有已绑定的落雪 token，仅明确认证失效时清除。"""
        all_tokens = self.user_store.get_all_lxns_tokens()
        if not all_tokens:
            return set()
        logger.info(f"正在验证 {len(all_tokens)} 个落雪 token...")
        client_id = self.config.get("lxns_client_id", "")
        client_secret = self.config.get("lxns_client_secret", "")
        expired: set[str] = set()

        sem = asyncio.Semaphore(5)

        async def _check_one(ukey: str, token: str) -> None:
            async with sem, self._refresh_locks.setdefault(ukey, asyncio.Lock()):
                if token != self.user_store.get_lxns_token(ukey):
                    return
                refresh_token = self.user_store.get_lxns_refresh_token(ukey)
                if refresh_token and client_id and client_secret:
                    try:
                        new_token, new_refresh, expires_in = await self.lxns.oauth_refresh(
                            refresh_token, client_id, client_secret
                        )
                        if token != self.user_store.get_lxns_token(ukey):
                            return
                        await self.user_store.set_lxns_token(
                            ukey, new_token, new_refresh, expires_at=time.time() + expires_in
                        )
                        token = new_token
                        logger.debug(f"落雪 token 已刷新 ({ukey})")
                    except Exception as e:
                        logger.debug(f"落雪 token 刷新失败，尝试旧 token ({ukey}): {e}")

                try:
                    await self.lxns.oauth_get_player(token, "maimai")
                except Exception as e:
                    if isinstance(e, TokenError) and token == self.user_store.get_lxns_token(ukey):
                        expired.add(ukey)
                        await self.user_store.remove_lxns_token(ukey)
                        logger.warning(f"落雪 token 失效 ({ukey}): {e}")
                    else:
                        logger.debug(f"落雪 token 验证跳过（非认证错误）({ukey}): {e}")

        await asyncio.gather(*(_check_one(ukey, token) for ukey, token in all_tokens.items()))

        if expired:
            logger.warning(f"落雪 token 失效 {len(expired)} 个，已自动清除")
        else:
            logger.info("所有落雪 token 验证通过")
        return expired

    async def close(self) -> None:
        """统一释放底层连接池与后台任务。"""
        self.music_data.guess_manager.cancel_all()
        if self.qr_sync is not None:
            try:
                await self.qr_sync.close()
            except Exception:
                pass
        await self.mai_covers.close()
        await self.chu_covers.close()
        await self.qqbot_panel.close()
        await self.api.close()
        await self.lxns.close()
