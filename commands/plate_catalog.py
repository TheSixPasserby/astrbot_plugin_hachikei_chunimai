"""查询与外观设置共用的公开牌子目录。"""

from time import monotonic

from ..data.plates import resolve_mai_plate_id, search_catalog, supplement_mai_catalog


async def find_plates(owner, game, keyword):
    chu = game == "chunithm"
    if not hasattr(owner, "_plate_catalog"):
        owner._plate_catalog = {}
    expiry, items = owner._plate_catalog.get(game, (0, []))
    if monotonic() >= expiry:
        try:
            fetch = owner.lxns.chu_plate_list if chu else owner.lxns.mai_plate_list
            rows = (await fetch())["plates"]
            if not rows:
                raise ValueError("空目录")
            # 实绩目录还附带整套歌曲明细，浏览只缓存展示所需字段。
            rows = [{key: row.get(key) for key in ("id", "name", "genre", "description")}
                    for row in rows if isinstance(row.get("id"), int) and row.get("name")]
            items = rows if chu else supplement_mai_catalog(rows)
            owner._plate_catalog[game] = (monotonic()+3600, items)
        except Exception:
            if not items and not chu:
                items = supplement_mai_catalog([])
            owner._plate_catalog[game] = (monotonic()+60, items)
    if not chu:
        pid, _ = resolve_mai_plate_id(keyword)
        if pid:
            keyword = str(pid)
    return search_catalog(items, keyword, len(items))
