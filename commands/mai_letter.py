"""按群进行的舞萌曲名猜谜。"""

from dataclasses import dataclass, field
import random
import re

from ..core.event import group_id, is_group_message, plain_result
from ..core.logging import get_logger
from ..core.pending import PendingManager
from ..data.filters import match_mai_chart, parse_mai_filter

logger = get_logger(__name__)
TIMEOUT = 600


@dataclass
class Round:
    songs: list
    opened: list[str] = field(default_factory=list)
    solved: set[int] = field(default_factory=set)

    def mask(self, title):
        return "".join("*" if c.isalnum() and c.casefold() not in self.opened else c for c in title)

    def board(self, final=False):
        rows = []
        for i, song in enumerate(self.songs, 1):
            if i in self.solved or final:
                state = "✅ 已揭露" if i in self.solved else "未解出"
                rows.append(f"{i}. {song.title} (ID {song.id}) {state}")
            else:
                rows.append(f"{i}. {self.mask(song.title)}")
        rows.append(f"已解出 {len(self.solved)}/{len(self.songs)}，剩余 {len(self.songs)-len(self.solved)} 首")
        if self.opened and not final:
            rows.append("已开字符：" + " ".join(self.opened))
        return "\n".join(rows)


class LetterGameService:
    def __init__(self, runtime):
        self.rt = runtime
        self.games = PendingManager[Round]()

    def has_active(self, gid):
        return self.games.has(gid)

    def cancel_all(self):
        self.games.cancel_all()

    async def start(self, event):
        gid = group_id(event)
        if not is_group_message(event):
            yield plain_result(event, "请在群聊中玩开字母。")
            return
        if not self.rt.is_guess_enabled(event):
            yield plain_result(event, "本群已关闭猜歌。")
            return
        if self.has_active(gid):
            yield plain_result(event, "本群已有开字母游戏进行中，请继续或发送「不玩了」。")
            return
        mgr = self.rt.music_data
        args = event.get_message_str().split(maxsplit=1)
        if len(args) == 2:
            q = parse_mai_filter(args[1])
            if q.unmatched or q.has_score_condition or not q.has_chart_condition:
                yield plain_result(event, "请使用曲库条件，例如「舞萌开字母 东方」或「舞萌开字母 14」。")
                return
            pool = [m for m in mgr.music_list if any(match_mai_chart(q, m, i) for i in range(len(m.level)))]
        else:
            pool = mgr.guess_data
            if len({str(m.id) for m in pool}) < 8:
                pool = mgr.music_list
        songs = list({str(m.id): m for m in pool}.values())
        if not songs:
            yield plain_result(event, "没有匹配的曲目，请检查曲库或更换条件。")
            return
        game = Round(random.sample(songs, min(8, len(songs))))

        async def timeout():
            try:
                await event.send(plain_result(event, "开字母时间到！\n" + game.board(True)))
            except Exception:
                logger.exception("发送开字母结算失败")

        self.games.start(gid, game, TIMEOUT, timeout)
        yield plain_result(event, "舞萌开字母 · 限时 10 分钟\n" + game.board() +
                           "\n开字母 <单字符> / 开歌 <序号> <歌名或别名或ID> / 不玩了")

    async def play(self, event, action, arg=""):
        gid = group_id(event)
        if not is_group_message(event) or not (game := self.games.peek(gid)):
            return
        arg = arg.strip()
        if action == "stop":
            self.games.pop(gid)
            yield plain_result(event, "本局结束！\n" + game.board(True))
            return
        if action == "letter":
            if len(arg) != 1 or not arg.isalnum():
                yield plain_result(event, "请只输入单个字母、数字、汉字或假名。")
                return
            key = arg.casefold()
            if key in game.opened:
                yield plain_result(event, "已经开过了。已开字符：" + " ".join(game.opened))
                return
            game.opened.append(key)
            hits = 0
            for i, song in enumerate(game.songs, 1):
                if i in game.solved:
                    continue
                hits += sum(c.casefold() == key for c in song.title)
                if all(not c.isalnum() or c.casefold() in game.opened for c in song.title):
                    game.solved.add(i)
            msg = f"「{arg}」命中 {hits} 次！"
        else:
            match = re.fullmatch(r"#?(\d+)\s+(.+)", arg)
            if not match or len(match[1]) > 4 or not 1 <= int(match[1]) <= len(game.songs):
                yield plain_result(event, f"用法：开歌 <序号 1..{len(game.songs)}> <歌名或别名或ID>")
                return
            i = int(match[1])
            if i in game.solved:
                yield plain_result(event, "这首已经解出了。")
                return
            song = game.songs[i-1]
            answers = [song.title, str(song.id), *self.rt.music_data.get_aliases_for_music(song.id)]
            if match[2].strip().casefold() not in {a.strip().casefold() for a in answers}:
                yield plain_result(event, "猜错了，再试试吧！")
                return
            game.solved.add(i)
            msg = "答对了！"
        done = len(game.solved) == len(game.songs)
        if done:
            self.games.pop(gid)
            msg += " 全部通关！"
        yield plain_result(event, msg + "\n" + game.board(done))
