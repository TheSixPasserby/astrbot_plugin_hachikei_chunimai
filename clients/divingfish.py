"""HTTP API 客户端：DivingFish 查分器 + Yuzuchan 别名服务器。"""

from __future__ import annotations

from typing import Any

from ..core.errors import (
    MusicNotPlayError,
    ServerError,
    TokenDisableError,
    TokenError,
    TokenNotFoundError,
    UserDisabledQueryError,
    UserNotExistsError,
    UserNotFoundError,
)
from ..core.http import BaseHTTPClient
from ..core.models import (
    APIResult,
    Alias,
    AliasStatus,
    PlayInfoDefault,
    PlayInfoDev,
    UserInfo,
    UserRanking,
)
from ..core.utils import MAIMAI_DIFF_LABELS


class MaimaiAPI(BaseHTTPClient):
    """封装 DivingFish 查分器与 Yuzuchan 别名服务器 HTTP 调用。"""

    MaiProxyAPI = "https://proxy.yuzuchan.site"
    MaiProberAPI = "https://www.diving-fish.com/api/maimaidxprober"
    MaiAliasAPI = "https://www.yuzuchan.moe/api/maimaidx"

    def __init__(self, timeout: int = 30, http_proxy: str | None = None) -> None:
        super().__init__(timeout=timeout, http_proxy=http_proxy)
        self.token: str | None = None
        self.headers: dict[str, str] | None = None
        self.use_proxy: bool = False

    def configure(self, token: str = "", use_proxy: bool = False) -> None:
        self.use_proxy = use_proxy
        self.token = token
        self.headers = {"developer-token": token} if token else None

    @property
    def prober_url(self) -> str:
        return self.MaiProxyAPI + "/maimaidxprober" if self.use_proxy else self.MaiProberAPI

    @property
    def alias_url(self) -> str:
        return self.MaiProxyAPI + "/maimaidxaliases" if self.use_proxy else self.MaiAliasAPI

    def _build_auth_headers(
        self,
        *,
        import_token: str | None = None,
        oauth_token: str | None = None,
    ) -> dict[str, str] | None:
        """按优先级构造单次请求的认证头：OAuth Bearer > Import-Token > 旧 developer-token。"""
        if oauth_token:
            return {"Authorization": f"Bearer {oauth_token}"}
        if import_token:
            return {"Import-Token": import_token}
        return self.headers

    @staticmethod
    def _normalize_record_item(item: dict[str, Any]) -> PlayInfoDev:
        """兼容新版 /player/record(s) 与旧版 /dev/player/record 返回字段差异。"""
        raw = dict(item)
        if "song_id" not in raw and "id" in raw:
            raw["song_id"] = raw["id"]
        if not raw.get("level_label"):
            idx = int(raw.get("level_index", 3) or 0)
            raw["level_label"] = MAIMAI_DIFF_LABELS[idx] if 0 <= idx < len(MAIMAI_DIFF_LABELS) else "?"
        return PlayInfoDev.model_validate(raw)

    async def _request_prober(
        self,
        method: str,
        endpoint: str,
        *,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> dict | list:
        session = await self._get_session()
        req_headers = self.headers if headers is None else headers
        async with session.request(
            method,
            self.prober_url + endpoint,
            headers=req_headers,
            proxy=self._http_proxy,
            **kwargs,
        ) as res:
            if res.status == 200:
                return await self._read_json(res, service_name="水鱼查分器")
            if res.status == 400:
                error = await self._read_json(res, service_name="水鱼查分器")
                if isinstance(error, dict) and "message" in error:
                    msg = error["message"]
                    if msg == "no such user":
                        raise UserNotFoundError
                    if msg == "user not exists":
                        raise UserNotExistsError
                    raise UserNotFoundError
                if isinstance(error, dict) and "msg" in error:
                    msg = error["msg"]
                    if "token有误" in msg:
                        raise TokenError
                    if "token被禁用" in msg:
                        raise TokenDisableError
                    raise TokenNotFoundError
                raise UserNotFoundError
            if res.status == 401:
                raise TokenError
            if res.status == 403:
                raise UserDisabledQueryError
            raise ServerError(f"HTTP {res.status}")

    async def _request_alias(self, method: str, endpoint: str, **kwargs: Any) -> APIResult:
        session = await self._get_session()
        async with session.request(
            method,
            self.alias_url + endpoint,
            proxy=self._http_proxy,
            **kwargs,
        ) as res:
            if res.status == 200:
                data = await self._read_json(res, service_name="别名服务器")
                return APIResult.model_validate(data)
            if res.status == 500:
                raise ServerError("别名服务器错误")
            raise ServerError(f"别名服务器 HTTP {res.status}")

    # --- 查分器 API ---

    async def music_data(self) -> list[dict]:
        return await self._request_prober("GET", "/music_data")

    async def chart_stats(self) -> dict:
        return await self._request_prober("GET", "/chart_stats")

    async def query_user_b50(
        self,
        *,
        qqid: int | None = None,
        username: str | None = None,
        token: str | None = None,
        oauth_token: str | None = None,
    ) -> UserInfo:
        """查询玩家 B50。

        凭据优先级：OAuth Bearer > Import-Token > QQ 号 > 用户名。
        """
        payload: dict[str, Any] = {"b50": True}
        headers = self._build_auth_headers(oauth_token=oauth_token) if oauth_token else None
        if oauth_token:
            pass
        elif token:
            payload["token"] = token
        elif qqid:
            payload["qq"] = qqid
        elif username:
            payload["username"] = username
        else:
            raise UserNotFoundError
        data = await self._request_prober("POST", "/query/player", headers=headers, json=payload)
        return UserInfo.model_validate(data)

    async def query_player_record(
        self,
        *,
        music_id: int | str | list[int | str],
        import_token: str | None = None,
        oauth_token: str | None = None,
    ) -> list[PlayInfoDev]:
        """现代用户态单曲查询：``POST /player/record``（Import-Token 或 OAuth Bearer）。"""
        headers = self._build_auth_headers(import_token=import_token, oauth_token=oauth_token)
        data = await self._request_prober(
            "POST", "/player/record", headers=headers, json={"music_id": music_id}
        )
        if not data:
            raise MusicNotPlayError
        if isinstance(data, list):
            if not data:
                raise MusicNotPlayError
            return [self._normalize_record_item(d) for d in data]
        if isinstance(music_id, list):
            items = [self._normalize_record_item(d) for v in data.values() for d in v]
            if not items:
                raise MusicNotPlayError
            return items
        records = data.get(str(music_id)) or []
        if not records:
            raise MusicNotPlayError
        return [self._normalize_record_item(d) for d in records]

    async def query_player_records(
        self,
        *,
        import_token: str | None = None,
        oauth_token: str | None = None,
        plate: str | None = None,
        **params: Any,
    ) -> list[PlayInfoDev]:
        """现代用户态全量/筛选成绩查询：``GET /player/records``（支持 ``plate`` 等过滤参数）。"""
        headers = self._build_auth_headers(import_token=import_token, oauth_token=oauth_token)
        query = dict(params)
        if plate:
            query["plate"] = plate
        data = await self._request_prober(
            "GET", "/player/records", headers=headers, params=query or None
        )
        raw_list = data.get("records", []) if isinstance(data, dict) else data
        return [self._normalize_record_item(d) for d in (raw_list or [])]

    async def query_user_plate(
        self,
        *,
        qqid: int | None = None,
        username: str | None = None,
        version: list[str] | None = None,
    ) -> list[PlayInfoDefault]:
        """旧版匿名版牌查询（用于仅提供 QQ/用户名查询他人或未绑 Token 时兜底）。"""
        payload: dict[str, Any] = {}
        if qqid:
            payload["qq"] = qqid
        if username:
            payload["username"] = username
        if version:
            payload["version"] = version
        data = await self._request_prober("POST", "/query/plate", json=payload)
        return [PlayInfoDefault.model_validate(d) for d in data["verlist"]]

    async def query_user_record_dev(
        self,
        *,
        qqid: int | None = None,
        username: str | None = None,
        music_id: int | str | list[int | str],
    ) -> list[PlayInfoDev]:
        """旧版开发者端点 ``/dev/player/record``（水鱼已废弃，仅作未绑个人凭据时的兼容回退）。"""
        payload: dict[str, Any] = {"music_id": music_id}
        if qqid:
            payload["qq"] = qqid
        if username:
            payload["username"] = username
        data = await self._request_prober("POST", "/dev/player/record", json=payload)
        if data == {}:
            raise MusicNotPlayError
        if isinstance(music_id, list):
            return [self._normalize_record_item(d) for v in data.values() for d in v]
        return [self._normalize_record_item(d) for d in data[str(music_id)]]

    async def rating_ranking(self) -> list[UserRanking]:
        data = await self._request_prober("GET", "/rating_ranking")
        return sorted(
            [UserRanking.model_validate(u) for u in data],
            key=lambda x: x.ra,
            reverse=True,
        )

    # --- 别名服务器 API ---

    async def get_alias(self) -> dict:
        result = await self._request_alias("GET", "/maimaidxalias")
        if result.code == 0:
            return result.content
        raise ServerError("获取别名失败")

    async def get_songs(self, name: str) -> list[Alias] | list[AliasStatus]:
        result = await self._request_alias("GET", "/getsongs", params={"name": name})
        if result.code == 0:
            return [Alias.model_validate(s) for s in result.content]
        if result.code == 3006:
            return [AliasStatus.model_validate(s) for s in result.content]
        if result.code == 1004:
            return []
        raise ServerError("别名查询失败")

    async def get_songs_alias(self, song_id: int) -> Alias | str:
        result = await self._request_alias(
            "GET", "/getsongsalias", params={"song_id": song_id}
        )
        if result.code == 0:
            return Alias.model_validate(result.content)
        if result.code == 1004:
            return result.content
        raise ServerError("别名查询失败")

    async def get_alias_status(self) -> list[AliasStatus]:
        result = await self._request_alias("GET", "/getaliasstatus")
        if result.code == 0:
            return [AliasStatus.model_validate(s) for s in result.content]
        if result.code == 1004:
            return []
        raise ServerError("获取投票状态失败")

    async def post_alias(
        self, song_id: int, alias_name: str, user_id: int, group_id: int, uuid: str
    ) -> Any:
        payload = {
            "SongID": song_id,
            "ApplyAlias": alias_name,
            "ApplyUID": user_id,
            "GroupID": group_id,
            "WSUUID": str(uuid),
        }
        result = await self._request_alias("POST", "/applyalias", json=payload)
        return result.content

    async def post_agree_user(self, tag: str, user_id: int) -> str:
        payload = {"Tag": tag, "AgreeUser": user_id}
        result = await self._request_alias("POST", "/agreeuser", json=payload)
        return result.content

    async def get_plate_json(self) -> dict[str, list[int]]:
        result = await self._request_alias("GET", "/maimaidxplate")
        if result.code == 0:
            return result.content
        raise ServerError("获取牌子数据失败")
