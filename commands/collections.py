"""共享落雪公开称号、头像和角色目录。"""

from time import monotonic

from ..data.plates import catalog_key


async def find_collection(owner, game, keyword, *, trophies=False, picker=False):
    chu = game == "chunithm"
    kind = "trophies" if trophies else ("characters" if chu else "icons")
    if not hasattr(owner, "_collection_cache"):
        owner._collection_cache = {}
    cache = owner._collection_cache
    expiry, items = cache.get((game, kind), (0, []))
    if monotonic() >= expiry:
        if trophies:
            fetch = owner.lxns.chu_trophy_list if chu else owner.lxns.mai_trophy_list
        else:
            fetch = owner.lxns.chu_character_list if chu else owner.lxns.mai_icon_list
        try:
            items = (await fetch())[kind]
            cache[game, kind] = (monotonic() + 3600, items)
        except Exception:
            if not items:
                raise
    key = catalog_key(keyword)
    if not key:
        return items
    matches = [item for item in items if key == str(item["id"]) or key in catalog_key(item["name"])]
    if picker:
        return [item for item in matches if key == catalog_key(item["name"])] or matches
    return matches
