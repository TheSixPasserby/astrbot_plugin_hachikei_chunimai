# 开发、测试与部署运维指南（Development & Operations）

> 适用版本：`v0.5.2`  
> 相关文档：[AGENTS.md](../AGENTS.md) · [ARCHITECTURE.md](ARCHITECTURE.md) · [API_AND_INTEGRATIONS.md](API_AND_INTEGRATIONS.md)

---

## 1. 常见开发任务 SOP

### 1.1 新增用户或管理员命令
1. **编写处理函数**：在 `commands/` 对应领域模块中添加 `async def xxx_handler(event: AstrMessageEvent, ...)`（使用 `core.event.plain_result` / `markdown_result` / `image_result` 产出结果，**不要在 async generator 中 `return <value>`**）。
   - 若涉及耗时外部请求或渲染，优先复用 [commands/score_common.py](../commands/score_common.py) 中的 `render_image_async()` 与 `prefetch_covers()`。
   - 管理员命令开头统一校验 `if not self.rt.is_admin(event): ...`。
2. **注册路由与描述**：在 [main.py](../main.py) 的 `MaiChuPlugin` 上添加 `@command("主命令", alias={...})`，调用 `self.rt.is_group_disabled(event)` 检查群开关，并**务必填写一行简洁中文 docstring**（由 `tests/test_qqbot_panel.py` 强制校验）。
3. **更新帮助文本与图表**：将新命令补充到 [commands/help.py](../commands/help.py) 的 `HELP_SECTIONS`（或 `ADMIN_HELP_TEXT`），[render/help.py](../render/help.py) 会自动同步更新帮助图片。
4. **若需同步至 QQ 官方指令面板**：调整 [clients/qqbot_panel.py](../clients/qqbot_panel.py) 的 `DEFAULT_QQBOT_COMMANDS`（总数 `<= 20`，`name` 无 `/`，显示宽度 `name <= 14`、`desc <= 28`）。

### 1.2 新增自然语言无前缀指令
- 在 [commands/nlp.py](../commands/nlp.py) 顶部预编译模块级正则 `_XXX_RE = re.compile(...)`，然后在 `NlpService.handle()` 根据指令前后缀指定目标曲库。
- **注意**：不要破坏群聊猜歌优先级——猜歌仅在实际命中时才提前 `return`。

### 1.3 新增外部 HTTP 客户端 / API 方法
- 继承 [core/http.py](../core/http.py) 的 `BaseHTTPClient`，通过 `self._get_session()` 与 `proxy=self.http_proxy` 发请求；若需要宽松处理空响应体（如 `200 ""` / `204`），请参考 [clients/qqbot_panel.py](../clients/qqbot_panel.py) 的 `_request_json()`。
- **严禁**在实例字段中保存任何用户级凭据；所有用户态方法显式接收 `token` / `access_token`。
- 在包入口 [__init__.py](../__init__.py) 装配常驻客户端，在 `PluginRuntime.close()` 关闭。临时客户端参照 `DSHistoryManager.refresh_from_remote()`，在 `finally` 中关闭。

### 1.4 调整 B50 / B30 / O30 / 完成表 / 趋势图 / 帮助图渲染与预览验收
1. 官方游戏素材位于 [render/assets/game/](../render/assets/game/)，由 [render/sprites.py](../render/sprites.py) 统一加载与缓存；缺失素材时由 [render/badges.py](../render/badges.py) 与渐变背景无缝回退。
2. 新增半透明视觉层请使用独立图层 + `alpha_composite()` 或 `tint_white()`/`tint_dark()` 实色混合，禁止在主 `RGBA` 画布直接用 `ImageDraw` 覆写低 Alpha 色块。
3. 运行全套离线预览并实际打开图片审查（重点检查文字截断、豆腐框、配色对比度及边缘留白）：
   ```bash
   python tools/preview_b50.py /tmp/b50_preview.png circle
   python tools/preview_b50.py /tmp/b50_magical.png magical
   python tools/preview_b30.py /tmp/b30_preview.png  # 同时生成 /tmp/o30_preview.png
   python tools/preview_extra.py
   python tools/preview_help.py
   ```

运行 `python tools/preview_extra.py` 可离线检查推分路线卡与玩家画像卡。输出为 `/tmp/rating_plan_{mai,chu}_preview.png` 和 `/tmp/profile_card_{mai,chu}_preview.png`，每款游戏各两张。

两张帮助图输出到 `/tmp/help_preview.png` 和 `/tmp/help_chu_preview.png`。修改 `HELP_SECTIONS` 后运行 `python -m pytest tests/test_wave7_audit.py -q`，检查各列实际字宽和行高。依赖已缓存时可离线运行全套测试。

```bash
UV_OFFLINE=1 uv run --no-project --with-requirements requirements.txt --with pytest python -m pytest tests -q
```

#### 分表性能复测

