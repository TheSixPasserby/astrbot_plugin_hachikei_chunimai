# AGENTS.md — Coding Agent Handoff & Repository Guide

> 适用对象：Codex / Claude Code / Antigravity / Cursor 等阅读本仓库的 AI Coding Agent 与人类维护者。
> 基准版本：`v0.5.2`（AstrBot `>=4.5.2`，Python `>=3.10`）。

## 1. 项目一句话定位

`astrbot_plugin_hachikei_chunimai` 是 **AstrBot** 综合音游插件，支持 **maimai DX** 与 **CHUNITHM**：
- 双查分器后端（**水鱼 DivingFish** + **落雪咖啡屋 Lxns**）：官方高清游戏素材 B50 / AP50 / B40 / R50 / 歌50 / B30 / O30 图表渲染、通用「随心配」组合筛选、高清完成表/未完成表/定数表、底分趋势折线图、单曲 `minfo`、全服统计 `ginfo`、分数线、排行榜、推分建议、段位表/随机段位与个人主题/外观定制
- 10 维度搜歌（曲名 / 定数 / BPM / 曲师 / 谱师 / ID / 别名 / 正则 / 版本 / 随心配条件搜索）与 3 款群聊猜歌游戏（文字猜歌 + 曲绘裁切猜歌 + 舞萌开字母）
- 公共别名投票、Yuzuchan WebSocket 别名推送、本地群别称与趣味工具（`roll` / `sjcj` / `秋什么` / `maijacket`）
- 基于 `maimai-py==1.7.0`（`maimai-ffi==0.7.2`）的 `SGWCMAID` 街机二维码同步至水鱼 / 落雪
- 基于 QQ OpenAPI v2 `/v2/panels` 的 QQ 官方机器人指令面板自动注册与同步

---

## 2. 必须遵守的架构红线（Hard Invariants）

改动任何代码前，先确认不触犯以下由单元测试与架构约束锁定的红线：

1. **严格单向依赖 DAG（禁止反向导入）**
   ```text
   main.py ─▶ commands/ ─▶ render/ ─▶ data/ ─▶ clients/ ─▶ core/
   ```
   - `core/` 零业务依赖；`render/` 仅消费 `data.unified.UnifiedScore` 与纯基础类型，**不得**导入 `data/mai_data.py`、`data/chu_data.py`、`clients/` 或 `commands/`。
   - 新增或移动文件时同步检查循环依赖与包导入。

2. **严禁共享用户凭据（由 `tests/test_credential_isolation.py` 锁定）**
   - `MaimaiAPI`（`clients/divingfish.py`）、`LxnsAPI`（`clients/lxns.py`）与 `QQBotPanelClient`（`clients/qqbot_panel.py`）实例在全插件内单实例复用，**禁止**在客户端实例属性上保存任意用户的 OAuth Token、Import-Token 或 refresh_token；所有用户态方法必须显式传参。

3. **禁止出现 `developer_token`（下划线拼写）（由 `tests/test_qr_sync_migration.py` 锁定）**
   - `maimai-py==1.6.0` 已彻底移除 `DivingFishProvider(developer_token=...)`，改用账号 OAuth（`client_id` / `client_secret`）或 `Import-Token`。
   - **水鱼 HTTP 头仍使用 `"developer-token"`（连字符）**，请勿与下划线拼写混淆；全源码中 `core/`、`clients/`、`data/`、`commands/`、`render/`、`main.py` 均不得出现字符串 `developer_token`。

4. **命令注册与 Async Generator 规范（由 `tests/test_plugin_load.py` & `tests/test_qqbot_panel.py` 锁定）**
   - 所有命令处理函数（`commands/` 下）必须是 `async def` 异步生成器，通过 `yield plain_result/markdown_result/image_result(...)` 返回消息，**严禁在 async generator 内 `return <value>`**。
   - `main.py` 中所有 `@command(...)` 方法必须保留/编写简洁中文 docstring（供 AstrBot WebUI 指令管理展示）。
   - `metadata.yaml` 的 `version` 必须与 `main.py` `@register(..., "<version>", ...)` 完全一致。

