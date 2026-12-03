"""QQ 官方机器人指令面板同步客户端（OpenAPI v2 `/v2/panels`）。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Sequence

from ..core.http import BaseHTTPClient
from ..core.logging import get_logger

logger = get_logger(__name__)

_TOKEN_URL = "https://bots.qq.com/app/getAppAccessToken"
_API_BASE = "https://api.sgroup.qq.com"
_PANEL_REMARK = "astrbot_plugin_hachikei_chunimai"
_SCOPES: tuple[str, ...] = ("group", "c2c", "channel", "dm")
_MAX_ITEMS = 20
_MAX_NAME_WIDTH = 14
_MAX_DESC_WIDTH = 28


def display_width(text: str) -> int:
    """计算字符串显示宽度（非 ASCII 字符按 2 个宽度计，适配 QQ 开放平台字数限制）。"""
    return sum(2 if ord(ch) > 127 else 1 for ch in text)


@dataclass(frozen=True, slots=True)
class PanelCommandItem:
    """QQ 官方机器人指令面板条目定义。"""

    name: str
    desc: str
    only_admin: bool = False

    def to_payload(self) -> dict[str, Any]:
        """校验双宽长度并输出符合 `/v2/panels` 规范的元素字典（不包含前导 `/`）。"""
        clean_name = self.name.strip().lstrip("/")
        clean_desc = self.desc.strip()
        name_w = display_width(clean_name)
        desc_w = display_width(clean_desc)
        if not (1 <= name_w <= _MAX_NAME_WIDTH):
            raise ValueError(
                f"指令名称显示宽度须在 1~{_MAX_NAME_WIDTH} 内: {self.name!r} (width={name_w})"
            )
        if not (1 <= desc_w <= _MAX_DESC_WIDTH):
            raise ValueError(
                f"指令描述显示宽度须在 1~{_MAX_DESC_WIDTH} 内: {self.desc!r} (width={desc_w})"
            )
        return {
            "name": clean_name,
            "desc": clean_desc,
            "type": "command",
            "only_admin": bool(self.only_admin),
        }


DEFAULT_QQBOT_COMMANDS: tuple[PanelCommandItem, ...] = (
    PanelCommandItem("帮助", "查看完整指令帮助图"),
    PanelCommandItem("b50", "查询舞萌 Best 50 分表"),
    PanelCommandItem("b30", "查询中二 Best 30 分表"),
    PanelCommandItem("minfo", "查单曲成绩(后接曲名)"),
    PanelCommandItem("查歌", "按关键词搜舞萌中二歌曲"),
    PanelCommandItem("分数线", "计算舞萌容错分数线"),
    PanelCommandItem("mairise", "生成舞萌 DX 推分建议"),
    PanelCommandItem("同步数据", "扫码同步成绩到查分器"),
    PanelCommandItem("更改游戏", "切换舞萌或中二默认游戏"),
    PanelCommandItem("绑定账号", "查看账号绑定状态与指引"),
    PanelCommandItem("绑定QQ", "绑定查询用 QQ 号码"),
    PanelCommandItem("绑定水鱼", "绑定水鱼 Import-Token"),
    PanelCommandItem("绑定落雪", "授权绑定落雪查分器"),
    PanelCommandItem("id", "按曲目 ID 查谱面详情"),
    PanelCommandItem("maibase", "按定数搜索舞萌歌曲"),
    PanelCommandItem("ginfo", "查舞萌单曲全服统计"),
    PanelCommandItem("maitable", "查舞萌指定等级定数表"),
    PanelCommandItem("maiguess", "开启舞萌文字猜歌"),
    PanelCommandItem("maiguesspic", "开启舞萌曲绘猜歌"),
    PanelCommandItem("添加别名", "提交舞萌新别名投票"),
)


def _normalize_items(items: Sequence[dict[str, Any]]) -> list[tuple[str, str, str, bool]]:
    """归一化面板元素以便做幂等比较，忽略服务端可能省略的默认值。"""
    normalized: list[tuple[str, str, str, bool]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        normalized.append((
            str(item.get("name", "")).strip(),
            str(item.get("desc", "")).strip(),
            str(item.get("type", "command")).strip(),
            bool(item.get("only_admin", False)),
        ))
    return normalized


class QQBotPanelClient(BaseHTTPClient):
    """QQ 官方机器人 OpenAPI v2 指令面板同步客户端。"""

    TOKEN_URL = _TOKEN_URL
    API_BASE = _API_BASE
    SCOPES = _SCOPES
    PANEL_REMARK = _PANEL_REMARK

    async def _request_json(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """发送 OpenAPI 请求，兼容空响应体并在 HTTP/业务报错时抛出异常。"""
        session = await self._get_session()
        async with session.request(
            method,
            url,
            headers=headers,
            params=params,
            json=json_body,
            proxy=self.http_proxy,
        ) as resp:
            raw = await resp.text()
            data: dict[str, Any] = {}
            if raw.strip():
                try:
                    parsed = json.loads(raw)
                except Exception as exc:
                    raise RuntimeError(
                        f"QQ OpenAPI 返回非 JSON 响应 (HTTP {resp.status}): {raw[:120]}"
                    ) from exc
                if not isinstance(parsed, dict):
                    raise RuntimeError(
                        f"QQ OpenAPI 返回结构异常 (HTTP {resp.status}): {type(parsed).__name__}"
                    )
                data = parsed

            err_code = data.get("err_code")
            biz_code = data.get("code")
            has_err_code = err_code is not None and err_code != 0
            has_biz_code = biz_code is not None and biz_code != 0
            if resp.status >= 400 or has_err_code or has_biz_code:
                code_info = err_code if has_err_code else (biz_code if has_biz_code else None)
                msg = data.get("message") or data.get("msg") or raw[:120] or f"HTTP {resp.status}"
                suffix = f", code={code_info}" if code_info is not None else ""
                raise RuntimeError(f"QQ OpenAPI 错误 (status={resp.status}{suffix}): {msg}")
            return data

    async def get_access_token(self, appid: str, secret: str) -> str:
        """通过 AppID 与 ClientSecret 换取 `access_token`。"""
        data = await self._request_json(
            "POST",
            self.TOKEN_URL,
            json_body={"appId": str(appid), "clientSecret": str(secret)},
        )
        token = str(data.get("access_token", "")).strip()
        if not token:
            raise RuntimeError("获取 QQ Bot access_token 失败：响应缺少 access_token")
        return token

    async def list_panels(self, access_token: str, scope: str) -> list[dict[str, Any]]:
        """查询指定场景（`group`/`c2c`/`channel`/`dm`）下的现有指令面板。"""
        data = await self._request_json(
            "GET",
            f"{self.API_BASE}/v2/panels",
            headers={"Authorization": f"QQBot {access_token}"},
            params={"scope": scope},
        )
        records = data.get("records")
        return list(records) if isinstance(records, list) else []

    async def create_panel(
        self,
        access_token: str,
        scope: str,
        items: list[dict[str, Any]],
        remark: str = _PANEL_REMARK,
    ) -> dict[str, Any]:
        """创建指定场景的全局（`target_type=all`）指令面板。"""
        return await self._request_json(
            "POST",
            f"{self.API_BASE}/v2/panels",
            headers={"Authorization": f"QQBot {access_token}"},
            json_body={
                "scope": scope,
                "target_type": "all",
                "panel": {
                    "remark": remark[:255],
                    "items": items[:_MAX_ITEMS],
                },
            },
        )

    async def update_panel(
        self,
        access_token: str,
        panel_id: str,
        items: list[dict[str, Any]],
        remark: str = _PANEL_REMARK,
    ) -> dict[str, Any]:
        """覆盖更新指定 `panel_id` 的指令面板内容。"""
        return await self._request_json(
            "PUT",
            f"{self.API_BASE}/v2/panels/{panel_id}",
            headers={"Authorization": f"QQBot {access_token}"},
            json_body={
                "panel": {
                    "remark": remark[:255],
                    "items": items[:_MAX_ITEMS],
                },
            },
        )

    async def sync_commands(
        self,
        appid: str,
        secret: str,
        commands: Sequence[PanelCommandItem] = DEFAULT_QQBOT_COMMANDS,
        scopes: Sequence[str] = _SCOPES,
        *,
        force: bool = False,
    ) -> dict[str, str]:
        """将常用命令同步到各个 QQ 官方场景的全局指令面板，返回各场景状态映射。"""
        items = [cmd.to_payload() for cmd in list(commands)[:_MAX_ITEMS]]
        token = await self.get_access_token(appid, secret)
        expected_norm = _normalize_items(items)

        results: dict[str, str] = {}
        for scope in scopes:
            try:
                records = await self.list_panels(token, scope)
                existing = next(
                    (r for r in records if isinstance(r, dict) and r.get("target_type") == "all"),
                    None,
                )
                if existing is not None:
                    panel_id = str(existing.get("panel_id", "")).strip()
                    panel_obj = existing.get("panel") or {}
                    current_items = panel_obj.get("items") or []
                    if not force and _normalize_items(current_items) == expected_norm:
                        results[scope] = f"unchanged ({panel_id})" if panel_id else "unchanged"
                        continue
                    if panel_id:
                        await self.update_panel(token, panel_id, items)
                        results[scope] = f"updated ({panel_id})"
                        continue

                created = await self.create_panel(token, scope, items)
                new_id = str(created.get("panel_id", "")).strip()
                results[scope] = f"created ({new_id})" if new_id else "created"
            except Exception as exc:
                logger.warning(f"同步 QQ 官Bot 指令面板失败 (appid={appid}, scope={scope}): {exc}")
                results[scope] = f"failed: {exc}"
        return results
