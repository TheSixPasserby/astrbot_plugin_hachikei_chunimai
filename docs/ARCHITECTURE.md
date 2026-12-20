# 架构设计与运行机制（Architecture Guide）

> 适用版本：`v0.5.2`  
> 相关文档：[README.md](../README.md) · [AGENTS.md](../AGENTS.md) · [API_AND_INTEGRATIONS.md](API_AND_INTEGRATIONS.md) · [DEVELOPMENT.md](DEVELOPMENT.md)

---

Wave 14 的 116 个命令由 58 个测试文件、780 项测试覆盖。双游戏对比、清牌路线、底分分析和中二 OP 由 `commands/prober_ext.py` 将数据层报告转换为卡片字段。O30 复用 `rank_chu_o30`，中二 B50 按 B30 + N20 除以 50。分数线在各自查分模块复用同一份计算结果。卡片渲染失败时返回文字。

## 1. 分层架构与单向依赖边界

项目采用严格有向无环图（DAG）六层分层架构，**仅允许上层导入同层（同包工具）或更底层模块，禁止任何底层反向导入上层**：

```text
main.py      (AstrBot 装饰器入口：@register、生命周期、116 个 @command 薄路由、_on_message)
   │
   ▼
commands/    (命令业务服务、参数解析、扩展查分、开字母、自然语言 NlpService、帮助数据源)
   │
   ├──▶ render/   (Pillow + NumPy 官方高清游戏素材渲染：B50、B30、O30、完成表/定数表、趋势图、双栏帮助海报)
   │
   ▼
data/        (领域数据模型、通用随心配筛选引擎与缓存索引：UnifiedScore、filters、MusicDataManager、ChuDataManager)
   │
   ▼
clients/     (外部协议 HTTP/WS/SDK 客户端：MaimaiAPI、LxnsAPI、QRSyncService、CoverCache、QQBotPanelClient)
   │
   ▼
core/        (基础设施：logging、errors、models、utils、event、http、storage、pending、context)
```

### 层间约束检查表

| 层级 | 允许依赖 | 禁止依赖 |
|---|---|---|
| `core/` | 标准库、`aiohttp`、`pydantic`、`astrbot`（仅 `logging.py` / `event.py` / `context.py`） | `clients/`、`data/`、`render/`、`commands/`、`main.py`（包入口 `__init__.py` 通过 `configure_factories` 注入构造工厂） |
| `clients/` | `core/`、外部网络库（`aiohttp`、`PIL`、`maimai_py` 惰性导入） | `data/`、`render/`、`commands/`、`main.py` |
| `data/` | `core/`、`clients/` | `render/`、`commands/`、`main.py` |
| `render/` | `core/`（`utils`/`logging`）、`data/unified.py`（仅消费 `UnifiedScore`）、`PIL`、`numpy` | `data/mai_data.py`、`data/chu_data.py`、`clients/`、`commands/`、`main.py` |
| `commands/` | `core/`、`clients/`、`data/`、`render/` | `main.py` |
| `main.py` | `commands/`、`core/context.py`、`core/event.py`、`astrbot` | 直接散落业务逻辑或裸 `aiohttp` 请求 |

---

## 2. 全模块职责清单（五个子包共 56 个源码模块，不含 `__init__.py`）

### 入口层
- **`main.py`**：定义 `MaiChuPlugin(Star)`，声明 `@register("astrbot_plugin_hachikei_chunimai", ..., "0.5.2", "")`、116 个 `@command(...)`（全部带中文 docstring）及全局监听 `@event_message_type(EventMessageType.ALL)` `_on_message()`。本身不持有复杂状态，全部委托给 `PluginRuntime` 与 `commands/` 服务类。

