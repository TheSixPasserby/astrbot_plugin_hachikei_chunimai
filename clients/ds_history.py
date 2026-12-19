"""公开定数快照下载，不携带查分器凭据。"""

from ..core.http import BaseHTTPClient

_URLS = {
    "maimai": "https://raw.githubusercontent.com/Dale2003/maimaiinfo/main/static/dschange.json",
    "chunithm": "https://raw.githubusercontent.com/zvuc/otoge-db/master/chunithm/data/music-ex.json",
}


class DSHistoryClient(BaseHTTPClient):
    async def fetch(self, game: str):
        session = await self._get_session()
        async with session.get(_URLS[game], proxy=self.http_proxy) as response:
            response.raise_for_status()
            return await self._read_json(response, service_name=game)
