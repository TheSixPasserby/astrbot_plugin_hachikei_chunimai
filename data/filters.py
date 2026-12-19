"""两款游戏共用的逐词筛选与谱面匹配。"""

import re
from dataclasses import dataclass, field
from .unified import UnifiedScore, CHU_RANK_THRESHOLDS, compute_dx_stars

# 版牌代号 -> 水鱼 version_labels（同时覆盖旧版英文名与国服 舞萌DX 202x 命名）
_OLD_CLASSIC_VERSIONS = [
    "maimai",
    "maimai PLUS",
    "maimai GreeN",
    "maimai GreeN PLUS",
    "maimai ORANGE",
    "maimai ORANGE PLUS",
    "maimai PiNK",
    "maimai PiNK PLUS",
    "maimai MURASAKi",
    "maimai MURASAKi PLUS",
    "maimai MiLK",
    "maimai MiLK PLUS",
    "maimai FiNALE",
]
VERSION_MAP: dict[str, list[str]] = {
    "真": ["maimai", "maimai PLUS"],
    "超": ["maimai GreeN"],
    "檄": ["maimai GreeN PLUS"],
    "橙": ["maimai ORANGE"],
    "暁": ["maimai ORANGE PLUS"],
    "晓": ["maimai ORANGE PLUS"],
    "桃": ["maimai PiNK"],
    "櫻": ["maimai PiNK PLUS"],
    "樱": ["maimai PiNK PLUS"],
    "紫": ["maimai MURASAKi"],
    "菫": ["maimai MURASAKi PLUS"],
    "堇": ["maimai MURASAKi PLUS"],
    "白": ["maimai MiLK"],
    "雪": ["maimai MiLK PLUS", "MiLK PLUS"],
    "輝": ["maimai FiNALE"],
    "辉": ["maimai FiNALE"],
    "舞": _OLD_CLASSIC_VERSIONS,
    "霸": _OLD_CLASSIC_VERSIONS,
    "熊": ["舞萌DX", "maimai でらっくす"],
    "華": ["舞萌DX", "maimai でらっくす PLUS"],
    "华": ["舞萌DX", "maimai でらっくす PLUS"],
    "爽": ["舞萌DX 2021", "maimai でらっくす Splash"],
    "煌": ["舞萌DX 2021", "maimai でらっくす Splash PLUS"],
    "宙": ["舞萌DX 2022", "maimai でらっくす UNiVERSE"],
    "星": ["舞萌DX 2022", "maimai でらっくす UNiVERSE PLUS"],
    "祭": ["舞萌DX 2023", "maimai でらっくす FESTiVAL"],
    "祝": ["舞萌DX 2023", "maimai でらっくす FESTiVAL PLUS"],
    "双": ["舞萌DX 2024", "maimai でらっくす BUDDiES"],
    "宴": ["舞萌DX 2024", "maimai でらっくす BUDDiES PLUS"],
    "彩": ["舞萌DX 2025", "maimai でらっくす PRiSM"],
    "镜": [
        "舞萌DX 2025",
        "舞萌DX 2026",
        "maimai でらっくす CiRCLE",
        "maimai でらっくす PRiSM PLUS",
        "maimai でらっくすPRiSM PLUS",
    ],
    "丸": [
        "舞萌DX 2026",
        "maimai でらっくす CiRCLE",
        "maimai でらっくすCiRCLE",
        "maimai でらっくす CiRCLE PLUS",
        "maimai でらっくすCiRCLE PLUS",
    ],
    "魔": ["舞萌DX 2026", "舞萌DX 2027", "maimai でらっくす MAGiCAL", "maimai でらっくすMAGiCAL"],
}
VERSION_MAP["环"] = VERSION_MAP["圆"] = VERSION_MAP["丸"]

ALL_VERSIONS = list(dict.fromkeys(v for vs in VERSION_MAP.values() for v in vs))
CHU_VERSIONS = "CHUNITHM|CHUNITHM PLUS|AIR|AIR PLUS|STAR|STAR PLUS|AMAZON|AMAZON PLUS|CRYSTAL|CRYSTAL PLUS|PARADISE|PARADISE LOST|NEW|NEW PLUS|SUN|SUN PLUS|LUMINOUS|LUMINOUS PLUS|VERSE|X-VERSE|X-VERSE-X".split(
    "|"
)
MAI_RANK = dict(
    zip(
        "sss+ sss ss+ ss s+ s aaa aa a bbb bb b c d".split(),
        [100.5, 100, 99.5, 99, 98, 97, 94, 90, 80, 75, 70, 60, 50, 0],
    )
)
CHU_RANK = {k.lower(): v for v, k in CHU_RANK_THRESHOLDS}