### 基础设施层 `core/`
| 模块 | 核心导出 | 职责说明 |
|---|---|---|
| `core/logging.py` | `get_logger(name)` | 统一封装 `astrbot.api.logger` 与标准库 `logging` 回退 |
| `core/errors.py` | `MaimaiError` 子类族、`describe_error()` | 统一业务异常体系（未绑定、隐私限制 `403`、Token 失效、曲目未游玩等）及中文提示映射 |
| `core/models.py` | `Music`, `UserInfo`, `ChartInfo`, `Alias`, `GuessData` 等 | DivingFish / Yuzuchan / 猜歌的 Pydantic v2 校验模型 |
| `core/utils.py` | `lxns_id_to_df`, `df_id_to_lxns`, `parse_diff_index`, `parse_range`, `fmt_fc`, `fmt_rate`, `make_proxy`, `now_cn` | 无状态纯函数工具集合 |
| `core/event.py` | `user_key`, `group_id`, `is_group_message`, `is_self_message`, `extract_at_qq`, `get_platform_adapter_name`, `plain_result`, `markdown_result`, `image_result` | 跨 OneBot / QQ 官方 / KOOK 的事件提取（含 `group_openid`/`channel_id` 回退）与结果构造 |
| `core/http.py` | `BaseHTTPClient` | 统一复用 `aiohttp.ClientSession`、透传 `http_proxy`、`trust_env` 及 `_read_json()` 容错 |
| `core/storage.py` | `UserStore`, `GroupConfigStore`, `atomic_write_json`, `read_json` | 基于异步锁与临时文件原子替换的用户偏好与群配置持久化存储（支持 UTF-8 BOM） |
| `core/pending.py` | `PendingManager[T]` | 管理带超时的交互等待会话（`绑定水鱼` / `同步数据`），重入取消旧超时任务 |
| `core/context.py` | `PluginRuntime`, `UserCredentials`, `BIND_HINT` | 组装全部客户端/存储/曲库/封面缓存，管理落雪 OAuth per-user 锁自动续期、QQ 官Bot 凭据发现与面板同步 |

### 外部客户端层 `clients/`
| 模块 | 核心导出 | 职责说明 |
|---|---|---|
| `clients/ds_history.py` | `DSHistoryClient` | 仅在刷新期间下载公开定数数据，退出时关闭 |
| `clients/divingfish.py` | `MaimaiAPI` | 水鱼现代/传统查分接口（`/player/record`、`/player/records`、`/query/player` 等）+ Yuzuchan 别名/投票 HTTP 接口 |
| `clients/lxns.py` | `LxnsAPI` | 落雪 maimai & CHUNITHM API + OAuth2 授权码交换/刷新（所有用户接口显式传入 `access_token`，无共享状态） |
| `clients/qr_sync.py` | `QRSyncService`, `extract_sgid`, `is_valid_sgid`, `sgid_fresh`, `SyncResult` | 基于 `maimai-py==1.6.0` 的 `SGWCMAID` 二维码解析、防重放及上传至水鱼/落雪 |
| `clients/cover.py` | `CoverCache` | 并发封面下载与永久本地缓存（水鱼 5 位补零 `.png`/`.jpg` + 落雪回退），并提供 `get_image_url()` 头像短超时下载与 `avatars/` 缓存 |
| `clients/qqbot_panel.py` | `QQBotPanelClient`, `PanelCommandItem`, `DEFAULT_QQBOT_COMMANDS`, `display_width` | 对接腾讯 QQ 开放平台 `/v2/panels` 自动创建与幂等更新 20 条常用指令 |