在仓库根目录运行 `python tools/benchmark_boards.py --runs 7`，复用预览脚本的模拟成绩和曲绘。每种分表先绘制一次，再取后续各轮的中位数。分别报告绘制、图片与 Base64 编码、两阶段总耗时及传输体积。各列独立计算中位数。首次绘制可能复用前一张图已加载的素材。结果不包含查分器请求、头像与曲绘下载或消息发送。

命令层通过 `card_to_base64` 编码。至少 50 万像素且边长不超过 65500 的不透明 RGB/RGBA 卡片使用 JPEG 质量 90，关闭色度下采样。其余图片及 JPEG 编码失败时使用 PNG。打开调试日志可查看预取曲绘、排队、绘制与编码耗时。每个游戏最多缓存 128 张缩略图，单张曲绘等待超过 4 秒时本次使用占位图。

每款游戏只缓存最近一张高度不超过 2100 像素的公共底图。两张底图按 1800 像素宽计算合计最多约 29 MiB，不含其他素材缓存。带个人背景框的请求绕过底图缓存。调整布局后同时检查长筛选条件、同曲号不同封面、素材缺失和两名玩家并发出图。

### 1.5 版本号发布 Checklist
- 同步更新 [metadata.yaml](../metadata.yaml) 的 `version` 与 [main.py](../main.py) `@register(..., "<version>", ...)`（由 `tests/test_plugin_load.py` 自动检验一致性）。
- 更新 [CHANGELOG.md](../CHANGELOG.md)，若变更配置项同步修改 [_conf_schema.json](../_conf_schema.json) 与 [README.md](../README.md)。

---

## 2. 完整测试套件索引（58 个测试文件，780 项测试）

共享夹具：[tests/conftest.py](../tests/conftest.py) — 自动将仓库根路径注册为包 `astrbot_plugin_hachikei_chunimai`，确保无论工作目录名称如何都能隔离稳定运行。

| 分类 | 测试文件 | 核心验证内容 |
|---|---|---|
| **推分规划** | `test_rating_planner.py`, `test_rating_planner_cmd.py`, `test_render_rating_plan.py` | 规划、双游戏 NLP、封面失败、路线卡与文字回退 |
| **Wave 14 图文命令** | `test_wave14_wiring.py` | 对比、清牌路线、底分分析、OP 和双游戏分数线的图片编码、文字回退、用法与注册。运行 `tools/preview_extra.py` 在 `/tmp` 生成 9 张新增预览 |
| **玩家画像与 OP** | `test_chu_op.py`, `test_player_stats.py`, `test_swarm_commands.py` | 按曲与按谱面统计、画像数据、命令注册与图文输出 |
| **全曲分表与固定路由** | `test_chu_o30_and_no_switch.py` | `b50` 固定舞萌，`b30`、`o30` 固定中二。覆盖全曲排名、接口回退、单分区渲染、别名和帮助主题 |
| **双主题与新命令** | `test_wave7_audit.py` | 116 个命令的异步生成器与中文说明、图鉴分页、双主题文字边界、JP 色标、NLP 误触与客户端回收 |
| | `test_ds_history.py`, `test_plates.py`, `test_song_card_and_ext.py`, `test_wave8_rise_plate.py` | 快照刷新及回退、日服表、牌子与称号、单曲卡、头像、拟合定数、中二 B50/推分与版牌进度卡 |
| | `test_milestone2_ginfo_scoreline_chu.py`, `test_milestone3_dan_ping.py` | 2027 高清 ginfo 卡、双游戏精确分数线、落雪版牌/等级进度、中二四维搜歌、四曲段位卡与 `maiping` |
| **架构与回归守护** | `test_plugin_load.py` | `MaiChuPlugin` 实例化、`self.*` 属性解析、116 个命令注册完整、`metadata.yaml` 与 `main.py` 版本一致（兼容真实 AstrBot 与 Stub） |
| | `test_credential_isolation.py` | 锁定 `LxnsAPI` / `MaimaiAPI` 无用户态可变共享凭据 |
| | `test_qr_sync_migration.py` | 锁定 `maimai-py==1.7.0` / `maimai-ffi>=0.7.2`、禁用 `developer_token`、Aime `errorID: 54` 异常映射与 SOCKS 代理容错（未安装 `maimai-py` 时自动 skip） |
| | `test_refactor_regressions.py` | 锁定 `v0.5.0` 修复的 10 个核心 Bug 与英文命令入口 |
| | `test_api_compliance.py` | 锁定水鱼现代 `/player/record(s)`、版牌映射、落雪 OAuth `expires_in`、`403` 映射、Standard/DX ID 区分 |
| | `test_qqbot_panel.py` | 锁定 20 条默认面板指令格式/双宽/与 `main.py` 对齐、全 `@command` docstring、`sync_commands` 幂等与管理员权限 |
| **账号、权限与存储** | `test_account.py` | `绑定QQ` 存储、`Import-Token` pending 生命周期、`user_key` / `group_id` 提取 |
| | `test_unbind_qq.py` | `解绑QQ` 幂等清理与三端解绑命令完整性 |
| | `test_token_lifecycle.py` | 落雪 OAuth Token 写入、过期时间判断与自动续期触发 |
| | `test_df_token_query.py` | 水鱼 `Import-Token` 优先于 QQ 查询与无凭据错误提示 |
| | `test_group_config_store.py` | 并发写锁保护下的群查分器与开关持久化 |
| | `test_admin.py` | 查分器别名映射与 `get_prober()` |
| | `test_sync.py`, `test_sgid_functions.py` | `SGWCMAID` 提取、归一化、180s 时效与未装依赖友好报错 |
| **数据与业务计算** | `test_unified.py` | DivingFish / Lxns / CHUNITHM → `UnifiedScore`、ID 映射、B40 与理想升档公式 |
| | `test_filters.py` | 舞萌 & 中二通用「随心配」筛选解析（分类、2026 版本、寸/锁/星标/纯/仅/理想/拟合/防误触） |
| | `test_prober_ext.py` | B40 / R50 / 歌50 / 随心配 / 分数列表 / 完成表与定数表 / 底分趋势 / 段位表与随机段位 / 封面 / 正则与版本搜歌 / 个人数据源 |
| | `test_mai_letter.py` | 舞萌开字母群聊状态机与清理 |
| | `test_optimizations.py` | 查分优先级、并发预取、封面缓存失效恢复与异步写安全回归测试 |
| | `test_music_data_init.py`, `test_mai_data_functions.py` | `MusicDataManager` 初始化、搜索与现行 `compute_ra()` 计算 |
| | `test_chu_functions.py` | CHUNITHM 评级阈值与两位小数截断 `chu_rating()` |
| | `test_level_progress.py`, `test_rise_suggestion.py` | 等级进度过滤与推分建议（锁定难度索引不跨谱推荐） |
| | `test_alias_push_session.py`, `test_nlp_service.py` | 群别名推送开关状态与自然语言路由行为 |
| | `test_fun.py`, `test_make_proxy.py` | 每日运势确定性、代理 URL 规范化 |
| **渲染与资源缓存** | `test_render_b50.py`, `test_sprites.py` | 50 曲 B50 渲染（3 主题 + 个性化外观）、12 档 Rating 框、官方贴图与缺失降级 |
| | `test_render_b30.py`, `test_render_extra.py`, `test_render_help.py` | B30（含 ULTIMA / WORLD'S END）、完成表/未完成表/定数表、底分趋势图与双栏官方主题帮助海报校验 |
| | `test_cover_cache.py`, `test_image_base64.py`, `test_emoji_sanitize.py` | 封面 5 位补零/.jpg 回退/占位图、Base64 编码、Emoji 清理防豆腐框 |