5. **统一生命周期与资源回收**
   - 外部 HTTP 客户端统一继承 `core.http.BaseHTTPClient`（复用 `ClientSession`、统一 `http_proxy` 与 `_read_json` 容错）。
   - 限时交互等待（如 `绑定水鱼`、`同步数据`）统一使用 `core.pending.PendingManager[T]`，重入自动取消旧超时任务，并在 `terminate()` 中 `cancel_all()`。
   - 新增客户端 / 后台任务必须在 `PluginRuntime.close()` 或 `MaiChuPlugin.terminate()` 中关闭。

---

## 3. 快速定位地图（Domain → File & Symbol）

| 领域 / 需求 | 目标文件 | 核心类 / 入口函数 |
|---|---|---|
| 插件入口 / 命令注册 | [main.py](main.py) | `MaiChuPlugin`（`@register` + 116 个 `@command` + `_on_message`） |
| 全局运行时 / 凭据解析 | [core/context.py](core/context.py) | `PluginRuntime`, `UserCredentials`, `BIND_HINT` |
| 用户与群存储（JSON 原子写） | [core/storage.py](core/storage.py) | `UserStore`, `GroupConfigStore`, `atomic_write_json` |
| 跨平台事件与结果构建 | [core/event.py](core/event.py) | `user_key`, `group_id`, `plain_result`, `markdown_result`, `image_result` |
| 通用工具 / ID 映射 | [core/utils.py](core/utils.py) | `lxns_id_to_df`, `df_id_to_lxns`, `parse_diff_index`, `make_proxy` |
| 水鱼 & Yuzuchan 客户端 | [clients/divingfish.py](clients/divingfish.py) | `MaimaiAPI` |
| 落雪客户端（mai + chu） | [clients/lxns.py](clients/lxns.py) | `LxnsAPI` |
| 扫码同步客户端（maimai-py） | [clients/qr_sync.py](clients/qr_sync.py) | `QRSyncService`, `extract_sgid`, `sgid_fresh` |
| 封面 & 头像/名片缓存 | [clients/cover.py](clients/cover.py) | `CoverCache.get`, `get_many`, `get_image_url` |
| QQ 官方指令面板客户端 | [clients/qqbot_panel.py](clients/qqbot_panel.py) | `QQBotPanelClient`, `PanelCommandItem`, `DEFAULT_QQBOT_COMMANDS` |
| 统一成绩模型、B40 与理想升档 | [data/unified.py](data/unified.py) | `UnifiedScore`, `compute_dx_stars`, `compute_mai_b40_ra`, `bump_mai_ideal_achievement`, `bump_chu_ideal_score` |
| 通用「随心配」组合筛选引擎 | [data/filters.py](data/filters.py) | `QueryFilter`, `parse_mai_filter`, `parse_chu_filter`, `match_mai_chart`, `match_mai_score`, `match_chu_chart`, `match_chu_score` |
| 舞萌曲库 / 别名 / Rating / 猜歌 / 段位 | [data/mai_data.py](data/mai_data.py), [data/courses.json](data/courses.json) | `MusicDataManager`, `MusicList`, `AliasList`, `GuessManager` |
| 中二曲库 / 别名 / Rating | [data/chu_data.py](data/chu_data.py) | `ChuDataManager`, `chu_rating`, `chu_rank_label` |
| 双游戏定数历史与日服定数表 | [clients/ds_history.py](clients/ds_history.py), [data/ds_history.py](data/ds_history.py), [render/ds_history.py](render/ds_history.py) | `DSHistoryClient`, `DSHistoryManager`, `render_ds_history_card`，内置 `data/mai_ds_history.json`、`data/chu_ds_history.json` |
| 牌子、称号、头像 | [data/plates.py](data/plates.py), [commands/plate_catalog.py](commands/plate_catalog.py), [commands/collections.py](commands/collections.py), [render/plate_preview.py](render/plate_preview.py) | `find_plates`, `find_collection`, `render_plate_card`, `render_plate_gallery`, `render_avatar_gallery` |
| 高清单曲卡、全服统计与段位卡 | [commands/song_card.py](commands/song_card.py), [render/song_card.py](render/song_card.py), [render/ginfo.py](render/ginfo.py), [render/dan.py](render/dan.py) | `build_card`, `song_picture`, `render_song_card`, `render_ginfo_card`, `render_dan_card` |
| 官方高清游戏素材贴图加载 | [render/sprites.py](render/sprites.py), [render/assets/game/](render/assets/game/) | `load_game_sprite`, `compose_dx_stars_sprite`, `compose_chu_class_emblem`, `mai_course_sprite_index` |
| B50 / AP50 渲染（PRiSM/CiRCLE/MAGiCAL） | [render/b50.py](render/b50.py) | `render_b50`, `B50PlayerMeta`, `render/badges.py` |
| B30 / O30 / 共享画布（CHUNITHM X-VERSE-X） | [render/b30.py](render/b30.py), [render/canvas.py](render/canvas.py) | `render_b30`, `B30PlayerMeta`, `draw_ambient_card_base` |
| 高清完成表 / 未完成表 / 定数表 / 趋势图 | [render/completion.py](render/completion.py), [render/trend.py](render/trend.py) | `render_completion_table`, `CompletionItem`, `render_rating_trend`, `TrendPoint` |
| 推分规划与玩家画像 | `commands/prober_ext.py`、`data/rating_planner.py`、`data/player_stats.py`、`render/rating_plan.py`、`render/profile_card.py` | `rating_plan_handler`、`player_profile_handler` 在命令层转换展示数据，末尾加 `文字` 可跳过渲染 |
| 双游戏对比、清牌路线与底分分析 | `commands/prober_ext.py`、`data/player_compare.py`、`data/plate_roadmap.py`、`data/b50_analysis.py` | `player_compare_handler`、`plate_roadmap_handler`、`best_analysis_handler`，图文路由见 `tests/test_wave14_wiring.py` |
| 双游戏分数线 | `commands/mai_score.py`、`commands/chu_score.py`、`render/scoreline_card.py` | 两种输出共用原有加权计算 |
| 中二 Over Power | `commands/prober_ext.py`、`data/chu_op.py` | `chu_op_handler`、`analyze_chu_op`，默认按曲，`chuop 按谱面 5` 逐谱统计 |
| 扩展查分 / 随心配 / 段位 / 趋势 / 封面 | [commands/prober_ext.py](commands/prober_ext.py), [commands/score_common.py](commands/score_common.py) | `mai_b40_handler`, `recent_50_handler`, `custom_best_handler`, `completion_table_handler`, `rating_trend_handler`, `dan_course_handler` |
| 舞萌开字母 | [commands/mai_letter.py](commands/mai_letter.py) | `LetterGameService` |
| 帮助菜单（双栏官方主题图文同源） | [commands/help.py](commands/help.py), [render/help.py](render/help.py) | `HELP_SECTIONS`, `build_help_text`, `ADMIN_HELP_TEXT`, `render_help` |
| 自然语言路由 | [commands/nlp.py](commands/nlp.py) | `NlpService.handle` |
| 账号 / 外观偏好 / 管理 / 扫码流程 | [commands/account.py](commands/account.py), [commands/admin.py](commands/admin.py), [commands/sync.py](commands/sync.py) | `AccountService`, `AdminService`, `SyncService` |