### 领域数据层 `data/`
| 模块 | 核心导出 | 职责说明 |
|---|---|---|
| `data/ds_history.py` | `DSHistoryManager`, `compact_columns` | 加载 `mai_ds_history.json`、`chu_ds_history.json`，查询日服谱面及历代变更 |
| `data/plates.py` | `resolve_mai_plate_id`, `resolve_chu_trophy_banner` | 版本条件与牌子、称号横幅映射 |
| `data/courses.json` | 段位数据 | 课题曲与血条规则 |
| `data/rating_planner.py` | `plan_mai_rating`, `plan_chu_rating` | 舞萌 B35 + B15、中二 O30 或 B50 目标路线 |
| `data/chu_op.py` | `analyze_chu_op`, `format_chu_op_summary` | `chuop` 合并曲库与成绩，默认按曲计算，可按谱面统计 |
| `data/player_stats.py` | `compute_player_stats`, `format_player_stats` | 两款游戏的等级、分类、徽章与风格统计 |
| `data/unified.py` | `UnifiedScore`, `compute_dx_stars`, `compute_mai_b40_ra`, `bump_mai_ideal_achievement`, `bump_chu_ideal_score`, `from_divingfish_chart`, `from_lxns_maimai`, `from_chunithm` | 抹平水鱼/落雪/中二三端结构差异，计算 0–5 颗 DX 星数、旧版 B40 与理想升档 Rating |
| `data/filters.py` | `QueryFilter`, `parse_mai_filter`, `parse_chu_filter`, `match_mai_chart`, `match_mai_score`, `match_chu_chart`, `match_chu_score` | 舞萌 & 中二通用「随心配」多维组合条件解析与匹配引擎（含 2026 版本代号、寸/锁/星标/理想/拟合等） |
| `data/mai_data.py` | `MusicDataManager`, `MusicList`, `AliasList`, `GuessManager` | 舞萌曲库/别名/版牌定数双索引管理（`by_id`、`by_title` O(1) 查找）、现行 Rating 公式 `compute_ra()`、猜歌轮次状态机 |
| `data/chu_data.py` | `ChuDataManager`, `ChuSong`, `chu_rating`, `chu_rank_label` | CHUNITHM 曲库/别名/定数缓存与截断制两位小数 Rating 计算 |

### 图片渲染层 `render/`
| 模块 | 核心导出 | 职责说明 |
|---|---|---|
| `render/ds_history.py` | `render_ds_history_card` | 双主题定数历史与升降标记 |
| `render/song_card.py` | `render_song_card` | 单曲谱面、个人成绩与 JP 定数差 |
| `render/ginfo.py` | `render_ginfo_card` | 2027 高清全服统计卡（评级条形图、FC/AP 占比与 2×2 累计指标） |
| `render/dan.py` | `render_dan_card` | 2027 四曲段位认证 / 随机段位挑战卡（含官方段位徽章与四曲封面） |
| `render/rating_plan.py` | `render_rating_plan_card` | 命令层将前 10 步转换为展示数据并并发取封面，缺图仍可渲染 |
| `render/profile_card.py` | `render_profile_card` | 命令层将统计摘要转为 `ProfileCardData`，附可选头像 |
| `render/plate_preview.py` | `render_plate_card`, `render_plate_gallery`, `render_avatar_gallery`, `render_plate_progress_card` | 牌子详情、每页 12 项图鉴与官方版牌进度卡 |
| `render/assets/game/` | `mai/` & `chu/`（186 个官方素材） | 官方高清壁纸（PRiSM/CiRCLE/MAGiCAL/X-VERSE-X）、版本 Logo、评级/FC-FS/DX 星标/段位/阶级/中二 6 难度卡框/称号条/Class Emblem |
| `render/sprites.py` | `load_game_sprite`, `fit_sprite`, `compose_dx_stars_sprite`, `compose_chu_class_emblem`, `mai_course_sprite_index`, `chu_trophy_index`, `chu_rating_word_key` | 官方游戏素材缓存加载、水鱼/落雪段位索引对齐与复合贴图拼装 |
| `render/font.py` | `get_font`, `get_num_font` | 跨平台（Linux/macOS/Windows）CJK 字体与圆体数字/英文徽章字体缓存加载 |
| `render/badges.py` | `make_gradient_rect`, `render_rating_plate`, `render_course_badge`, `render_chart_type_pill`, `render_rank_badge`, `render_fc_badge`, `render_fs_badge`, `render_dx_stars`, `render_chu_*` | `3x` 超采样 `LANCZOS` 抗锯齿徽章绘制与缺失官方素材时的优雅回退 |
| `render/b50.py` | `render_b50`, `B50PlayerMeta` | 官方高清素材 1800px 5 列 B50/AP50/B40/R50 引擎（支持 PRiSM/CiRCLE/MAGiCAL 三主题、在线姓名框/背景框/头像与动态推分速查表） |
| `render/board.py` | `render_score_board`, `BoardTheme`, `RightColumns` | 独立的通用条形分表引擎 |
| `render/canvas.py` | `round_clip`, `draw_ambient_card_base`, `draw_footer_bar`, `place_sprite` | B50 / B30 / O30 / 完成表 / 趋势图 / 帮助图共享画布原语 |
| `render/b30.py` | `render_b30`, `B30PlayerMeta` | 官方高清素材 CHUNITHM X-VERSE-X 5 列 B30 引擎（6 难度含 ULTIMA / WORLD'S END 底框、称号条与 Class Emblem） |
| `render/completion.py` | `render_completion_table`, `CompletionItem` | 1560px 12 列高清曲绘完成表 / 未完成表 / 定数表三合一渲染器 |
| `render/trend.py` | `render_rating_trend`, `TrendPoint` | 1280×680 底分趋势高清折线图（渐变面积、峰/底/最新气泡标注） |
| `render/help.py` | `render_help` | 基于 `commands.help.HELP_SECTIONS` 渲染舞萌/中二官方主题双栏高清帮助海报 |
| `render/emoji.py` | `sanitize_emoji` | 将 CJK 字体缺失的 Emoji 替换为可读字符或清理，防止出现豆腐框 |
| `render/image_utils.py` | `pie_chart`, `crop_cover_fft`, `image_to_base64`, `music_picture_path` | 成绩分布饼图（`ginfo`）、猜曲绘随机正方形裁切（`maiguesspic`） |
| `render/cache.py` | `content_hash`, `load_cached`, `save_cache` | 内容哈希图片缓存辅助 |

