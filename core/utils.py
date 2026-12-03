"""纯函数工具库与通用常量：格式化、ID 映射、难度解析、范围解析、代理规范化。"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

# maimai 难度标签（索引 0..4）
MAIMAI_DIFF_LABELS = ["BASIC", "ADVANCED", "EXPERT", "MASTER", "RE:MASTER"]
DIFF_LABEL_TO_INDEX: dict[str, int] = {"绿": 0, "黄": 1, "红": 2, "紫": 3, "白": 4}
DIFF_INDEX_TO_LABEL: dict[int, str] = {v: k for k, v in DIFF_LABEL_TO_INDEX.items()}

_DIFF_INPUT_MAP: dict[str, int] = {
    "绿": 0, "basic": 0, "bas": 0,
    "黄": 1, "advanced": 1, "adv": 1,
    "红": 2, "expert": 2, "exp": 2,
    "紫": 3, "master": 3, "mas": 3,
    "白": 4, "remaster": 4, "re:master": 4, "remas": 4, "re": 4,
}

_FC_MAP: dict[str, str] = {
    "app": "AP+", "ap": "AP", "fcp": "FC+", "fc": "FC",
    "fsdp": "FDX+", "fsd": "FDX", "fsp": "FS+", "fs": "FS", "sync": "SYNC",
}

_RATE_MAP: dict[str, str] = {
    "sssp": "SSS+", "sss": "SSS", "ssp": "SS+", "ss": "SS",
    "sp": "S+", "s": "S", "aaa": "AAA", "aa": "AA", "a": "A",
    "bbb": "BBB", "bb": "BB", "b": "B", "c": "C", "d": "D",
}

_RANGE_RE = re.compile(r"^([\d.]+)(?:\s*[-~]\s*([\d.]+))?$")
_CN_TZ = timezone(timedelta(hours=8))


def fmt_fc(fs: str | None) -> str:
    """格式化 FC/FS 标签：fcp -> FC+, app -> AP+, fsdp -> FDX+ 等。"""
    if not fs:
        return "-"
    return _FC_MAP.get(fs.lower(), fs.upper())


def fmt_rate(rate: str | None) -> str:
    """格式化评级标签：sssp -> SSS+ 等。"""
    if not rate:
        return "-"
    return _RATE_MAP.get(rate.lower(), rate.upper())


def parse_diff_index(raw: str | None, *, default: int | None = 3) -> int | None:
    """把中英文难度名或数字索引解析为 0..4。无法识别时返回 default。"""
    if not raw:
        return default
    key = raw.strip().lower()
    if key in _DIFF_INPUT_MAP:
        return _DIFF_INPUT_MAP[key]
    try:
        idx = int(key)
        if 0 <= idx <= 4:
            return idx
    except ValueError:
        pass
    return default


def parse_range(text: str) -> tuple[float, float] | None:
    """解析单个数值或 ``a-b`` / ``a~b`` 区间。非法或反向区间按原顺序规范为 ``(min, max)``。"""
    m = _RANGE_RE.match(text.strip())
    if not m:
        return None
    low = float(m.group(1))
    high = float(m.group(2)) if m.group(2) else low
    return (min(low, high), max(low, high))


def lxns_id_to_df(lxns_id: int, song_type: str = "dx") -> int:
    """Lxns maimai 4 位 ID → DivingFish 5 位 ID。

    仅 DX 谱面在水鱼使用 ``lxns_id + 10000``；Standard 谱面（``standard`` / ``std`` / ``sd``）
    与落雪同号（< 10000），已 >= 10000 的 ID 保持不变。
    """
    stype = (song_type or "").lower()
    if stype in ("standard", "std", "sd"):
        return lxns_id
    return lxns_id + 10000 if lxns_id < 10000 else lxns_id


def df_id_to_lxns(df_id: int) -> int:
    """DivingFish 5 位 ID → Lxns 4 位 ID。"""
    return df_id - 10000 if df_id >= 10000 else df_id


def qq_hash(qq: str) -> int:
    """将用户标识稳定哈希为整数（用于每日运势种子）。"""
    h = hashlib.md5(qq.encode()).hexdigest()
    return int(h[:8], 16)


def now_cn() -> datetime:
    """获取东八区当前时间。"""
    return datetime.now(_CN_TZ)


def secure_choice(items: list) -> Any:
    """密码学安全的随机元素选取。"""
    return items[secrets.randbelow(len(items))]


def make_proxy(url: str | None) -> str | None:
    """把配置里的代理地址规范化，供 aiohttp 的 ``proxy=`` 使用。

    - ``None`` / ``""`` / 空白 → 返回 ``None``（直连）。
    - ``host`` / ``host:port`` → 补全 ``http://`` 前缀。
    - 已含 ``scheme://`` → 原样返回。
    """
    if not url:
        return None
    url = url.strip()
    if not url:
        return None
    if "://" not in url:
        url = "http://" + url
    return url
