"""帮助菜单 — HELP_SECTIONS 作为唯一数据源，动态生成文本和图片帮助。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..core.event import image_result, markdown_result
from .score_common import render_image_async

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent

HELP_SECTIONS: dict[str, dict] = {
    "maimai_score": {
        "emoji": "📊",
        "title": "maimai DX 查分",
        "commands": [
            {"cmd": "maib50", "alias": "b50", "desc": "Best 50 分表", "star": True},
            {"cmd": "b40 [用户名/好友码]", "alias": "maib40", "desc": "旧版 Rating"},
            {"cmd": "ap50 [好友码]", "alias": "—", "desc": "落雪 AP Best 50"},
            {"cmd": "r50 [好友码]", "alias": "最近50", "desc": "最近游玩"},
            {"cmd": "歌50 <歌曲>", "alias": "song50", "desc": "单曲模拟"},
            {"cmd": "maiminfo <歌曲>", "alias": "minfo", "desc": "高清单曲卡", "star": True},
            {"cmd": "maiginfo <歌曲> <难度>", "alias": "ginfo", "desc": "高清全服统计卡", "star": True},
            {"cmd": "mailine <目标> <歌曲>", "alias": "分数线", "desc": "精确容错分数线", "star": True},
            {"cmd": "ranking", "alias": "查看排名", "desc": "查分器排行榜"},
            {"cmd": "myranking", "alias": "我的排名", "desc": "我的排名"},
            {"cmd": "<定数>的<达成率>是多少分", "alias": "—", "desc": "分数计算"},
        ],
    },
    "chu_score": {
        "emoji": "🎧",
        "title": "CHUNITHM 查分",
        "commands": [
            {"cmd": "chub50", "alias": "中二b50", "desc": "Best 30 + New 20"},
            {"cmd": "chub30", "alias": "b30", "desc": "Best 30 分表"},
            {"cmd": "r50 [好友码]", "alias": "最近50", "desc": "最近游玩"},
            {"cmd": "churise [等级] [条数]", "alias": "中二推分", "desc": "单曲推分建议"},
            {"cmd": "chuminfo <歌曲>", "alias": "—", "desc": "高清单曲卡"},
            {"cmd": "chuline <目标> <歌曲>", "alias": "中二分数线", "desc": "容错分数线计算"},
            {"cmd": "中二进度表 <条件>", "alias": "cprogress", "desc": "中二完成进度"},
            {"cmd": "中二完成表 <条件>", "alias": "中二称号完成表", "desc": "称号进度"},
            {"cmd": "中二未完成表 <条件>", "alias": "—", "desc": "未达成谱面"},
            {"cmd": "中二定数历史 <歌名/ID>", "alias": "chuds", "desc": "历代定数对比"},
            {"cmd": "中二定数表 日服 <难度>", "alias": "chutable", "desc": "省略「日服」查国服"},
            {"cmd": "秋什么", "alias": "chuwhat", "desc": "中二随机推荐"},
        ],
    },
    "table": {
        "emoji": "📋",
        "title": "随心配与高清图表",
        "commands": [
            {"cmd": "随心配 <条件>", "alias": "cb50", "desc": "组合查分"},
            {"cmd": "scorelist [条件] [页码]", "alias": "分数列表", "desc": "无参查看筛选手册"},
            {"cmd": "cscorelist [条件]", "alias": "—", "desc": "中二分数列表"},
            {"cmd": "完成表 <条件>", "alias": "晓将完成表", "desc": "达成进度"},
            {"cmd": "未完成表 <条件>", "alias": "<条件>未完成表", "desc": "未达成谱面"},
            {"cmd": "定数历史 <歌名/ID>", "alias": "maids", "desc": "历代定数对比"},
            {"cmd": "maitable 日服 <难度>", "alias": "<等级>定数表", "desc": "省略「日服」查国服"},
            {"cmd": "trend [舞萌/中二]", "alias": "底分趋势", "desc": "落雪历史"},
            {"cmd": "mairise", "alias": "—", "desc": "推分建议"},
            {"cmd": "<版牌>进度", "alias": "—", "desc": "版牌完成情况"},
            {"cmd": "<等级> <评价> 进度", "alias": "—", "desc": "等级评价进度"},
        ],
    },
    "search": {
        "emoji": "🔍",
        "title": "搜索与封面",
        "commands": [
            {"cmd": "maisearch <关键词>", "alias": "查歌", "desc": "按曲名搜索", "star": True},
            {"cmd": "拟合定数查歌 <下限> [上限]", "alias": "—", "desc": "按拟合定数筛选"},
            {"cmd": "maibase <范围>", "alias": "—", "desc": "定数查歌"},
            {"cmd": "maibpm <BPM>", "alias": "—", "desc": "按 BPM 搜索"},
            {"cmd": "maiartist <曲师>", "alias": "—", "desc": "按曲师搜索"},
            {"cmd": "maicharter <谱师>", "alias": "—", "desc": "按谱师搜索"},
            {"cmd": "maiid <编号>", "alias": "id", "desc": "按 ID 查询", "star": True},
            {"cmd": "正则查歌 <表达式>", "alias": "regexsearch", "desc": "匹配曲名"},
            {"cmd": "版本查歌 <版本>", "alias": "versearch", "desc": "按版本搜索"},
            {"cmd": "条件搜索 <条件>", "alias": "filtersearch", "desc": "组合筛选"},
            {"cmd": "maijacket / 中二封面", "alias": "封面", "desc": "双游戏高清曲绘和谱师"},
            {"cmd": "chusearch <关键词>", "alias": "—", "desc": "CHUNITHM 搜歌"},
            {"cmd": "chubase / chubpm", "alias": "中二定数/BPM", "desc": "中二定数与 BPM 查歌"},
            {"cmd": "chuartist / chucharter", "alias": "中二曲师/谱师", "desc": "中二曲师与谱师查歌"},
            {"cmd": "chuid <编号>", "alias": "—", "desc": "CHUNITHM ID 查询"},
            {"cmd": "<别名>是什么歌", "alias": "—", "desc": "别名查询"},
        ],
    },
    "guess": {
        "emoji": "🎮",
        "title": "段位、小游戏与趣味",
        "commands": [
            {"cmd": "段位表 [段位]", "alias": "dan", "desc": "课题与血量规则"},
            {"cmd": "随机段位 [模式]", "alias": "randomdan", "desc": "四曲挑战"},
            {"cmd": "随机成绩 [条件] [数量]", "alias": "sjcj", "desc": "抽取舞萌成绩"},
            {"cmd": "maiguess", "alias": "—", "desc": "文字猜歌"},
            {"cmd": "maiguesspic", "alias": "—", "desc": "曲绘猜歌"},
            {"cmd": "maiguessreset", "alias": "—", "desc": "重置猜歌"},
            {"cmd": "舞萌开字母 [条件]", "alias": "mailetter", "desc": "群猜歌 · 10 分钟"},
            {"cmd": "开字母 <字符>", "alias": "openletter", "desc": "揭露所有同字"},
            {"cmd": "开歌 <序号> <答案>", "alias": "opensong", "desc": "曲名、别名或 ID"},
            {"cmd": "不玩了", "alias": "letterstop", "desc": "公布本局答案"},
            {"cmd": "今日mai", "alias": "今日运势", "desc": "每日运势"},
            {"cmd": "mai什么 [推分]", "alias": "—", "desc": "随机推荐或推分"},
            {"cmd": "来个<难度><等级>", "alias": "—", "desc": "随机选歌"},
            {"cmd": "roll [选项或上限]", "alias": "帮我选", "desc": "随机选择"},
        ],
    },
    "arcade": {
        "emoji": "🏢",
        "title": "机厅排卡",
        "commands": [
            {"cmd": "j", "alias": "排卡", "desc": "本群人数与更新时间"},
            {"cmd": "排卡管理", "alias": "机厅管理", "desc": "查看管理用法"},
            {"cmd": "添加机厅 <名称> [别名]", "alias": "arcadeadd", "desc": "登记机厅"},
            {"cmd": "删除机厅 <名称>", "alias": "arcadedel", "desc": "移除机厅"},
            {"cmd": "设置机厅别名", "alias": "arcadealias", "desc": "后接机厅名和别名"},
            {"cmd": "删除机厅别名", "alias": "arcadedelalias", "desc": "后接别名"},
            {"cmd": "<机厅>几", "alias": "—", "desc": "查询该机厅"},
            {"cmd": "<机厅><人数>", "alias": "—", "desc": "报数 0 至 99"},
            {"cmd": "<机厅>+1/-1", "alias": "—", "desc": "也可用 ++ 或 --"},
        ],
    },
    "alias": {
        "emoji": "🏷️",
        "title": "别名管理",
        "commands": [
            {"cmd": "aliasadd <歌曲> <别名>", "alias": "添加别名", "desc": "提交新别名"},
            {"cmd": "aliasvote <ID>", "alias": "同意别名", "desc": "投票支持"},
            {"cmd": "aliasstatus", "alias": "当前投票", "desc": "查看待投票"},
            {"cmd": "aliaslocal <歌曲> <别名>", "alias": "添加本地别名", "desc": "仅本群可用"},
            {"cmd": "<歌曲>有什么别名", "alias": "—", "desc": "查询歌曲别名"},
        ],
    },
    "account": {
        "emoji": "🔑",
        "title": "账号、主题与数据源",
        "commands": [
            {"cmd": "绑定账号", "alias": "account", "desc": "绑定指引与状态"},
            {"cmd": "绑定QQ <号码>", "alias": "—", "desc": "关联 QQ"},
            {"cmd": "绑定水鱼", "alias": "binddf", "desc": "导入令牌"},
            {"cmd": "绑定落雪", "alias": "bindlxns", "desc": "授权登录"},
            {"cmd": "更改游戏", "alias": "game", "desc": "切换当前游戏"},
            {"cmd": "设置查分器 <来源>", "alias": "setprober", "desc": "水鱼、落雪或自动"},
            {"cmd": "查称号 [关键词] [页码]", "alias": "中二查称号", "desc": "称号与解锁条件"},
            {"cmd": "头像列表 [关键词] [页码]", "alias": "中二头像列表", "desc": "头像与角色"},
            {"cmd": "设置头像 <名/ID>", "alias": "seticon", "desc": "中二加 chu 前缀"},
            {"cmd": "查牌子 <名称或ID>", "alias": "—", "desc": "牌子详情"},
            {"cmd": "牌子列表 [关键词] [页]", "alias": "中二牌子列表", "desc": "浏览牌子"},
            {"cmd": "设置牌子 <名/ID>", "alias": "setplate", "desc": "分表姓名框"},
            {"cmd": "设置背景框 <ID>", "alias": "setframe", "desc": "分表背景框"},
            {"cmd": "设置主题 <名称>", "alias": "settheme", "desc": "切换分表主题"},
            {"cmd": "同步数据 <来源>", "alias": "syncdata", "desc": "扫描街机二维码"},
            {"cmd": "maiping", "alias": "服务器状态", "desc": "查分器连通与延迟检测"},
        ],
    },
}


def build_help_text(current_game: str = "maimai", group_game: str | None = None) -> str:
    """从 HELP_SECTIONS 动态构建 Markdown 帮助文本（单一数据源）。"""
    game_label = "maimai DX" if current_game == "maimai" else "CHUNITHM"
    header = f"# 🎵 maimai DX & CHUNITHM 综合助手\n\n🎮 当前查询游戏: **{game_label}**"
    if group_game is not None:
        group_label = "maimai DX" if group_game == "maimai" else "CHUNITHM"
        header += f"  |  群默认: **{group_label}**"

    lines = [
        header,
        "",
        "> 首次使用请发送 **`绑定账号`** 查看绑定指引。",
        "> 带 ⭐ 的命令支持查询游戏路由：前缀 `mai`/`chu` 可强制指定游戏。",
        "> 发送「同步数据 水鱼/落雪」后发送街机二维码即可同步成绩。",
    ]

    for sec in HELP_SECTIONS.values():
        lines.extend([
            "",
            "---",
            "",
            f"## {sec['emoji']} {sec['title']}",
            "",
            "| 命令 | 别名 | 说明 |",
            "|------|------|------|",
        ])
        for c in sec["commands"]:
            alias = c["alias"]
            alias_cell = f"`{alias}`" if alias and alias != "—" else "—"
            if c.get("star"):
                alias_cell += " ⭐"
            lines.append(f"| `{c['cmd']}` | {alias_cell} | {c['desc']} |")

    return "\n".join(lines)


ADMIN_HELP_TEXT = """\
# 🔧 管理员命令