---

## 3. 测试、CI 与线上部署运维

### 3.1 CI 流水线（[.github/workflows/ci.yml](../.github/workflows/ci.yml)）
- 触发：`push` / `pull_request` 至 `main` 分支（Python `3.10`、`3.11`、`3.12`）。
- 流程：安装 `requirements.txt` 与 `pytest` → `python -m pytest tests -q` → 全仓库 `ast.parse` 语法烟测。

### 3.2 在 AstrBot Docker 容器内运行全量测试
在已部署 `maimai-py==1.7.0` 的 AstrBot 生产容器中测试，不污染插件源码目录（不留 `__pycache__` 和 `.pytest_cache`）：

```bash
docker exec \
  -e PYTHONDONTWRITEBYTECODE=1 \
  -w /AstrBot/data/plugins/astrbot_plugin_hachikei_chunimai \
  astrbot pytest tests -v -o cache_dir=/tmp/pytest_cache
```

### 3.3 从本地同步更新至服务器（macOS 部署注意事项）
1. **严禁使用 macOS 默认 `tar`**：会附带 `._*` AppleDouble 垃圾文件污染 Linux/Windows 挂载卷及 `git status`。请使用 Python `tarfile` 过滤 `._*`、`.DS_Store`、`__pycache__`、`.pytest_cache` 后生成部署归档。
2. **严禁直接覆盖删除后不备份**：更新前将旧插件目录打包备份至插件目录外（例如 `/tmp/`；不要放在 `data/plugins/` 内以免被 AstrBot 当作重复插件扫描）。
3. **清理已删模块与旧 `command/` 目录，保护 `plugin_data/`**：解压新版本前清空旧插件源码目录中的过期 `.py` 与缓存，但**绝不要触碰** `data/plugin_data/astrbot_plugin_hachikei_chunimai/`（用户绑定、群配置与封面缓存均在此处）。
4. **重启容器注意**：使用 `docker restart astrbot` 重载插件；避免随意 `docker rm` 重建容器，否则可能丢失容器可写层中预装的系统依赖（如 `maimai-py` 或运行库）。
