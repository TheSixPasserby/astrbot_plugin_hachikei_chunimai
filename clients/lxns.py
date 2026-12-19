"""落雪查分器 (Lxns) API 客户端，支持 maimai DX 和 CHUNITHM。"""

from __future__ import annotations

from typing import Any

from ..core.errors import ServerError, TokenError, UserDisabledQueryError, UserNotFoundError
from ..core.http import BaseHTTPClient


async def full_song_list(fetch) -> dict:
    """兼容不支持 all 参数的旧曲库服务。"""
    try:
        return await fetch(all=True)
    except Exception:
        return await fetch()


class LxnsAPI(BaseHTTPClient):
    """落雪查分器 API 客户端（无用户共享可变状态，OAuth token 显式传参）。"""

    BASE_URL = "https://maimai.lxns.net/api/v0"
    MAIMAI_ASSETS = "https://assets2.lxns.net/maimai"
    CHUNITHM_ASSETS = "https://assets2.lxns.net/chunithm"

    def __init__(self, timeout: int = 30, http_proxy: str | None = None) -> None:
        super().__init__(timeout=timeout, http_proxy=http_proxy)
        self._dev_key: str = ""

    def configure(self, dev_key: str = "") -> None:
        self._dev_key = dev_key

    def _dev_headers(self) -> dict[str, str]:
        return {"Authorization": self._dev_key} if self._dev_key else {}

    @staticmethod
    def _user_headers(access_token: str = "") -> dict[str, str]:
        return {"X-User-Token": access_token} if access_token else {}

    async def _get(self, path: str, headers: dict | None = None, **kwargs: Any) -> Any:
        session = await self._get_session()
        url = f"{self.BASE_URL}{path}"
        req_headers = self._dev_headers() if headers is None else headers
        async with session.get(
            url, headers=req_headers, proxy=self._http_proxy, **kwargs
        ) as res:
            data = await self._read_json(res, service_name="Lxns API")
            if not data.get("success"):
                code = data.get("code", res.status)
                msg = data.get("message", "未知错误")
                if code == 403 or res.status == 403 or "forbidden" in str(msg).lower():
                    raise UserDisabledQueryError
                if code == 404 or "not found" in str(msg).lower():
                    raise UserNotFoundError
                raise ServerError(f"Lxns API 错误 ({code}): {msg}")
            return data.get("data")

    async def _user_get(self, path: str, access_token: str = "", **kwargs: Any) -> Any:
        """使用个人 API 密钥请求。access_token 显式传入，避免共享状态串线。"""
        return await self._get(path, headers=self._user_headers(access_token), **kwargs)

    async def _oauth_token_request(self, form_data: dict[str, str], action: str) -> dict[str, Any]:
        session = await self._get_session()
        url = f"{self.BASE_URL}/oauth/token"
        async with session.post(url, proxy=self._http_proxy, data=form_data) as res:
            data = await self._read_json(res, service_name="Lxns OAuth")
            if not data.get("success"):
                msg = data.get("message", "未知错误")
                raise ServerError(f"OAuth {action}失败: {msg}")
            return data["data"]

    async def _oauth_get(self, path: str, access_token: str, err_prefix: str, **kwargs: Any) -> Any:
        session = await self._get_session()
        url = f"{self.BASE_URL}{path}"
        headers = {"Authorization": f"Bearer {access_token}"}
        async with session.get(url, headers=headers, proxy=self._http_proxy, **kwargs) as res:
            data = await self._read_json(res, service_name="Lxns OAuth")
            if not data.get("success"):
                code = data.get("code", res.status)
                if str(code) == "401" or res.status == 401:
                    raise TokenError("落雪授权已失效")
                if code == 403 or res.status == 403:
                    raise UserDisabledQueryError
                msg = data.get("message", "未知错误")
                raise ServerError(f"{err_prefix}: {msg}")
            return data.get("data", data)

    async def mai_plate_list(self) -> dict:
        return await self._public_get("/maimai/plate/list", "plates", "落雪maimai plate目录")

    async def mai_icon_list(self) -> dict:
        return await self._public_get("/maimai/icon/list", "icons", "落雪maimai icon目录")

    async def mai_frame_list(self) -> dict:
        return await self._public_get("/maimai/frame/list", "frames", "落雪maimai frame目录")

    async def mai_trophy_list(self) -> dict:
        return await self._public_get("/maimai/trophy/list", "trophies", "落雪maimai trophy目录")

    async def chu_plate_list(self) -> dict:
        return await self._public_get("/chunithm/plate/list", "plates", "落雪chunithm plate目录")

    async def chu_trophy_list(self) -> dict:
        return await self._public_get("/chunithm/trophy/list", "trophies", "落雪chunithm trophy目录")

    async def chu_character_list(self) -> dict:
        return await self._public_get("/chunithm/character/list", "characters", "落雪chunithm character目录")

    async def _public_get(self, path: str, expected_key: str, err_prefix: str, **params: Any) -> dict:
        """公共曲库/别名 API，不带认证头。"""
        session = await self._get_session()
        url = f"{self.BASE_URL}{path}"
        params = {k: str(v).lower() if isinstance(v, bool) else v for k, v in params.items()}
        async with session.get(url, params=params or None, proxy=self._http_proxy) as res:
            data = await self._read_json(res, service_name=err_prefix)
            if isinstance(data, dict) and expected_key in data:
                return data
            if not data.get("success"):
                raise ServerError(f"{err_prefix}: {data.get('message', '未知错误')}")
            return data.get("data", data)

    # ================================================================
    # OAuth2
    # ================================================================

    async def oauth_exchange(
        self, code: str, client_id: str, client_secret: str, redirect_uri: str
    ) -> tuple[str, str, int]:
        """用授权码换取 ``(access_token, refresh_token, expires_in)``。"""
        token_data = await self._oauth_token_request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
            },
            "交换",
        )
        expires_in = int(token_data.get("expires_in") or 900)
        return token_data["access_token"], token_data.get("refresh_token", ""), expires_in

    async def oauth_refresh(
        self, refresh_token: str, client_id: str, client_secret: str
    ) -> tuple[str, str, int]:
        """用 refresh_token 刷新，返回 ``(access_token, refresh_token, expires_in)``。"""
        token_data = await self._oauth_token_request(
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
                "client_secret": client_secret,
            },
            "刷新",
        )
        expires_in = int(token_data.get("expires_in") or 900)
        return (
            token_data["access_token"],
            token_data.get("refresh_token", refresh_token),
            expires_in,
        )

    async def oauth_get_player(self, access_token: str, game: str = "maimai") -> dict:
        """用 OAuth access_token 获取玩家信息。game: ``'maimai'`` 或 ``'chunithm'``。"""
        return await self._oauth_get(f"/user/{game}/player", access_token, "获取玩家信息失败")

    async def oauth_get_bests(self, access_token: str, game: str = "maimai") -> dict:
        """用 OAuth access_token 获取 B50/B30。"""
        return await self._oauth_get(f"/user/{game}/player/bests", access_token, "获取 bests 失败")

    async def oauth_get_ap_bests(self, access_token: str) -> dict:
        return await self._oauth_get("/user/maimai/player/bests/ap", access_token, "获取 AP50 失败")

    async def oauth_get_score_history(self, access_token: str, game: str = "maimai", **params: Any) -> list:
        if game not in ("maimai", "chunithm"):
            raise ValueError("不支持的游戏")
        kwargs = {"params": params} if params else {}
        return await self._oauth_get(f"/user/{game}/player/score/history", access_token, "获取成绩历史失败", **kwargs)

    async def mai_score_history(self, friend_code: int, **params: Any) -> list:
        return await self._get(f"/maimai/player/{friend_code}/score/history", params=params or None)

    async def chu_score_history(self, friend_code: int, **params: Any) -> list:
        return await self._get(f"/chunithm/player/{friend_code}/score/history", params=params or None)

    async def player_rating_trend(self, friend_code: int, game: str = "maimai") -> list:
        """按日期查询玩家总 Rating，区别于单谱面成绩历史。"""
        if game not in ("maimai", "chunithm"):
            raise ValueError("不支持的游戏")
        return await self._get(f"/{game}/player/{friend_code}/trend")

    async def oauth_get_recents(self, access_token: str, game: str = "maimai") -> list:
        if game not in ("maimai", "chunithm"):
            raise ValueError("不支持的游戏")
        return await self._oauth_get(f"/user/{game}/player/recents", access_token, "获取最近成绩失败")

    async def oauth_get_scores(self, access_token: str, game: str = "maimai") -> list:
        """用 OAuth access_token 获取全部成绩。"""
        return await self._oauth_get(f"/user/{game}/player/scores", access_token, "获取成绩失败")

    # ================================================================
    # maimai DX（开发者 API & 个人 API & 公共 API）
    # ================================================================

    async def mai_player_by_qq(self, qq: int) -> dict:
        return await self._get(f"/maimai/player/qq/{qq}")

    async def mai_player_by_fc(self, friend_code: int) -> dict:
        return await self._get(f"/maimai/player/{friend_code}")

    async def mai_bests(self, friend_code: int, **params: Any) -> dict | list:
        """获取 Best 50；传入 ``song_id``/``song_name`` + ``song_type`` 时返回该曲所有难度成绩。"""
        return await self._get(f"/maimai/player/{friend_code}/bests", params=params or None)

    async def mai_ap_bests(self, friend_code: int) -> dict:
        """获取 AP Best 50。"""
        return await self._get(f"/maimai/player/{friend_code}/bests/ap")

    async def mai_best(self, friend_code: int, **params: Any) -> dict:
        """获取单曲单难度最佳成绩（需 ``song_id``/``song_name`` + ``song_type`` + ``level_index``）。"""
        return await self._get(f"/maimai/player/{friend_code}/best", params=params)

    async def mai_scores(self, friend_code: int) -> list:
        return await self._get(f"/maimai/player/{friend_code}/scores")

    async def mai_recents(self, friend_code: int) -> list:
        return await self._get(f"/maimai/player/{friend_code}/recents")

    async def mai_user_player(self, access_token: str = "") -> dict:
        return await self._user_get("/user/maimai/player", access_token=access_token)

    async def mai_user_scores(self, access_token: str = "") -> list:
        return await self._user_get("/user/maimai/player/scores", access_token=access_token)

    async def mai_song_list(self, **params: Any) -> dict:
        """获取舞萌曲目列表。"""
        return await self._public_get("/maimai/song/list", "songs", "落雪歌曲API", **params)

    async def mai_song(self, song_id: int) -> dict:
        return await self._get(f"/maimai/song/{song_id}")

    async def mai_alias_list(self) -> dict:
        """获取舞萌别名列表（公共 API）。"""
        return await self._public_get("/maimai/alias/list", "aliases", "落雪舞萌别名API")

    # ================================================================
    # CHUNITHM（开发者 API & 个人 API & 公共 API）
    # ================================================================

    async def chu_player_by_qq(self, qq: int) -> dict:
        return await self._get(f"/chunithm/player/qq/{qq}")

    async def chu_player_by_fc(self, friend_code: int) -> dict:
        return await self._get(f"/chunithm/player/{friend_code}")

    async def chu_bests(self, friend_code: int) -> dict:
        """获取 Rating 构成。返回 ``{bests[], selections[], new_bests[]}``。"""
        return await self._get(f"/chunithm/player/{friend_code}/bests")

    async def chu_best(self, friend_code: int, **params: Any) -> dict:
        """获取 CHUNITHM 单曲单难度成绩（需 ``song_id`` + ``level_index``）。"""
        return await self._get(f"/chunithm/player/{friend_code}/best", params=params)

    async def chu_scores(self, friend_code: int) -> list:
        return await self._get(f"/chunithm/player/{friend_code}/scores")

    async def chu_recents(self, friend_code: int) -> list:
        return await self._get(f"/chunithm/player/{friend_code}/recents")

    async def chu_user_player(self, access_token: str = "") -> dict:
        return await self._user_get("/user/chunithm/player", access_token=access_token)

    async def chu_user_scores(self, access_token: str = "") -> list:
        return await self._user_get("/user/chunithm/player/scores", access_token=access_token)

    async def chu_song_list(self, **params: Any) -> dict:
        """完整曲库默认请求单曲卡所需的音符统计。"""
        if params.get("all"):
            params.setdefault("notes", True)
        return await self._public_get("/chunithm/song/list", "songs", "落雪CHUNITHM歌曲API", **params)

    async def chu_song(self, song_id: int) -> dict:
        return await self._get(f"/chunithm/song/{song_id}")

    async def chu_alias_list(self) -> dict:
        """获取中二别名列表（公共 API）。"""
        return await self._public_get("/chunithm/alias/list", "aliases", "落雪CHUNITHM别名API")

    # ================================================================
    # 游戏资源 URL
    # ================================================================

    @staticmethod
    def mai_jacket_url(song_id: int) -> str:
        return f"{LxnsAPI.MAIMAI_ASSETS}/jacket/{song_id}.png"

    @staticmethod
    def chu_jacket_url(song_id: int) -> str:
        return f"{LxnsAPI.CHUNITHM_ASSETS}/jacket/{song_id}.png"
