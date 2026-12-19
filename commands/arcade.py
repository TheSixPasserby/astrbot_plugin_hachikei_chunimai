"""群机厅管理与报数。"""

from datetime import datetime
import re

from ..core.event import group_id, is_group_message, plain_result
from ..core.utils import now_cn

USAGE = """排卡管理 添加机厅 <机厅名> [别名1 别名2 ...]
排卡管理 删除机厅 <机厅名>
排卡管理 查看别名 <机厅名>
排卡管理 添加别名 <机厅名> <别名>
排卡管理 删除别名 [机厅名] <别名>
发送 j 查看全部，例：立丰几、立丰10、立丰++、立丰-2。"""


def _line(name, row):
    stamp = "暂无报数"
    if row["updated_at"]:
        now = now_cn()
        when = datetime.fromtimestamp(row["updated_at"], now.tzinfo)
        stamp = when.strftime("%H:%M")
        if when.date() != now.date():
            stamp += "（非今日数据）"
    return f"{name} · {row['count']} 人 · {stamp} · 别名：{'、'.join(row['aliases']) or '无'}"


class ArcadeService:
    def __init__(self, store):
        self.store = store

    async def query(self, event):
        if not is_group_message(event):
            yield plain_result(event, "请在群聊中查询排卡。")
            return
        rows = self.store.list_arcades(group_id(event))
        text = "\n".join(_line(r["name"], r) for r in rows)
        yield plain_result(event, text or "本群暂无机厅。发送「添加机厅 立丰 lf」后用「立丰几」查询。")

    async def manage(self, event, shortcut=None):
        if not is_group_message(event):
            yield plain_result(event, "请在群聊中管理排卡。")
            return
        gid = group_id(event)
        args = event.get_message_str().split()[1:]
        if shortcut:
            args.insert(0, shortcut)
        match args:
            case ["添加机厅", name, *aliases]:
                _, msg = await self.store.add_arcade(gid, name, aliases)
            case ["删除机厅", name]:
                _, msg = await self.store.remove_arcade(gid, name)
            case ["查看别名", name]:
                found = self.store.resolve(gid, name)
                msg = _line(*found) if found else "未找到机厅。"
            case ["添加别名", name, alias]:
                _, msg = await self.store.add_alias(gid, name, alias)
            case ["删除别名", alias]:
                _, msg = await self.store.remove_alias(gid, alias)
            case ["删除别名", name, alias]:
                _, msg = await self.store.remove_alias(gid, alias, name)
            case _:
                msg = USAGE
        yield plain_result(event, msg)

    async def try_nlp(self, event):
        if not is_group_message(event):
            return
        gid = group_id(event)
        rows = self.store.list_arcades(gid)
        if not rows:
            return
        text = event.get_message_str().strip().casefold()
        if text == "j":
            async for result in self.query(event):
                yield result
            return
        names = [(n.casefold(), r) for r in rows for n in [r["name"], *r["aliases"]]]
        for prefix, row in sorted(names, key=lambda pair: -len(pair[0])):
            if not text.startswith(prefix):
                continue
            tail = text[len(prefix):].strip()
            name = row["name"]
            if tail in ("几", "几人", "多少人"):
                yield plain_result(event, _line(name, row))
                return
            if not re.fullmatch(r"[0-9]{1,2}|[+-][0-9]+|\+\+|--", tail):
                continue
            if tail in ("++", "--"):
                tail = tail[0] + "1"
            if tail.startswith(("+", "-")):
                amount = int(tail[1:].lstrip("0")[:3] or "0")
                value = amount if tail[0] == "+" else -amount
                update = self.store.delta_count
            else:
                value = int(tail)
                update = self.store.set_count
            result = await update(gid, name, value, str(event.get_sender_id()))
            if result:
                yield plain_result(event, f"{name} 当前 {result[1]} 人")
            return
