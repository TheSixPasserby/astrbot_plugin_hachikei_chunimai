# 架构设计与运行机制（Architecture Guide）

> 适用版本：`v0.5.2`  
> 相关文档：[README.md](../README.md) · [AGENTS.md](../AGENTS.md) · [API_AND_INTEGRATIONS.md](API_AND_INTEGRATIONS.md) · [DEVELOPMENT.md](DEVELOPMENT.md)

---

## 1. 分层架构与单向依赖边界

项目采用严格有向无环图（DAG）六层分层架构，**仅允许上层导入同层（同包工具）或更底层模块，禁止任何底层反向导入上层**：

```text
main.py      (AstrBot 装饰器入口：@register、生命周期、50 个 @command 薄路由、_on_message)
   │
   ▼
commands/    (命令业务服务、参数解析、查分路由、自然语言 NlpService、帮助数据源)
   │
   ├──▶ render/   (Pillow + NumPy 视觉渲染：晴空棱镜 B50、B30、Help、3x 矢量徽章、字体、素材)
   │
   ▼
data/        (领域数据模型与缓存索引：UnifiedScore、MusicDataManager、ChuDataManager)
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
| `core/` | 标准库、`aiohttp`、`pydantic`、`astrbot`（仅 `logging.py` / `event.py` / `context.py`） | `clients/`、`data/`、`render/`、`commands/`、`main.py`（注意：`core/context.py` 为装配器，是唯一在运行期组合子系统的模块） |
| `clients/` | `core/`、外部网络库（`aiohttp`、`PIL`、`maimai_py` 惰性导入） | `data/`、`render/`、`commands/`、`main.py` |
| `data/` | `core/`、`clients/` | `render/`、`commands/`、`main.py` |
| `render/` | `core/`（`utils`/`logging`）、`data/unified.py`（仅消费 `UnifiedScore`）、`PIL`、`numpy` | `data/mai_data.py`、`data/chu_data.py`、`clients/`、`commands/`、`main.py` |
| `commands/` | `core/`、`clients/`、`data/`、`render/` | `main.py` |
| `main.py` | `commands/`、`core/context.py`、`core/event.py`、`astrbot` | 直接散落业务逻辑或裸 `aiohttp` 请求 |

---

## 2. 全模块职责清单（39 个源码模块）

### 入口层
- **`main.py`**：定义 `MaiChuPlugin(Star)`，声明 `@register("astrbot_plugin_hachikei_chunimai", ..., "0.5.2", "")`、50 个 `@command(...)`（全部带中文 docstring）及全局监听 `@event_message_type(EventMessageType.ALL)` `_on_message()`。本身不持有复杂状态，全部委托给 `PluginRuntime` 与 `commands/` 服务类。

### 基础设施层 `core/`
| 模块 | 核心导出 | 职责说明 |
|---|---|---|
| `core/logging.py` | `get_logger(name)` | 统一封装 `astrbot.api.logger` 与标准库 `logging` 回退 |
| `core/errors.py` | `MaimaiError` 子类族、`describe_error()` | 统一业务异常体系（未绑定、隐私限制 `403`、Token 失效、曲目未游玩等）及中文提示映射 |
| `core/models.py` | `Music`, `UserInfo`, `ChartInfo`, `Alias`, `GuessData` 等 | DivingFish / Yuzuchan / 猜歌的 Pydantic v2 校验模型 |
| `core/utils.py` | `lxns_id_to_df`, `df_id_to_lxns`, `parse_diff_index`, `parse_range`, `fmt_fc`, `fmt_rate`, `make_proxy`, `now_cn` | 无状态纯函数工具集合 |
| `core/event.py` | `user_key`, `group_id`, `is_group_message`, `is_self_message`, `extract_at_qq`, `get_platform_adapter_name`, `plain_result`, `markdown_result`, `image_result` | 跨 OneBot / QQ 官方 / KOOK 的事件提取（含 `group_openid`/`channel_id` 回退）与结果构造 |
| `core/http.py` | `BaseHTTPClient` | 统一复用 `aiohttp.ClientSession`、透传 `http_proxy`、`trust_env` 及 `_read_json()` 容错 |
| `core/storage.py` | `UserStore`, `GroupConfigStore`, `atomic_write_json`, `read_json` | 基于异步锁与 `.json.tmp` 原子替换的持久化存储（支持 UTF-8 BOM） |
| `core/pending.py` | `PendingManager[T]` | 管理带超时的交互等待会话（`绑定水鱼` / `同步数据`），重入取消旧超时任务 |
| `core/context.py` | `PluginRuntime`, `UserCredentials`, `BIND_HINT` | 组装全部客户端/存储/曲库/封面缓存，管理落雪 OAuth per-user 锁自动续期、QQ 官Bot 凭据发现与面板同步 |

### 外部客户端层 `clients/`
| 模块 | 核心导出 | 职责说明 |
|---|---|---|
| `clients/divingfish.py` | `MaimaiAPI` | 水鱼现代/传统查分接口（`/player/record`、`/player/records`、`/query/player` 等）+ Yuzuchan 别名/投票 HTTP 接口 |
| `clients/lxns.py` | `LxnsAPI` | 落雪 maimai & CHUNITHM API + OAuth2 授权码交换/刷新（所有用户接口显式传入 `access_token`，无共享状态） |
| `clients/qr_sync.py` | `QRSyncService`, `extract_sgid`, `is_valid_sgid`, `sgid_fresh`, `SyncResult` | 基于 `maimai-py==1.6.0` 的 `SGWCMAID` 二维码解析、防重放及上传至水鱼/落雪 |
| `clients/cover.py` | `CoverCache` | 并发封面下载与永久本地缓存（水鱼 5 位补零 `.png`/`.jpg` + 落雪回退），并提供 `get_image_url()` 头像短超时下载与 `avatars/` 缓存 |
| `clients/qqbot_panel.py` | `QQBotPanelClient`, `PanelCommandItem`, `DEFAULT_QQBOT_COMMANDS`, `display_width` | 对接腾讯 QQ 开放平台 `/v2/panels` 自动创建与幂等更新 20 条常用指令 |

### 领域数据层 `data/`
| 模块 | 核心导出 | 职责说明 |
|---|---|---|
| `data/unified.py` | `UnifiedScore`, `compute_dx_stars`, `from_divingfish_chart`, `from_lxns_maimai`, `from_chunithm` | 抹平水鱼/落雪/中二三端结构差异，计算 0–5 颗 DX 星数 |
| `data/mai_data.py` | `MusicDataManager`, `MusicList`, `AliasList`, `GuessManager` | 舞萌曲库/别名/版牌定数双索引管理（`by_id`、`by_title` O(1) 查找）、现行 Rating 公式 `compute_ra()`、猜歌轮次状态机 |
| `data/chu_data.py` | `ChuDataManager`, `ChuSong`, `chu_rating`, `chu_rank_label` | CHUNITHM 曲库/别名/定数缓存与截断制两位小数 Rating 计算 |

### 图片渲染层 `render/`
| 模块 | 核心导出 | 职责说明 |
|---|---|---|
| `render/assets/` | `b50_bg.jpg`, `b50_banner.jpg` | 原创晴空棱镜主背景与顶栏横幅素材（无第三方人物/版权风险） |
| `render/font.py` | `get_font`, `get_num_font` | 跨平台（Linux/macOS/Windows）CJK 字体与圆体数字/英文徽章字体缓存加载 |
| `render/badges.py` | `make_gradient_rect`, `render_rating_plate`, `render_course_badge`, `render_chart_type_pill`, `render_rank_badge`, `render_fc_badge`, `render_fs_badge`, `render_dx_stars`, `render_default_avatar` | `3x` 超采样 `LANCZOS` 抗锯齿徽章绘制与内存 LRU 缓存 |
| `render/b50.py` | `render_b50`, `B50PlayerMeta` | 原创「棱镜晴空街机风」1800px 5 列 B50 渲染器：顶部左栏玩家档案 + 右栏动态推分速查表 + 磨砂分节统计条 + 5 难度发光卡片 |
| `render/board.py` | `render_score_board`, `BoardTheme`, `RightColumns` | B30 使用的通用条形分表引擎 |
| `render/b30.py` | `render_b30` | CHUNITHM B30 图片渲染 |
| `render/help.py` | `render_help` | 由 `commands.help.HELP_SECTIONS` 生成双列帮助卡片图 |
| `render/emoji.py` | `sanitize_emoji` | 将 CJK 字体缺失的 Emoji 替换为可读字符或清理，防止出现豆腐框 |
| `render/image_utils.py` | `pie_chart`, `crop_cover_fft`, `image_to_base64`, `music_picture_path` | 成绩分布饼图（`ginfo`）、猜曲绘随机正方形裁切（`maiguesspic`） |
| `render/cache.py` | `content_hash`, `load_cached`, `save_cache` | 内容哈希图片缓存辅助 |

### 命令业务层 `commands/`
| 模块 | 核心导出 | 职责说明 |
|---|---|---|
| `commands/account.py` | `AccountService` | `绑定QQ` / `unbindqq` / `binddf`（5 分钟监听） / `unbinddf` / `bindlxns` / `unbindlxns` / `account` |
| `commands/admin.py` | `AdminService` | `更改游戏`、`switchprober`、`插件状态`、`gametoggle`、`maiguesstoggle`、`switchalias`、`maiupdate`、`qqpanel` |
| `commands/sync.py` | `SyncService` | `syncdata` 2 分钟待机接收 `SGWCMAID` 二维码并调用 `QRSyncService` 同步 |
| `commands/nlp.py` | `NlpService` | 统一管理无前缀自然语言正则路由（猜歌抢答、分数计算、运势、定数表、进度、别名等） |
| `commands/score_common.py` | `resolve_lxns_player`, `prefetch_covers`, `render_image_async` | 落雪 OAuth/好友码/QQ 自动降级解析、封面并发预取与非阻塞线程池渲染包装 |
| `commands/mai_score.py` | `mai_b50_handler`, `lxns_mai_b50_handler`, `mai_minfo_handler`, `lxns_mai_minfo_handler`, `mai_ginfo_handler`, `mai_score_line_handler`, `mai_score_calc_handler`, `mai_ranking_handler`, `mai_my_ranking_handler` | maimai 查分渲染与 Markdown 回退（自动填充 `max_dx_score` 与短超时头像拉取） |
| `commands/chu_score.py` | `chu_b30_handler`, `chu_minfo_handler`, `chu_search_handler`, `chu_id_handler`, `chu_alias_query_handler`, `chu_search_alias_handler` | CHUNITHM 全部查分与搜歌业务 |
| `commands/mai_search.py` | `mai_search_*_handler`, `mai_query_by_id_handler` | 舞萌 7 维度搜歌 |
| `commands/mai_table.py` | `mai_rating_table_handler`, `mai_rise_score_handler`, `mai_plate_progress_handler`, `mai_level_progress_handler` | 定数表、现行算法推分建议、版牌与等级进度 |
| `commands/mai_guess.py` | `mai_guess_music_handler`, `mai_guess_solve_handler`, `mai_guess_pic_handler`, `mai_reset_guess_handler` | 群聊文字猜歌与曲绘猜歌（基于轮次 ID 防并发串轮） |
| `commands/alias.py` | `AliasPushService`, `update_alias_handler`, `alias_*_handler` | 公共别名投票、本地别名添加、Yuzuchan WebSocket 推送守护任务 |
| `commands/fun.py` | `daily_fortune_handler`, `mai_what_handler`, `random_song_handler` | 每日运势（按日期+用户哈希确定性生成）与随机选曲 |
| `commands/help.py` | `HELP_SECTIONS`, `build_help_text`, `ADMIN_HELP_TEXT`, `help_handler`, `admin_help_handler` | 帮助菜单唯一数据源 |

---

## 3. 核心运行链路

### 3.1 插件生命周期（`initialize` / `terminate`）

```text
MaiChuPlugin.__init__(context, config)
  ├─ 获取数据目录 data_dir = StarTools.get_data_dir("astrbot_plugin_hachikei_chunimai")
  ├─ 初始化 PluginRuntime（MaimaiAPI, LxnsAPI, QQBotPanelClient, UserStore, GroupConfigStore, MusicDataManager, ChuDataManager, 双游戏 CoverCache）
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
  ├─ AccountService.cancel_all() / SyncService.cancel_all()
  ├─ AliasPushService.stop()（cancel 并 await 退出）
  └─ PluginRuntime.close()（关闭 GuessManager 任务、QRSyncService、双 CoverCache、QQBotPanelClient、MaimaiAPI、LxnsAPI）
