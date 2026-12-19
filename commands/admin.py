"""管理命令：切换游戏/查分器/别名源、群功能开关、猜歌开关、数据更新、插件状态。"""

from __future__ import annotations

import asyncio
import re
from typing import TYPE_CHECKING

from ..core.event import plain_result

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent
    from ..core.context import PluginRuntime

GAME_LABELS = {"maimai": "maimai DX", "chunithm": "CHUNITHM"}
_GAME_ALIASES = {"舞萌": "maimai", "maimai": "maimai", "中二": "chunithm", "chunithm": "chunithm"}
_PROBER_MAP = {"水鱼": "divingfish", "落雪": "lxns", "divingfish": "divingfish", "lxns": "lxns"}


def _parse_toggle(text: str) -> bool | None:
    low = text.lower()
    if any(k in low for k in ("开启", "启用", "打开", "on", "enable")):
        return True
    if any(k in low for k in ("关闭", "禁用", "关掉", "off", "disable")):
        return False
    return None


class AdminService:
    """管理命令服务。"""

    def __init__(self, runtime: PluginRuntime) -> None:
        self.rt = runtime

    @staticmethod
    def _message(event: AstrMessageEvent, text: str):
        return plain_result(event, text)

    def get_prober(self, event: AstrMessageEvent, game: str) -> str:
        """获取当前群指定游戏的查分器。"""
        return self.rt.get_prober(event, game)

    async def switch_game(self, event: AstrMessageEvent):
        """切换查询游戏。用法：更改游戏 舞萌/中二"""
        args = event.get_message_str().strip().split()
        if len(args) < 2:
            yield self._message(event, "用法：更改游戏 舞萌/中二")
            return

        sub = args[1].lower()
        if sub in ("group", "群"):
            if not self.rt.is_admin(event):
                yield self._message(event, "需要管理员权限。")
                return
            if len(args) < 3:
                yield self._message(event, "用法: 更改游戏 群 舞萌/中二")
                return
            game = _GAME_ALIASES.get(args[2].lower())
            if not game:
                yield self._message(event, "无效游戏。可选: 舞萌、中二")
                return
            gid = self.rt.group_id(event)
            if not gid:
                yield self._message(event, "此命令只能在群聊中使用。")
                return
            await self.rt.group_store.set_group_game_mode(gid, game)
            yield self._message(event, f"✅ 群默认查询游戏已设为 {GAME_LABELS.get(game, game)}。")
            return

        game = _GAME_ALIASES.get(sub)
        if not game:
            yield self._message(event, "无效游戏。可选: 舞萌、中二")
            return
        await self.rt.user_store.set_game_mode(self.rt.user_key(event), game)
        yield self._message(event, f"✅ 个人查询游戏已设为 {GAME_LABELS.get(game, game)}。")

    async def switch_prober(self, event: AstrMessageEvent):
        """切换舞萌查分器。用法：更改查分器 水鱼/落雪"""
        full_text = event.get_message_str().strip()
        args = full_text.split(maxsplit=1)
        param = args[1].strip() if len(args) > 1 else ""

        prober_input = None
        for t in (full_text, param):
            m = re.match(r"^(?:切换|更改)?(?:舞萌)?(?:查分器)?\s*(水鱼|落雪|divingfish|lxns)$", t, re.I)
            if m:
                prober_input = m.group(1).lower()
                break

        if not prober_input:
            yield self._message(event, "用法：更改查分器 水鱼/落雪")
            return

        prober = _PROBER_MAP.get(prober_input)
        if not prober:
            yield self._message(event, "无效查分器。可选：水鱼、落雪")
            return

        gid = self.rt.group_id(event)
        if not gid:
            yield self._message(event, "此命令只能在群聊中使用。")
            return

        await self.rt.group_store.set_prober("maimai", prober, gid)
        prober_label = "水鱼" if prober == "divingfish" else "落雪"
        yield self._message(event, f"✅ 舞萌查分器已切换为 {prober_label}。")

    async def plugin_status(self, event: AstrMessageEvent):
        """管理员查看各子系统就绪状态。"""
        if not self.rt.is_admin(event):
            yield self._message(event, "需要管理员权限。")
            return

        def _ok(flag: bool) -> str:
            return "OK" if flag else "FAIL"

        qr = self.rt.qr_sync
        lines = [
            "📊 **插件状态**",
            "",
            "| 子系统 | 状态 |",
            "|--------|------|",
            f"| maimai 曲库 | {_ok(len(self.rt.music_data.music_list) > 0)} |",
            f"| maimai 别名 | {_ok(len(self.rt.music_data.alias_list) > 0)} |",
            f"| CHUNITHM 曲库 | {_ok(len(self.rt.chu_data.songs) > 0)} |",
            f"| Lxns API | {_ok(bool(self.rt.config.get('lxns_dev_key', '')))} |",
            f"| DivingFish | {_ok(bool(self.rt.config.get('mai_divingfish_token', '')))} |",
            f"| maimai-py | {_ok(qr is not None)} |",
            f"| QR Sync | {_ok(qr is not None)} |",
            f"| QQ 官Bot 面板 | {'OK' if self.rt.discover_qqbot_credentials() else '未启用'} |",
            f"| HTTP 代理 | {self.rt.config.get('http_proxy', '') or '未配置'} |",
        ]
        yield self._message(event, "\n".join(lines))

    async def sync_qqbot_panel(self, event: AstrMessageEvent):
        """管理员手动强制同步常用命令到 QQ 官方机器人指令面板。"""
        if not self.rt.is_admin(event):
            yield self._message(event, "需要管理员权限。")
            return
        from ..clients.qqbot_panel import DEFAULT_QQBOT_COMMANDS

        try:
            summary = await self.rt.sync_qqbot_commands(force=True)
        except Exception as e:
            yield self._message(event, f"❌ 同步 QQ 官方机器人指令面板失败：{e}")
            return
        if not summary:
            yield self._message(event, "未检测到已启用的 qq_official / qq_official_webhook 适配器。")
            return

        lines = [f"✅ 已同步 {len(DEFAULT_QQBOT_COMMANDS)} 条常用指令到 QQ 官方指令面板："]
        for appid, scope_map in summary.items():
            detail = "、".join(f"{k}={v}" for k, v in scope_map.items())
            lines.append(f"• AppID `{appid}`：{detail}")
        yield self._message(event, "\n".join(lines))

    async def toggle_maimai(self, event: AstrMessageEvent):
        if not self.rt.is_admin(event):
            yield self._message(event, "需要管理员权限。")
            return
        enable = _parse_toggle(event.get_message_str().strip())
        if enable is None:
            yield self._message(event, "用法：开启功能 / 关闭功能（或 gametoggle 开启/关闭）")
            return
        gid = self.rt.group_id(event)
        if not gid:
            yield self._message(event, "此命令只能在群聊中使用。")
            return
        await self.rt.group_store.toggle_group(gid, enable)
        yield self._message(event, f"✅ 群功能已{'开启' if enable else '关闭'}。")

    async def toggle_guess(self, event: AstrMessageEvent):
        if not self.rt.is_admin(event):
            yield self._message(event, "需要管理员权限。")
            return
        enable = _parse_toggle(event.get_message_str().strip())
        if enable is None:
            yield self._message(event, "用法：maiguesstoggle 开启/关闭")
            return
        gid = self.rt.group_id(event)
        if not gid:
            yield self._message(event, "此命令只能在群聊中使用。")
            return
        await self.rt.group_store.toggle_guess(gid, enable)
        yield self._message(event, f"✅ 群猜歌功能已{'开启' if enable else '关闭'}。")

    async def switch_alias_source(self, event: AstrMessageEvent):
        if not self.rt.is_admin(event):
            yield self._message(event, "需要管理员权限。")
            return
        text = event.get_message_str().strip()
        m = re.search(r"(舞萌|maimai|中二|chunithm)\s*(水鱼|yuzuchan|落雪|lxns)", text, re.IGNORECASE)
        if not m:
            yield self._message(
                event,
                "用法：更改别名源 <游戏> <数据源>\n"
                "游戏：舞萌 / 中二\n"
                "数据源：水鱼 / 落雪\n"
                "例如：更改别名源 舞萌 落雪",
            )
            return

        game_raw = m.group(1).lower()
        source_raw = m.group(2).lower()
        game = "maimai" if game_raw in ("舞萌", "maimai") else "chunithm"
        source = "lxns" if source_raw in ("落雪", "lxns") else "yuzuchan"

        if game == "chunithm" and source == "yuzuchan":
            yield self._message(event, "中二节奏暂不支持柚子别名源，请使用落雪。")
            return

        key = "mai_alias_source" if game == "maimai" else "chu_alias_source"
        self.rt.config[key] = source
        try:
            self.rt.context.save_config()
        except Exception:
            pass

        label = "舞萌" if game == "maimai" else "中二"
        src_label = "落雪" if source == "lxns" else "柚子"
        yield self._message(event, f"🔄 正在从{src_label}重新加载{label}别名数据...")

        if game == "maimai":
            self.rt.music_data.configure_alias(source=source, lxns=self.rt.lxns)
            try:
                await self.rt.music_data.load_alias_data()
                yield self._message(event, f"✅ {label}别名源已切换为 {src_label}，共 {len(self.rt.music_data.alias_list)} 条。")
            except Exception as e:
                yield self._message(event, f"❌ 加载别名失败：{e}")
        else:
            try:
                await self.rt.chu_data.load_aliases()
                yield self._message(event, f"✅ {label}别名源已切换为 {src_label}，共 {len(self.rt.chu_data.aliases)} 条。")
            except Exception as e:
                yield self._message(event, f"❌ 加载别名失败：{e}")

    async def update_data(self, event: AstrMessageEvent):
        if not self.rt.is_admin(event):
            yield self._message(event, "需要管理员权限。")
            return
        try:
            mai_res, chu_res = await asyncio.gather(
                self.rt.music_data.load_all(),
                self.rt.chu_data.load_all(),
                return_exceptions=True,
            )
            errors: list[str] = []
            if isinstance(mai_res, Exception):
                errors.append(f"maimai 更新失败：{mai_res}")
            else:
                self.rt.music_data_ready = len(self.rt.music_data.music_list) > 0
            if isinstance(chu_res, Exception):
                errors.append(f"CHUNITHM 更新失败：{chu_res}")
            else:
                self.rt.chu_data_ready = len(self.rt.chu_data.songs) > 0

            msg = (
                f"✅ 数据已更新：maimai {len(self.rt.music_data.music_list)} 首歌曲 / "
                f"{len(self.rt.music_data.alias_list)} 条别名，"
                f"CHUNITHM {len(self.rt.chu_data.songs)} 首歌曲"
            )
            if errors:
                msg += "\n⚠️ " + "；".join(errors)
            yield self._message(event, msg)
        except Exception as e:
            yield self._message(event, f"更新失败：{e}")