### 命令业务层 `commands/`
| 模块 | 核心导出 | 职责说明 |
|---|---|---|
| `commands/plate_catalog.py`, `commands/collections.py` | `find_plates`, `find_collection` | 查询与设置共享公开目录缓存 |
| `commands/song_card.py` | `build_card`, `song_picture`, `fitted_ds` | 组合谱面、日服定数与个人成绩 |
| `commands/account.py` | `AccountService` | `绑定QQ` / `unbindqq` / `binddf` / `unbinddf` / `bindlxns` / `unbindlxns` / `account` / `设置头像/牌子/背景框/主题/查分器` |
| `commands/admin.py` | `AdminService` | `switchprober`、`插件状态`、`gametoggle`、`maiguesstoggle`、`switchalias`、`maiupdate`、`qqpanel` |
| `commands/sync.py` | `SyncService` | `syncdata` 2 分钟待机接收 `SGWCMAID` 二维码并调用 `QRSyncService` 同步 |
| `commands/nlp.py` | `NlpService` | 统一管理无前缀自然语言路由（猜歌/开字母、随心配/完成表/定数表/分数列表、分数计算、运势、别名等） |
| `commands/score_common.py` | `resolve_lxns_player`, `fetch_mai_all_scores`, `fetch_chu_all_scores`, `prefetch_covers`, `render_image_async` | 落雪/水鱼全量成绩拉取、玩家在线素材拉取、封面并发预取与非阻塞线程池渲染包装 |
| `commands/prober_ext.py` | `rating_plan_handler`, `player_profile_handler`, `chu_op_handler` | 推分规划与个人分析支持文字模式及渲染失败回退，OP 直接返回文字 |
| `commands/prober_ext.py` | `collection_handler`, `plate_info_handler`, `ds_history_handler`, `fit_ds_handler`, `mai_b40_handler`, `recent_50_handler`, `song_50_handler`, `custom_best_handler`, `score_list_handler`, `completion_table_handler`, `chu_ds_table_handler`, `rating_trend_handler`, `random_score_handler`, `dan_course_handler`, `random_dan_handler`, `mai_jacket_handler`, `search_handler` | B40 / R50 / 歌50 / 随心配 / 分数列表 / 完成表与定数表 / 底分趋势 / 段位表与随机段位 / 封面快查 / 正则与版本搜歌 |
| `commands/mai_letter.py` | `LetterGameService` | 舞萌开字母群聊 8 曲限时猜谜游戏（基于 `PendingManager` 统一超时与退出回收） |
| `commands/mai_score.py` | `mai_b50_handler`, `lxns_mai_b50_handler`, `mai_minfo_handler`, `lxns_mai_minfo_handler`, `mai_ginfo_handler`, `mai_score_line_handler`, `mai_score_calc_handler`, `mai_ranking_handler`, `mai_my_ranking_handler` | maimai 查分渲染与 Markdown 回退（自动填充 `max_dx_score` 与并发拉取头像/姓名框/背景框） |
| `commands/chu_score.py` | `chu_b30_handler`, `chu_minfo_handler`, `chu_search_handler`, `chu_id_handler`, `chu_alias_query_handler`, `chu_search_alias_handler` | CHUNITHM 查分与搜歌业务（并发拉取在线角色头像与姓名框） |
| `commands/mai_search.py` | `mai_search_*_handler`, `mai_query_by_id_handler` | 舞萌多维度搜歌 |
| `commands/mai_table.py` | `mai_rating_table_handler`, `mai_rise_score_handler`, `mai_plate_progress_handler`, `mai_level_progress_handler` | 定数表（支持随心配出图与回退）、现行算法推分建议、版牌与等级进度 |
| `commands/mai_guess.py` | `mai_guess_music_handler`, `mai_guess_solve_handler`, `mai_guess_pic_handler`, `mai_reset_guess_handler` | 群聊文字猜歌与曲绘猜歌（基于轮次 ID 防并发串轮） |
| `commands/alias.py` | `AliasPushService`, `update_alias_handler`, `alias_*_handler` | 公共别名投票、本地别名添加、Yuzuchan WebSocket 推送守护任务 |
| `commands/fun.py` | `daily_fortune_handler`, `mai_what_handler`, `chu_what_handler`, `random_song_handler`, `roll_handler` | 每日运势、舞萌（含推分）/中二随机选曲与 `roll` 随机选择 |
| `commands/help.py` | `HELP_SECTIONS`, `build_help_text`, `ADMIN_HELP_TEXT`, `help_handler`, `admin_help_handler` | 帮助菜单唯一数据源 |