---

## 4. 已知框架与平台坑点（Production Gotchas）

1. **AstrBot 启动阶段顺序**：在 AstrBot 宿主机生命周期中，`plugin_manager.reload()` **早于** `platform_manager.initialize()` 执行，因此在 `PluginRuntime.initialize()` 时 `platform_manager.get_insts()` 尚为空。`discover_qqbot_credentials()` 必须优先扫描 `context.get_config()["platform"]` 再回退到 `get_insts()`。
2. **QQ 官方 `/v2/panels` 限制**：
   - `PanelItem.name` **禁止加前导 `/`**（客户端点击 `type="command"` 时会自动填入 `/`）。
   - 单面板最多 **20** 条，且按显示宽度（非 ASCII=2，ASCII=1）限长：`name <= 14`、`desc <= 28`；超长会返回 `HTTP 400: 超出数量限制`。
   - `PUT /v2/panels/{panel_id}` 成功时可能返回空响应体 `""`，不能直接假定响应体必定可 `json.loads`。
3. **Pillow RGBA 绘制陷阱**：
   - 在 `RGBA` 图像上直接调用 `ImageDraw.Draw(canvas).rounded_rectangle(..., fill=(r, g, b, low_alpha))` 会直接覆写该区域像素的 Alpha 值，在后续 `.convert("RGB")` 丢弃 Alpha 后会变回 100% 实心色块！半透明层必须用独立图层 + `alpha_composite()`，或使用 `_tint_white()` 混合出不透明浅色。
   - `render/font.py` 的 `get_num_font()` 仅用于 ASCII、数字、`→`、`·`；含中文文本（如表头 `"定数"`）或通用符号必须使用 `get_font()`。
