"""落雪公开实绩牌子目录快照及双游戏完成表标题。"""

import re
import unicodedata

from .filters import parse_chu_filter

_OFFICIAL = {
    "maimai でらっくす": 11,
    "真極": 6101,
    "真神": 6102,
    "真舞舞": 6103,
    "超極": 6104,
    "超将": 6105,
    "超神": 6106,
    "超舞舞": 6107,
    "檄極": 6108,
    "檄将": 6109,
    "檄神": 6110,
    "檄舞舞": 6111,
    "橙極": 6112,
    "橙将": 6113,
    "橙神": 6114,
    "橙舞舞": 6115,
    "暁極": 6116,
    "暁将": 6117,
    "暁神": 6118,
    "暁舞舞": 6119,
    "桃極": 6120,
    "桃将": 6121,
    "桃神": 6122,
    "桃舞舞": 6123,
    "櫻極": 6124,
    "櫻将": 6125,
    "櫻神": 6126,
    "櫻舞舞": 6127,
    "紫極": 6128,
    "紫将": 6129,
    "紫神": 6130,
    "紫舞舞": 6131,
    "菫極": 6132,
    "菫将": 6133,
    "菫神": 6134,
    "菫舞舞": 6135,
    "白極": 6136,
    "白将": 6137,
    "白神": 6138,
    "白舞舞": 6139,
    "雪極": 6140,
    "雪将": 6141,
    "雪神": 6142,
    "雪舞舞": 6143,
    "輝極": 6144,
    "輝将": 6145,
    "輝神": 6146,
    "輝舞舞": 6147,
    "覇者": 6148,
    "舞極": 6149,
    "舞将": 6150,
    "舞神": 6151,
    "舞舞舞": 6152,
    "熊極": 55101,
    "熊将": 55102,
    "熊神": 55103,
    "熊舞舞": 55104,
    "華極": 109101,
    "華将": 109102,
    "華神": 109103,
    "華舞舞": 109104,
    "真皆伝": 150051,
    "爽極": 159101,
    "爽将": 159102,
    "爽神": 159103,
    "爽舞舞": 159104,
    "煌極": 209101,
    "煌将": 209102,
    "煌神": 209103,
    "煌舞舞": 209104,
    "はっぴー（ゆにばーす）": 209502,
    "真初段": 250051,
    "真二段": 250052,
    "真三段": 250053,
    "真四段": 250054,
    "真五段": 250055,
    "真六段": 250056,
    "真七段": 250057,
    "真八段": 250058,
    "真九段": 250059,
    "真十段": 250060,
    "宙極": 259101,
    "宙将": 259102,
    "宙神": 259103,
    "宙舞舞": 259104,
    "星極": 309101,
    "星将": 309102,
    "星神": 309103,
    "星舞舞": 309104,
    "祭極": 359101,
    "祭将": 359102,
    "祭神": 359103,
    "祭舞舞": 359104,
    "祝極": 409101,
    "祝将": 409102,
    "祝神": 409103,
    "祝舞舞": 409104,
    "ねこCOOL": 409501,
    "ウーパールーパー": 409502,
    "みんないるよ": 409503,
    "まいまいネ申": 409504,
    "業界に\"ゲキシン\"が走る卵焼き": 409505,
    "USM二人三脚": 409506,
    "大量ねこクローン": 409507,
    "ぐるん": 409508,
    "ペンギン": 409509,
    "裏皆伝": 450051,
    "♡でらっくま♡": 458001,
    "♡乙姫♡": 458011,
    "♡ラズ♡": 458012,
    "♡シフォン♡": 458013,
    "♡ソルト♡": 458014,
    "♡しゃま♡": 458015,
    "♡みるく♡": 458016,
    "♡らいむっくま＆れもんっくま♡": 458017,
    "♡乙姫（すぷらっしゅ）♡": 458018,
    "♡しゃま（ゆにばーす）♡": 458019,
    "♡みるく（ゆにばーす）♡": 458020,
    "♡ちびみるく♡": 458021,
    "♡百合咲 ミカ♡": 458022,
    "♡ラズ（ふぇすてぃばる）♡": 458023,
    "♡シフォン（ふぇすてぃばる）♡": 458024,
    "♡ソルト（ふぇすてぃばる）♡": 458025,
    "♡黒姫♡": 458026,
    "♡乙姫（ばでぃーず）♡": 458028,
    "♡らいむっくま＆れもんっくま（ばでぃーず）♡": 458029,
    "♡ラズ（ばでぃーず）♡": 458030,
    "双極": 459101,
    "双将": 459102,
    "双神": 459103,
    "双舞舞": 459104,
    "Swift Swing": 459501,
    "WEC2024 公开组全国冠军": 507001,
    "WEC2024 女子组全国冠军": 507002,
    "WEC2024 巅峰挑战者": 507003,
    "WEC2024 海选赛第一名（东部）": 507004,
    "WEC2024 海选赛第一名（西部）": 507005,
    "WEC2024 海选赛第一名（南部）": 507006,
    "WEC2024 海选赛第一名（北部）": 507007,
    "WEC2024 海选赛第一名（中部）": 507008,
    "♡ソルト（ぷりずむ）♡": 508001,
    "宴極": 509101,
    "宴将": 509102,
    "宴神": 509103,
    "宴舞舞": 509104,
    "QuiQ": 509501,
    "WEC2025 公开组全国冠军": 557001,
    "WEC2025 女子组全国冠军": 557002,
    "WEC2025 巅峰挑战者": 557003,
    "WEC2025 海选赛第一名（南部）": 557004,
    "WEC2025 海选赛第一名（东部）": 557005,
    "WEC2025 海选赛第一名（北部）": 557006,
    "WEC2025 海选赛第一名（西部）": 557007,
    "WEC2025 海选赛第一名（中部）": 557008,
    "WEC2025 预选赛第一名（南部）": 557009,
    "WEC2025 预选赛第一名（东部）": 557010,
    "WEC2025 预选赛第一名（北部）": 557011,
    "WEC2025 预选赛第一名（西部）": 557012,
    "WEC2025 预选赛第一名（中部）": 557013,
    "♡みるく（ぷりずむ）♡": 558032,
    "♡リズ♡": 558034,
    "鏡極": 559101,
    "鏡将": 559102,
    "鏡神": 559103,
    "鏡舞舞": 559104,
    "Divide et impera!（ソルト）": 559501,
    "Divide et impera!（みるく）": 559502,
    "WEC2026 全国冠军": 607001,
    "WEC2026 巅峰之证": 607002,
    "♡シフォン（さーくる）♡": 608035,
    "彩極": 609101,
    "彩将": 609102,
    "彩神": 609103,
    "彩舞舞": 609104,
    "はっぴー（さーくる）": 609501,
    "♡しゃま（さーくる）♡": 658036,
    "False Amber (from the Black Bazaar, Or by A Kervan Trader from the Lands Afar, Or Buried Beneath the Shifting Sands That Lead Everywhere but Nowhere)": 659501,
    "环極": 659101,
    "环将": 659102,
    "环神": 659103,
    "环舞舞": 659104,
    "圆極": 709101,
    "圆将": 709102,
    "圆神": 709103,
    "圆舞舞": 709104
}