---

## 3. 核心运行链路

### 3.1 插件生命周期（`initialize` / `terminate`）

```text
MaiChuPlugin.__init__(context, config)
  ├─ 获取数据目录 data_dir = StarTools.get_data_dir("astrbot_plugin_hachikei_chunimai")
  ├─ 初始化 PluginRuntime（MaimaiAPI, LxnsAPI, QQBotPanelClient, UserStore, GroupConfigStore, MusicDataManager, ChuDataManager, DSHistoryManager, 双游戏 CoverCache）
  └─ 装配 AccountService / SyncService / AdminService / NlpService / AliasPushService

MaiChuPlugin.initialize()
  ├─ PluginRuntime.initialize()
  │    ├─ 配置水鱼/落雪 dev key 与代理
  │    ├─ MusicDataManager.load_all() + ChuDataManager.load_all()（曲库、别名、版牌、落雪定数、热门猜歌池）
  │    ├─ 惰性导入初始化 QRSyncService（maimai-py；缺失仅告警不中断加载）
  │    ├─ 若 enable_qqbot_cmd_sync=True：discover_qqbot_credentials() ──▶ QQBotPanelClient.sync_commands()
  │    └─ validate_lxns_tokens()：校验与刷新落雪 OAuth Token，明确 401 失效则标记清除
  └─ 若开启 enable_alias_push 且配置 alias_push_uuid：启动 AliasPushService WebSocket

MaiChuPlugin.terminate()
  ├─ AccountService.cancel_all() / SyncService.cancel_all() / LetterGameService.cancel_all()
  ├─ AliasPushService.stop()（cancel 并 await 退出）
  └─ PluginRuntime.close()（关闭 GuessManager 任务、QRSyncService、双 CoverCache、QQBotPanelClient、MaimaiAPI、LxnsAPI）
```

