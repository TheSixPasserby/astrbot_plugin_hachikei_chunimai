"""异步 HTTP 客户端基类：统一管理 aiohttp ClientSession、超时、代理与 JSON 安全解析。"""

from __future__ import annotations

from typing import Any

from aiohttp import ClientResponse, ClientSession, ClientTimeout

from .errors import ServerError
from .utils import make_proxy


class BaseHTTPClient:
    """所有外部 HTTP API 客户端的基类。"""

    def __init__(self, timeout: int = 30, http_proxy: str | None = None) -> None:
        self._timeout = timeout
        self._http_proxy = make_proxy(http_proxy)
        self._session: ClientSession | None = None

    @property
    def http_proxy(self) -> str | None:
        """返回规范化后的代理 URL（公开只读，避免跨模块访问私有字段）。"""
        return self._http_proxy

    async def _get_session(self) -> ClientSession:
        if self._session is None or self._session.closed:
            self._session = ClientSession(
                timeout=ClientTimeout(total=self._timeout),
                trust_env=self._http_proxy is None,
            )
        return self._session

    @staticmethod
    async def _read_json(res: ClientResponse, *, service_name: str = "上游服务") -> Any:
        """安全解析响应 JSON；遇到网关 HTML/纯文本错误页时抛出 ServerError。"""
        try:
            return await res.json(content_type=None)
        except Exception as exc:
            text = ""
            try:
                text = (await res.text())[:120].strip()
            except Exception:
                pass
            detail = f"{service_name}返回非 JSON 响应 (HTTP {res.status})"
            if text:
                detail = f"{detail}: {text}"
            raise ServerError(detail) from exc

    async def close(self) -> None:
        """关闭底层 ClientSession。"""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None