4. **真实 AstrBot 容器下的测试隔离**：
   - 生产容器内 Python `sys.path` 通过 `.pth` 注入了 `/AstrBot`，直接 `import astrbot` 会导入真实框架（真实 `Context()` 需要 11+ 个位置参数且 `StarTools.get_data_dir()` 指向线上路径）。[tests/test_plugin_load.py](tests/test_plugin_load.py) 已对此做了 `monkeypatch` 隔离，新增集成测试时注意不要污染生产 `plugin_data`。
5. **水鱼与落雪数据差异**：
   - `lxns_id_to_df(lxns_id, song_type)` 必须按 `song_type` 区分：`standard` 原样返回（`<10000`），仅 `dx` 且 `<10000` 时 `+10000`。
   - 水鱼官方封面 URL 要求 5 位补零（`{cid:05d}.png`），旧曲或联动曲可能仅存在 `.jpg` 或需通过 `dx - 10000` 回退查找（见 `clients/cover.py`）。
   - 群聊开启猜歌后，`NlpService.handle()` 仅在**实际猜中并产出回复**时拦截事件；未命中时继续往下走其它自然语言规则。

---

6. **分表路由**：`b50` 固定舞萌，`b30` 与 `o30` 固定中二。`commands/chu_score.py` 的 `select_chu_o30` 跨版本按谱面去重，取 Rating 前 30，合计除以 30，无 R10。

7. **定数快照**：包入口 `__init__.py` 注入服务工厂。`rt.ds_history` 保存数据，刷新时临时创建 HTTP 客户端并在 `finally` 关闭。自然语言后缀查不到歌曲时静默，显式命令保留错误提示。

## 5. 标准验证命令

```bash
# 当前含 58 个测试文件、780 项测试。双主题排版与路由边界见 tests/test_wave7_audit.py
# 1. 全量单元测试（本地无 maimai-py 时 test_qr_sync_migration.py 会自动 skip）
python -m pytest tests -v

# 2. AstrBot 容器内完整测试（含 maimai-py==1.7.0，不写入容器内缓存与字节码）
PYTHONDONTWRITEBYTECODE=1 pytest tests -v -o cache_dir=/tmp/pytest_cache

# 3. 全仓库 AST 语法烟测（与 GitHub Actions CI 一致）
python -c "import ast, pathlib; [ast.parse(p.read_text('utf-8')) for p in pathlib.Path('.').rglob('*.py')]; print('Repo AST OK')"

# 4. 离线视觉预览生成（无需启动 AstrBot，适合修改渲染/排版后验收）
python tools/preview_b50.py /tmp/b50_preview.png circle
python tools/preview_b50.py /tmp/b50_magical.png magical
python tools/preview_b30.py /tmp/b30_preview.png
python tools/preview_extra.py
python tools/preview_help.py
```

---

## 6. 延伸阅读文档

- 用户手册与配置命令总览：[README.md](README.md)
- 分层架构、数据流与模块全表：[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- 外部查分器 / QQ 官Bot / 二维码同步协议详解：[docs/API_AND_INTEGRATIONS.md](docs/API_AND_INTEGRATIONS.md)
- 开发 SOP、测试索引、部署与排障规范：[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)
- 版本变更历史：[CHANGELOG.md](CHANGELOG.md)