### 3.2 全局消息 `_on_message` 三级路由

非 `@command` 触发的纯文本消息进入 `MaiChuPlugin._on_message(event)`：
1. 过滤已禁用群与机器人自身消息（`is_group_disabled` / `is_self_message`）。
2. **`account.try_pending(event)`**：若用户正处于 5 分钟 `绑定水鱼` 等待态且发送的不是其它指令，捕获消息作为 `Import-Token` 校验并保存（KOOK 平台可选自动撤回）。
3. **`sync.try_pending(event)`**：若用户处于 2 分钟 `同步数据` 等待态，提取 `SGWCMAID` 字符串并完成二维码上传。
4. **`nlp.handle(event)`**：
   - 群聊内，先调用 `mai_guess_solve_handler()`；**仅当猜中并产出回复时拦截退出**，未猜中继续走后续正则。
   - 依次匹配分数计算、今日运势、`mai什么`、随机选歌、分数线、定数表、版牌/等级进度、推分建议、别名查询与别名反查。

### 3.3 命令路由与凭据优先级

- `b50` 固定查舞萌，`b30`、`o30` 固定查中二。O30 将全版本成绩交给 `select_chu_o30`，按歌曲 ID 和难度去重，取 Rating 最高的 30 张谱面，仅渲染一个分区。
- 别名查询优先匹配舞萌，零候选时再查中二。显式 `中二` 前缀直接查询中二曲库。
- **QQ 号解析（`PluginRuntime.get_qq`）**：消息中的 `@提及 QQ` > `UserStore` 绑定 QQ。
- **水鱼 B50 / minfo 凭据**：显式指定用户名（命令参数） > 群友 `@QQ` > 用户绑定 `Import-Token` > 用户绑定 `QQ` > 全局开发者 Token（兼容旧配置）。
- **落雪 Token 刷新（`PluginRuntime.get_lxns_token`）**：使用 per-user `asyncio.Lock` 防并发重复刷新；若 `time.time() < expires_at - 60` 直接复用，否则用 `refresh_token` 换新并持久化新的 `expires_at`。

---

## 4. 运行时持久化数据布局

`StarTools.get_data_dir("astrbot_plugin_hachikei_chunimai")` 独立于插件源码目录存放持久化数据（例如 Docker 容器内 `/AstrBot/data/plugin_data/astrbot_plugin_hachikei_chunimai`）：

```text
<plugin_data>/
├── ds_history_cache/          # 管理员更新的同名定数快照，优先于内置 JSON
├── users.json                 # 用户绑定与偏好：qq / prefs（主题、头像/牌子/框 ID、个人数据源） / tokens
├── prober.json                # 群与全局查分器配置
├── disabled_groups.json       # 禁用群
├── disabled_guess.json        # 猜歌开关
├── disabled_alias_push.json   # 别名推送开关
├── alias_push_sessions.json   # 别名推送会话
├── chunithm/
│   ├── songs.json             # CHUNITHM 曲库与定数
│   ├── aliases.json           # 中二别名
│   ├── avatars/               # 角色与姓名框
│   └── cover_chu/             # CHUNITHM 封面
└── static/
    ├── music_data.json        # 水鱼 maimai 曲库缓存
    ├── music_chart.json       # 水鱼全服统计缓存
    ├── music_alias.json       # 舞萌公开别名缓存
    ├── local_alias.json       # 本地自定义别名
    ├── avatars/               # 玩家头像、姓名框与背景框本地缓存
    └── cover/                 # maimai 歌曲封面永久缓存（<df_id>.png）
```

> 所有更新或覆盖插件源码目录的操作**严禁**清理或覆盖 `<plugin_data>/`。