@dataclass
class QueryFilter:
    genres: list[str] = field(default_factory=list)
    versions: list[str] = field(default_factory=list)
    version_labels: list[str] = field(default_factory=list)
    charter: str = ""
    diffs: list[int] = field(default_factory=list)
    levels: list[str] = field(default_factory=list)
    ds_min: float | None = None
    ds_max: float | None = None
    chart_type: str = ""
    is_new: bool | None = None
    era: str = ""
    status: list[str] = field(default_factory=list)
    exact_rank: str = ""
    min_rank: str = ""
    dx_stars: int | None = None
    target_ach: float | None = None
    plate_goal: str = ""
    random_pick: bool = False
    ideal: bool = False
    fit_ds: bool = False
    full_pool: bool = False
    include_new: bool = False
    raw: str = ""
    unmatched: list[str] = field(default_factory=list)
    summary: str = ""

    @property
    def has_score_condition(self):
        return bool(
            self.status or self.min_rank or self.exact_rank or self.dx_stars or self.target_ach is not None
        )

    @property
    def has_chart_condition(self):
        return bool(
            self.genres
            or self.version_labels
            or self.diffs
            or self.levels
            or self.ds_min is not None
            or self.chart_type
            or self.charter
            or self.era
            or self.is_new is not None
        )


def _aliases(groups):
    return {a.lower(): v for v, names in groups.items() for a in [v, *names.split()]}


COMMON = {
    "东方Project": "东方 车万 東方project 东方Project",
    "其他游戏": "variety",
    "niconico & VOCALOID": "vocaloid v家 术力口 ボカロ niconico",
}
GENRES = [
    _aliases(
        {
            **COMMON,
            "舞萌": "maimai",
            "流行&动漫": "流行 动漫 二次元 pops&アニメ pops＆アニメ",
            "音击&中二节奏": "音击中二 音击 中二 オンゲキ＆chunithm オンゲキ&chunithm 音击&中二",
            "其他游戏": "variety 烤 pjsk バラエティ",
        }
    ),
    _aliases(
        {
            **COMMON,
            "ORIGINAL": "原创 中二",
            "イロドリミドリ": "彩绿",
            "POPS & ANIME": "流行 动漫 二次元",
            "ゲキマイ": "音击舞萌",
        }
    ),
]
DIFFS = {
    a: i
    for i, group in enumerate(["绿 bas", "黄 adv", "红 exp", "紫 mas", "白 rem", "彩 we"])
    for a in group.split()
}
MOD = {
    "随机": "random_pick",
    "理想": "ideal",
    "拟合": "fit_ds",
    "完整": "full_pool",
    "全": "full_pool",
    "含new": "include_new",
    "带new": "include_new",
}
ART = {
    "maistar": "mai-star",
    "mai-star": "mai-star",
    "哈皮": "はっぴー",
    "小哈皮": "はっぴー",
    "100号": "100号",
    "谱面-100号": "100号",
    "jack": "jack",
    "翠楼屋": "翠楼屋",
    "サファ太": "サファ太",
    "323": "323",
    "柠檬": "レモン",
    "企鹅": "ペンギン",
}
STATES = {
    "寸": "寸",
    "锁": "锁",
    "名刀": "锁",
    "牛逼": "nb",
    "nb": "nb",
    "越级": "低",
    "丢人": "低",
    "fc": "fc",
    "clear": "clear",
    "鸟加": "sss+",
    "sssp": "sss+",
    "鸟": "sss",
}
MAI = {
    "理论": "app",
    "ap+": "app",
    "大将": "sss+",
    "将": "sss",
    "极": "fc",
    "極": "fc",
    "神": "ap",
    "ap": "ap",
    "舞舞": "fdx",
    "fdx": "fdx",
    "fdx+": "fdx+",
    "霸": "clear",
}
CHU = {
    "alljusticecritical": "ajc",
    "alljustice": "aj",
    "fullcombo": "fc",
    "理论": "ajc",
    "全连": "fc",
    "通关": "clear",
    **{a: a for a in "ajc aj fullchain hard brave absolute catastrophy".split()},
}