_VARIANTS = ("極极", "将將", "暁晓曉", "櫻樱桜", "菫堇", "輝辉", "覇霸", "華华",
             "鏡镜", "双雙", "环丸環", "圆圓")
_NORMALIZE = str.maketrans({c: group[0] for group in _VARIANTS for c in group})
MAI_VERSION_PLATE_IDS: dict[str, int] = dict(_OFFICIAL)
for name, pid in _OFFICIAL.items():
    if len(name) <= 3:
        for group in _VARIANTS:
            if name[0] in group:
                for prefix in group:
                    MAI_VERSION_PLATE_IDS[prefix + name[1:]] = pid
for name, pid in list(MAI_VERSION_PLATE_IDS.items()):
    if name.endswith(("極", "将")):
        MAI_VERSION_PLATE_IDS[name[:-1] + ("极" if name[-1] == "極" else "將")] = pid


def catalog_key(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip().casefold().translate(_NORMALIZE)


def resolve_mai_plate_id(query_text: str, *, versions: list[str] | None = None,
                         plate_goal: str = "") -> tuple[int | None, str]:
    name = re.sub(r"(未完成表|完成表|进度表?)$", "", query_text.strip()).strip()
    if name not in MAI_VERSION_PLATE_IDS and versions and len(versions) == 1:
        name = versions[0] + {"大将": "将", "霸": "者"}.get(plate_goal, plate_goal)
    pid = MAI_VERSION_PLATE_IDS.get(name)
    return (pid, name) if pid else (None, "")


def resolve_chu_trophy_banner(query_text: str, *, versions: list[str] | None = None,
                              goal: str = "", level_range: tuple | None = None) -> tuple[str, str]:
    q = parse_chu_filter(query_text)
    versions = versions or q.versions
    levels = list(map(str, level_range or q.levels))
    if not levels and q.ds_min is not None:
        levels = [str(q.ds_min), str(q.ds_max)]
    scope = " / ".join(versions) or "–".join(dict.fromkeys(levels)) or "CHUNITHM"
    goal = (goal or next(iter(q.status), "") or q.exact_rank or q.min_rank).lower()
    goal = {"理论": "ajc", "alljusticecritical": "ajc", "alljustice": "aj",
            "fullcombo": "fc", "全连": "fc", "通关": "clear"}.get(goal, goal)
    tier = {"ajc": "rainbow", "aj": "platinum", "sss+": "platinum", "sss": "gold",
            "fc": "gold", "ss+": "silver", "ss": "silver", "s+": "silver", "s": "silver"}
    label = f"ALL {goal.upper()} 进度" if goal else ("版本完成表" if versions else "完成表")
    return f"[{scope}] {label}", tier.get(goal, "copper")


def search_catalog(items: list[dict], keyword: str, limit: int = 20) -> list[dict]:
    key = catalog_key(keyword)
    exact, names, descriptions = [], [], []
    for item in items:
        name = catalog_key(item["name"])
        if key == str(item["id"]):
            return [item]
        if key == name:
            exact.append(item)
        elif key in name:
            names.append(item)
        elif key in catalog_key(item.get("description") or ""):
            descriptions.append(item)
    return (exact or names + descriptions)[:limit]


def supplement_mai_catalog(items: list[dict]) -> list[dict]:
    """补齐落雪尚未列出的实绩牌，保留线上描述及顺序。"""
    seen = {int(item["id"]) for item in items}
    return items + [{"id": pid, "name": name, "genre": "実績"}
                    for name, pid in _OFFICIAL.items() if pid not in seen]