```

### 3.2 全局消息 `_on_message` 三级路由

非 `@command` 触发的纯文本消息进入 `MaiChuPlugin._on_message(event)`：
1. 过滤已禁用群与机器人自身消息（`is_group_disabled` / `is_self_message`）。
2. **`account.try_pending(event)`**：若用户正处于 5 分钟 `绑定水鱼` 等待态且发送的不是其它指令，捕获消息作为 `Import-Token` 校验并保存（KOOK 平台可选自动撤回）。
3. **`sync.try_pending(event)`**：若用户处于 2 分钟 `同步数据` 等待态，提取 `SGWCMAID` 字符串并完成二维码上传。
4. **`nlp.handle(event)`**：
   - 若为舞萌模式且在群聊内，先调用 `mai_guess_solve_handler()`；**仅当猜中并产出回复时拦截退出**，未猜中继续走后续正则。
   - 依次匹配分数计算、今日运势、`mai什么`、随机选歌、分数线、定数表、版牌/等级进度、推分建议、别名查询与别名反查。

### 3.3 凭据与游戏解析优先级

- **查询游戏解析（`PluginRuntime.resolve_game`）**：`个人设置 (UserStore)` > `群默认 (GroupConfigStore)` > `"maimai"`。
- **QQ 号解析（`PluginRuntime.get_qq`）**：消息中的 `@提及 QQ` > `UserStore` 绑定 QQ。
- **水鱼 B50 / minfo 凭据**：显式指定用户名（命令参数） > 群友 `@QQ` > 用户绑定 `Import-Token` > 用户绑定 `QQ` > 全局开发者 Token（兼容旧配置）。
- **落雪 Token 刷新（`PluginRuntime.get_lxns_token`）**：使用 per-user `asyncio.Lock` 防并发重复刷新；若 `time.time() < expires_at - 60` 直接复用，否则用 `refresh_token` 换新并持久化新的 `expires_at`。

---

## 4. 运行时持久化数据布局

`StarTools.get_data_dir("astrbot_plugin_hachikei_chunimai")` 独立于插件源码目录存放持久化数据（例如 Docker 容器内 `/AstrBot/data/plugin_data/astrbot_plugin_hachikei_chunimai`）：

```text
<plugin_data>/
├── users.json                 # 用户绑定：qq / game_mode / divingfish_token / lxns_token / refresh / expires_at
├── prober.json                # 群配置：group_prober / group_game_mode / disabled_groups / guess_disabled / alias_push_sessions
├── chunithm/
│   └── song_data.json         # CHUNITHM 曲库与定数本地缓存
└── static/
    ├── music_data.json        # 水鱼 maimai 曲库缓存
    ├── music_chart.json       # 水鱼全服统计缓存
    ├── music_alias.json       # 舞萌别名缓存（含本地自定义别名）
    ├── avatars/               # B50 玩家头像本地缓存（qq_<qq>.png / lxns_icon_<id>.png）
    ├── cover/                 # maimai 歌曲封面永久缓存（<df_id>.png）
    └── cover_chu/             # CHUNITHM 歌曲封面永久缓存（<chu_id>.png）
```

> 所有更新或覆盖插件源码目录的操作**严禁**清理或覆盖 `<plugin_data>/`。