def _parse(text, chu):
    q = QueryFilter(raw=text)
    if len(text) > 256:
        q.unmatched = [text[:32] + "…"]
        return q
    s = text.strip().lower()
    ranks = CHU_RANK if chu else MAI_RANK
    states = {**STATES, **(CHU if chu else MAI)}
    diffs = {k: v for k, v in DIFFS.items() if v < 4 or (v == 5) == chu}
    if chu:
        diffs.update(黑=4, ult=4, ultima=4)
    versions = {v.lower(): v for v in CHU_VERSIONS} if chu else {k: k for k in VERSION_MAP}
    genres = GENRES[chu]
    other = (
        {}
        if chu
        else {
            "标准": "sd",
            "sd": "sd",
            "dx谱": "dx",
            "dx": "dx",
            "旧框": "old_cab",
            "dx框": "dx_cab",
            "dx代": "dx_cab",
            "新歌": True,
            "新版本": True,
            "new": True,
            "旧版本": False,
            "旧曲": False,
        }
    )
    words = set(genres) | set(diffs) | set(versions) | set(states) | set(MOD) | set(other) | set(ART)
    words.update(list(ranks)[:7])
    words.update(prefix + r for prefix in ("纯", "仅") for r in ranks)
    tokens = sorted(words, key=len, reverse=True)
    labels = []
    # 长词优先，紫/白默认表示难度，带代或版牌后缀时识别为版本。
    while s:
        m = re.match(r"100号|谱师[:：]\S+|dx202[0-7]|\d+(?:\.\d+)?%|\d+\.\d+(?:-\d+\.\d+)?|[1-5]星|\d+\+?", s)
        w = m[0] if m else next((x for x in tokens if s.startswith(x)), "")
        if not chu and s.startswith("霸者"):
            q.versions.append("霸")
            q.version_labels.extend(VERSION_MAP["霸"])
            q.plate_goal = "者"
            q.status.append("clear")
            labels.append("霸者")
            s = s[2:].lstrip()
            continue
        if not chu and s.startswith("舞舞舞"):
            w = "舞"
        if not w:
            q.unmatched.append(s[0])
            s = s[1:].lstrip()
            continue
        s = s[len(w) :]
        label = w
        if w.startswith(("谱师:", "谱师：")):
            q.charter = w[3:]
        elif w in ART:
            q.charter = ART[w]
        elif w in genres:
            q.genres.append(genres[w])
        elif w in MOD:
            setattr(q, MOD[w], True)
        elif w in other:
            value = other[w]
            if isinstance(value, bool):
                q.is_new = value
            elif value in ("sd", "dx"):
                q.chart_type = value
            else:
                q.era = value
        elif w in versions and (
            w not in diffs
            and w != "霸"
            or s.startswith(("代", "将", "大将", "极", "極", "神", "舞舞", "霸"))
            or w in diffs
            and q.versions
            and not s.startswith("谱")
        ):
            q.versions.append(versions[w])
            q.version_labels.extend([versions[w]] if chu else VERSION_MAP[w])
            if s.startswith("代"):
                s = s[1:]
                label += "代"
        elif w in diffs:
            q.diffs.append(diffs[w])
            if s.startswith("谱"):
                s = s[1:]
                label += "谱"
        elif w in states or w in ranks:
            v = states.get(w, w)
            if w in "将 极 極 神 舞舞 霸 大将".split():
                q.plate_goal = w.replace("極", "极")
            if v in ranks:
                if not q.min_rank or ranks[v] > ranks[q.min_rank]:
                    q.min_rank = v
            else:
                q.status.append(v)
        elif w[0] in "纯仅":
            q.exact_rank = w[1:]
        elif w.startswith("dx") and not chu:
            q.era = w
        elif w.endswith("星") and not chu:
            q.dx_stars = int(w[0])
        elif w.endswith("%") and not chu:
            q.target_ach = float(w[:-1])
        elif chu and w.isdigit() and 6 <= len(w) <= 7:
            q.target_ach = int(w)
        elif "." in w and not w.endswith("%"):
            ends = w.split("-")
            q.ds_min = float(ends[0])
            q.ds_max = float(ends[-1])
        elif re.fullmatch(r"(?:1[0-5]|[1-9])\+?", w):
            q.levels.append(w)
        else:
            q.unmatched.append(w)
            s = s.lstrip()
            continue
        labels.append(label)
        s = s.lstrip()
    q.summary = " · ".join(labels)
    return q


def parse_mai_filter(text: str) -> QueryFilter:
    text = text.translate(str.maketrans("覇鏡環圓曉桜雙將", "霸镜环圆晓樱双将"))
    q = _parse(text, False)
    # 国服实绩按年度统计，普通版本搜索仍兼容历史曲库的跨年标签。
    years = {"镜": "2025", "彩": "2026", "丸": "2027", "环": "2027", "圆": "2027"}
    if q.plate_goal and len(q.versions) == 1 and q.versions[0] in years:
        q.version_labels = [v for v in q.version_labels if not v.startswith("舞萌DX ")]
        q.version_labels.append("舞萌DX " + years[q.versions[0]])
    return q


def parse_chu_filter(text: str) -> QueryFilter:
    return _parse(text, True)


def chu_version(v):
    if str(v).isdigit():
        n = int(v)
        if n >= 20000:
            n = 12 + (n - 20000) // 500
        elif n >= 10000:
            n = (n - 10000) // 500
        if 0 <= n < len(CHU_VERSIONS):
            return CHU_VERSIONS[n]
    return str(v).upper()