| 命令 | 别名 | 说明 |
|------|------|------|
| `更改游戏 群 舞萌/中二` | — | 设置群默认查询游戏 |
| `更改查分器 水鱼/落雪` | `切换查分器` | 切换舞萌查分器 |
| `更改别名源 <游戏> <数据源>` | `切换别名源` | 切换别名数据源 |
| `插件状态` | — | 查看各子系统就绪状态 |
| `gametoggle` | `开启/关闭功能` | 群功能开关 |
| `maiguesstoggle` | `开启/关闭猜歌` | 群猜歌开关 |
| `aliastoggle` | `开启/关闭别名推送` | 群别名推送开关 |
| `maiupdate` | `更新maimai数据` | 刷新 maimai 与 CHUNITHM 曲库 |
| `更新定数历史` | — | 刷新舞萌与中二定数快照 |
| `aliasupdate` | `更新别名库` | 刷新别名库 |
| `qqpanel` | `同步QQ指令` | 同步常用命令至 QQ 官方指令面板 |
"""


async def help_handler(
    event: AstrMessageEvent,
    current_game: str = "maimai",
    group_game: str | None = None,
):
    from ..render.help import render_help

    b64 = await render_image_async(
        render_help,
        HELP_SECTIONS,
        current_game=current_game,
        group_game=group_game,
        label="帮助图",
    )
    if b64:
        yield image_result(event, b64)
        return
    yield markdown_result(event, build_help_text(current_game, group_game))


async def admin_help_handler(event: AstrMessageEvent):
    yield markdown_result(event, ADMIN_HELP_TEXT)