def _matches(q, i, level, ds, genre, version, charter, new, kind, chu):
    g = GENRES[chu].get(genre.lower(), genre)
    if q.genres and not any(
        x.lower() == g.lower() or x.startswith("niconico") and "niconico" in g.lower() for x in q.genres
    ):
        return False
    if q.era:
        classic = version in _OLD_CLASSIC_VERSIONS or version == "MiLK PLUS"
        if q.era in ("old_cab", "dx_cab"):
            if classic != (q.era == "old_cab"):
                return False
        else:
            year = q.era[2:]
            cn = "舞萌DX" if year == "2020" else "舞萌DX " + year
            if version.startswith("舞萌DX"):
                if version != cn and version != "舞萌DX " + year:
                    return False
            elif not any(version in vs and cn in vs for vs in VERSION_MAP.values()):
                return False
    return (
        (not q.version_labels or version in q.version_labels)
        and (not q.diffs or i in q.diffs)
        and (not q.levels or level in q.levels)
        and (q.ds_min is None or ds >= q.ds_min)
        and (q.ds_max is None or ds <= q.ds_max)
        and (not q.chart_type or kind.lower() == q.chart_type)
        and (q.is_new is None or q.is_new == new)
        and (
            not q.charter
            or any(
                alias.lower() in (charter or "").lower()
                for alias in [q.charter, *(k for k, v in ART.items() if v == q.charter)]
            )
        )
    )


def match_mai_chart(q, m, i):
    b = m.basic_info
    return _matches(
        q,
        i,
        m.level[i],
        m.ds[i],
        b.genre,
        b.version,
        m.charts[i].charter if i < len(m.charts) else "",
        b.is_new,
        m.type,
        False,
    )


def match_chu_chart(q, m, i):
    d = next((d for d in m.difficulties if d["difficulty"] == i), {})
    v = chu_version(d.get("version") or m.version)
    return _matches(
        q,
        i,
        d.get("level"),
        d.get("level_value") or 0,
        m.genre,
        v,
        d.get("note_designer") or d.get("charter"),
        v == CHU_VERSIONS[-1],
        "",
        True,
    )


def _score(q, s, chu):
    a = (s.score if chu else s.achievements) or 0
    ranks = CHU_RANK if chu else MAI_RANK
    if q.min_rank and a < ranks[q.min_rank]:
        return False
    if q.exact_rank and next((r for r, v in ranks.items() if a >= v), "") != q.exact_rank:
        return False
    if q.target_ach is not None and a > q.target_ach:
        return False
    if q.dx_stars and compute_dx_stars(s.dx_score, s.max_dx_score) != q.dx_stars:
        return False
    fc = (s.full_combo or s.fc).lower()
    for x in q.status:
        if x in ("寸", "锁"):
            gap = (500 if x == "寸" else 200) if chu else (0.1 if x == "寸" else 0.05)
            if not any(t - gap <= a < t for t in list(ranks.values())[: 5 if chu else 6]):
                return False
        elif x == "nb":
            if not (
                a >= ranks["sss" if chu else "sss+"] and (s.ds or 0) >= 13.5 or not chu and s.rating >= 300
            ):
                return False
        elif x == "低":
            if a >= (950000 if chu else 95):
                return False
        elif chu:
            if not {
                "ajc": fc == "alljusticecritical" or a == 1010000,
                "aj": fc in ("alljusticecritical", "alljustice"),
                "fc": fc in ("fullcombo", "alljusticecritical", "alljustice"),
                "fullchain": s.full_chain.startswith("fullchain"),
                "clear": s.clear not in ("", "failed"),
            }.get(x, s.clear == x):
                return False
        elif not {
            "app": fc == "app" or a >= 100.9999,
            "ap": fc in ("ap", "app"),
            "fc": fc in ("fc", "fcp", "ap", "app"),
            "fdx": s.fs in ("fsd", "fsdp"),
            "fdx+": s.fs == "fsdp",
            "clear": a >= 80,
        }.get(x, False):
            return False
    return True


def match_mai_score(q: QueryFilter, s: UnifiedScore) -> bool:
    return _score(q, s, False)


def match_chu_score(q: QueryFilter, s: UnifiedScore) -> bool:
    return _score(q, s, True)


def filter_help_text(game: str) -> str:
    return (
        "随心配条件速查 · 同类谱面条件可并列，成绩条件须同时满足\n分类 / 版本 / 难度 / 等级 / 定数 / 谱师:名字\n寸 锁 理论 FC 鸟加 纯sss 仅ss 牛逼 丢人\n随机 理想 全 含new\n"
        + (
            "黑谱 彩谱 AJ AJC fullchain hard · 例 SUN PLUS紫谱14+、aj50"
            if game == "chunithm"
            else "旧框 dx框 标准 新歌 拟合 将 极 神 舞舞 大将 1星~5星\n例 东方红谱13+、晓将、13.5-14.0、术力口紫谱分数列表 2"
        )
    )
