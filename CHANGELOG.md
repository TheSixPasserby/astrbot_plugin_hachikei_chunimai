# Changelog

## [Unreleased]

- 舞萌和中二分表新增难度构成及分区统计，突出前三名。舞萌曲卡按难度配色，中二保留原版难度框。单曲卡在没有个人成绩时展示物量分布。
- 分表复用公共背景和空白难度框，玩家信息仅绘制到独立副本。分表和单曲卡使用 Chakra Petch Bold 显示成绩，按字宽调整字号。
- 本地缓存曲绘缩略图，完成表和定数表只读取当前页曲绘。大幅不透明卡片使用原尺寸 JPEG（质量 90、4:4:4），以轻微有损压缩减少编码耗时和发送体积。可用 `python tools/benchmark_boards.py` 离线复测。

- 修复 `maimai-py` 扫码同步因 `maimai-ffi 0.7.1` Aime Chime 鉴权过期触发 `AimeServerError: UnknownError (errorID: 54)` 的问题：升级依赖至 `maimai-py==1.7.0`（含 `maimai-ffi==0.7.2` 与舞萌 DX 2027 适配），并在 `clients/qr_sync.py` 增加 `errorID: 54` 精准提示与宿主 SOCKS 环境变量容错。
- 移除机厅排卡的 6 条命令、群聊报数和本地存储逻辑。街机二维码扫码同步不受影响。

### Wave 14 · 双游戏查分卡片

- 新增 `对比`、`中二对比`、`清牌路线`、`中二清牌路线`、`b50分析` 和 `o30分析`。升级 `chuop`、`mailine` 和 `chuline`，默认高清卡片，末尾加 `文字` 可查看文字。
- 共 116 个注册命令、58 个测试文件、780 项测试。更新双主题帮助海报，新增 9 张离线预览。

### 推分路线卡、玩家画像与中二 Over Power

- 双游戏推分规划默认展示最多 10 步的高清路线卡。新增 `个人分析` 和 `中二个人分析`，展示等级熟练度、擅长分类和徽章分布。两类卡片均支持末尾加 `文字`、`纯文本` 或 `text`，渲染失败自动回退文字。
- 新增 `chuop`，默认按曲统计 OP，支持 `chuop 按谱面 5` 查看逐谱排名与已玩补分榜。
- 更新双主题帮助图和离线预览，QQ 官方面板保持 20 项。

### 中二 O30 与固定查询入口

- `b50` 固定查舞萌，`b30` 固定查中二。新增 `o30`（`chuo30`、`中二o30`），合并新旧版本取 Rating 最高的 30 张谱面，固定除以 30，无 R10。QQ 官方指令面板已加入 `o30`。
- 新增 `中二查歌`、`中二id` 和 `中二minfo`。别名查询在舞萌无匹配时自动查中二。`help 中二` 或 `help chu` 生成深色帮助图。

### 高清全服统计、四曲段位卡、精确双游戏分数线与查分器巡检

- **2027 高清视觉卡片扩展**：新增 `render/ginfo.py`（`ginfo` 升级为 2027 CiRCLE 风格全服统计卡，含官方评级贴图条形图、FC/AP 占比与 2×2 累计指标，保留文字+饼图回退）、`render/dan.py`（`段位表` / `随机段位` 升级为四曲高清挑战卡，集成官方段位徽章、血量规则与个人成绩进度）、`render_plate_progress_card`（`<版牌>进度` 官方牌子进度卡）。
- **精确街机计分公式与中二补全**：重写 `mailine`/`分数线` 为 maimai DX 真实加权计分公式（TAP/HOLD/SLIDE/TOUCH/BREAK 101.0% 满分，支持 SSS+/SSS 等评级简写与 BREAK 50/100/2000 细分）；新增 CHUNITHM 精确分数线（`chuline`/`中二分数线`，1,010,000 满分 JUSTICE/ATTACK/MISS 容错）、中二推分建议（`churise`/`中二推分`）、中二四维搜歌（`chubase`/`chubpm`/`chuartist`/`chucharter`）与双游戏高清封面（`封面`/`中二封面`）。
- **双查分器与运维体检**：为 `<版牌>进度` 与 `<等级><评价>进度` 补齐落雪（Lxns）双查分器支持；新增 `maiping` / `服务器状态` 并发探测水鱼、落雪 API、落雪素材 CDN、柚子别名源连通延迟及本地曲库/快照/扫码模块状态；`查称号` 补齐 `tsearch` 别名。

### 双游戏图鉴、定数对照与帮助海报

- 新增牌子详情、牌子列表、头像与角色图鉴、称号查询及按名称或 ID 设置外观。图鉴采用 2027 游戏背景与 Logo，素材缺失时仍可识别条目。
- 高清单曲卡用红色 ↑ 和蓝色 ↓ 标记 JP 定数差。定数历史支持双游戏离线快照与管理员更新，中二深色变化格采用白字。新增日服定数表、拟合定数查歌、中二 B50、版牌与中二称号完成表。
- 两套帮助海报按列宽调整字号。收紧进度与定数历史的无前缀匹配，避免普通聊天触发查询提示。
- 当前 102 个命令，QQ 面板保留 20 项。共 41 个测试文件、463 项测试，新增图鉴、文字边界、路由及资源回收回归检查。

### 官方高清游戏素材重构（舞萌DX 2027 / CiRCLE PLUS & 中二节奏 2027 / X-VERSE-X）
- **全面替换 AI 背景与自绘 Rating 框为官方高清游戏素材**：新增 `render/assets/game/` 与 `render/sprites.py`，移除旧 AI 生成背景图；内置原版街机字体 `static/fonts/FOT-RodinNTLGPro-EB.otf` 与 `ResourceHanRoundedCN` 圆体（全量覆盖简中/日文/数字）；缺失素材时仍由矢量徽章与渐变自动降级。
- **maimai DX 2027（CiRCLE / CiRCLE PLUS）B50 / AP50 升级**：默认切换至 2027/CiRCLE 主题（支持 `circle`/`prism`/`magical` 三套主题）与 `舞萌DX 2027` Logo；全部评级图标升级为 **CiRCLE 2027 新版评级贴图**；Rating 框全面替换为 **CiRCLE PLUS 原版底框 + 官方数字图集 + 14000+ 右侧 1~4★ 勋章星标**（含 16000+ 虹·極 `kiwami`），并并发拉取 `assets2.lxns.net` 玩家头像、姓名框与背景框。
- **中二节奏 2027（X-VERSE-X）B30 升级**：重构为 5 列 2027 官方素材布局，采用 `中二节奏 2027` Logo 与 X-VERSE-X 背景、6 难度（含黑红 `ULTIMA` 与 `WORLD'S END`）官方高清单曲卡片底框、官方称号条、Class Emblem、原版 `RATING` 数字图集（含 17.00+ `kiwami`）、评级/达成贴图及动态推分速查表。
- **个性化外观与双栏帮助海报**：新增 `设置头像`/`设置牌子`/`设置背景框`/`设置主题`/`设置查分器` 个人偏好命令；升级 `render/help.py` 为舞萌/中二官方主题双栏高清帮助海报。

### Tippy-Bot & 可怜BOT 全套核心功能复刻
- **通用「随心配」组合筛选引擎（`data/filters.py`）**：支持舞萌 DX 与中二节奏的分类、全版本代号（含 2026 彩/镜/丸/环/圆/魔）、谱师、难度、等级/定数、成绩状态（`寸`/`锁`/`名刀`/`理论`/`大将`/`将`/`极`/`神`/`舞舞`/`霸`/`1~5星`/`牛逼`/`越级`/`纯X`/`仅X`）及 `理想`/`拟合`/`随机`/`全`/`含new` 修饰符。
- **扩展查分与高清图表**：新增 `ap50`、`b40`、`r50`/`recent`、`歌50`、随心配 B50/B40/B30、`scorelist`/`cscorelist`、`sjcj` 随机成绩；新增 `render/completion.py`（高清曲绘完成表/未完成表/定数表，支持舞萌与中二）与 `render/trend.py`（底分趋势折线图 `trend`）。
- **段位、搜歌与娱乐系统**：新增 `段位表`、`随机段位`、`maijacket` 高清封面查询、`正则查歌`、`版本查歌`、`条件搜索`、`roll`、`秋什么`、`mai什么 推分`；新增 **舞萌开字母**（`commands/mai_letter.py`）群聊猜歌。
- **底层性能与 2026 查分器适配**：优化查询目标优先级与 `@提及` 凭据隔离、封面异步解码/并发去重/损坏恢复、`ginfo` 展示水鱼 `fc_dist`、落雪全量歌曲 `all=true` 与 `ap_bests`/`recents`/`score/history` 接入。

## v0.5.2 (2026-11-27)

### 视觉重塑（原创「棱镜晴空街机风」B50）
- **原创艺术素材与矢量徽章体系**：新增 `render/assets/`（原创无文字/无版权晴空棱镜背景 `b50_bg.jpg` 与横幅 `b50_banner.jpg`，缺失时平滑渐变降级）与 `render/badges.py`（3x 超采样矢量绘制 11 档 DX Rating 框、段位徽章、`DX`/`STD` 制式胶囊、评级/FC/FS 立体徽章、5 星色阶 DX 星标及原创默认头像）
- **5 列高分辨率卡片网格**：重塑 `render/b50.py`（`1800px` 宽 5 列卡片网格、`Best 35` + `Best 15` 磨砂统计横幅、左侧 7px 发光难度竖条、右侧封面柔和光晕、拆分大号达成率）
- **顶部玩家名片与动态推分速查表**：左栏集成玩家真实头像（落雪头像 / QQ 头像，带缓存与默认头像兜底）、11 档 Rating 框、段位与牌子/称号、旧曲+新曲构成汇总；右栏按玩家当前 B35 地板自动选取相邻 5 个定数并高亮可提分格
- **字体与数据扩展**：升级 `render/font.py` 修复 macOS 字体路径并新增圆润数字/徽章字体加载 `get_num_font()`；`data/unified.py` 与 `commands/mai_score.py` 接入 `max_dx_score` 与 `compute_dx_stars()`，更新 `tools/preview_b50.py` 全 50 曲预览工具

## v0.5.1 (2026-11-27)

### 新增与优化
- **QQ 官方机器人指令面板自动注册**：新增 `clients/qqbot_panel.py`（`QQBotPanelClient` / `DEFAULT_QQBOT_COMMANDS`），在插件启动时自动读取 AstrBot 已启用的 `qq_official` / `qq_official_webhook` 适配器凭据，将 20 条常用命令幂等注册/更新至群聊（`group`）、单聊（`c2c`）、频道（`channel`）与频道私信（`dm`）的 `/v2/panels` 指令面板；新增 `enable_qqbot_cmd_sync` 配置开关与管理员手动强制同步命令 `qqpanel`（别名：`同步QQ指令`、`注册QQ指令`），并在 `插件状态` 中展示面板就绪状态
- **AstrBot WebUI 指令描述补全**：为 `main.py` 全部 `@command` 入口方法补充简洁中文 docstring，方便指令管理面板展示

## v0.5.0 (2026-11-26)

### 架构重构（分层解耦）
- 建立严格单向依赖的分层架构：`main.py` → `commands/` → `render/` → `data/` → `clients/` → `core/`
- **`core/`**：新增统一基础设施层
  - `core/logging.py`（统一 logger，消除 11 处重复 try/except 导入）
  - `core/http.py`（`BaseHTTPClient` 统一 session/timeout/proxy/安全 JSON 解析）
  - `core/event.py`（跨平台消息/群号/QQ提取与结果构造）
  - `core/pending.py`（`PendingManager` 统一超时等待会话，自动取消旧任务与退出回收）
  - `core/context.py`（`PluginRuntime` 集中管理子系统、readiness、双游戏 `CoverCache`、带 per-user 锁的落雪 token 刷新）
  - `core/storage.py`（提取公共 JSON 原子读写，清理未用 `UserRecord` 死代码，`remove_lxns_token` 同步清理 refresh_token 与 expires_at）
- **`clients/`**：收口 `divingfish.py`、`lxns.py`（抽取 OAuth/公共请求基元）、`qr_sync.py`、`cover.py`（复用长连接 ClientSession + 文件句柄安全关闭）
- **`data/`**：收口 `unified.py`、`mai_data.py`（`MusicList`/`AliasList` O(1) 索引、`GuessManager` round_id 与任务生命周期、`add_local_alias`/`resolve_music`/`get_lxns_ds_map` 公开接口，删死代码 `filter_music`）、`chu_data.py`（定数表缓存）
- **`render/`**：抽取 `render/board.py` 共享分表画布引擎合并 B50/B30 重复绘制代码，支持长曲名截断防重叠；`render/image_utils.py` 抽取 `crop_cover_fft` 并让 `pie_chart` 使用中文字体；`render/font.py` 支持包路径字体查找
- **`commands/`**：从 `command/` 迁移并统一消费公开接口；`main.py` 瘦身为约 600 行薄委托路由（50 个 `@command` 全量保留）

### Bug 修复
- **严重**：修复 `NlpService.handle` 在群聊猜歌未命中时无条件 `return` 吞掉所有后续自然语言命令的问题
- **严重**：修复 `mai_rise_score_handler` 落雪路径错调私有 `_user_get` 与未映射 4 位/5 位 ID 的问题
- **严重**：补齐 `mailine`、`maitable`、`mairise`、`aliasadd`、`aliaslocal`、`aliasvote`、`aliastoggle` 英文主命令匹配，开关命令未指明状态时返回用法提示
- 修复 `mai_ginfo_handler` 在无分布数据时触发 `UnboundLocalError: b64` 的问题，并去除对绑定账号的误要求
- 修复 `mai_b50_handler` Markdown 回退硬编码 `【DX】` 标签、除零风险及 `lxns_mai_minfo_handler` 5 位 ID 未转 4 位的问题
- 修复 `AccountService` 取消共享 `_pending_df_message` 竞态、`account_status` 漏判水鱼 token
- 修复 `mai_guess.py` 重复 FFT 裁切与双“的”文案，接入 `enable_guess_game` 全局开关与轮次隔离
- 修复 `AliasPushService` 忽略 `http_proxy` 及非数字 `sender_id` 崩溃的问题
- `commands/help.py` 改为由 `HELP_SECTIONS` 单一数据源动态生成文本帮助

### 查分器 API 合规化与过时逻辑修复
- **水鱼现代端点接入**：`clients/divingfish.py` 新增 `POST /player/record`、`GET /player/records`（支持 `Import-Token` / `OAuth Bearer`）；已绑定水鱼 Token 的 `minfo` 与版牌进度优先走现代接口，不再强依赖废弃的 `developer-token`
- **水鱼封面 5 位补零与格式兜底**：`clients/cover.py` 对不足 5 位曲目 ID 自动补零（`{id:05d}`）并增加 `.jpg` 回退，修复短 ID 封面下载失败
- **升级 maimai DX 现行 Rating 算法**：`MusicDataManager.compute_ra` 改为现行乘数公式（含 CiRCLE +1 AP 奖励），解决「推分建议」与查分器量纲不一致问题
- **修正版牌版本映射与判定规则**：更新 `_VERSION_MAP`（映射国服 `舞萌DX` ~ `舞萌DX 2026`、补全 `CiRCLE`/`丸`/`镜`）及 `_check_plate_rank`（极=FC、将=100%、神=AP、舞舞=FDX）
- **落雪 API 合规修复**：
  - `lxns_mai_minfo_handler` 开发者路径改调 `/bests` 并补传 `song_type`，`chu_minfo_handler` 改从 `/scores` 匹配，支持展示单曲多难度成绩
  - `lxns_id_to_df` 按 `song_type` 区分 Standard（不加 10000）与 DX（+10000），落雪别名加载同步覆盖标准谱与 DX 谱
  - OAuth `oauth_exchange` / `oauth_refresh` 读取服务端 `expires_in` 动态计算过期时间，新增 `lxns_redirect_uri` 配置项
  - 落雪 `403` 隐私权限映射为 `UserDisabledQueryError`，新增 `LxnsAPI.mai_ap_bests()`（AP50）

### 文档与测试
- 新增 `docs/ARCHITECTURE.md`（替代过时的 `docs/CODE_AUDIT.md`），并在后续文档体系完善中补充 `AGENTS.md`、`docs/API_AND_INTEGRATIONS.md`、`docs/DEVELOPMENT.md` 与新版 `README.md`
- 升级测试夹具与全套测试，新增 `tests/test_refactor_regressions.py`、`tests/test_api_compliance.py` 与 `tests/test_qqbot_panel.py`

## v0.4.1 (2026-10-06)

### 修复（第二轮架构收口）
- **P0 凭据串线**：移除 `LxnsAPI._user_token` 共享可变状态，改为显式 `access_token` 传参。
- **P1 跨模块摸 private**：`MusicDataManager` 新增 `cover_dir` / `lxns` / `data_dir` property。
- **重复 decorator**：删除 `_on_message` 上重复的 `@event_message_type`。
- **terminate 资源泄漏**：`AliasPushService.stop()` 补 `await task`；`main.terminate()` 补 `_qr_sync.close()`。

### 新增
- 恢复 CI（`.github/workflows/ci.yml`）与 `tests/test_credential_isolation.py`。

## v0.4.0 (2026-10-06)

### 重构
- 下沉 `_on_message` 的自然语言路由到 `command/nlp.py` 的 `NlpService`。
- 删除两个死代码：`alias_global_push_handler`、`mai_level_achievement_list_handler`。

## v0.3.2 (2026-10-06)

### 新增
- **`解绑QQ` 命令**（alias：`解绑QQ号`）与 `UserStore.remove_qq()`。

## v0.3.1 (2026-10-06)

### 新增
- **水鱼 Import-Token 直接查分**与未绑定可执行指引 `_BIND_HINT`。

## v0.3.0 (2026-10-06)

### 依赖
- maimai-py `1.4.3` → `1.6.0`（适配 DivingFish OAuth 与 `describe_error()` 惰性加载）。

## v0.2.0 – v0.2.10 (2026-06-02 – 2026-10-05)

- 统一成绩模型、封面缓存、B50/B30/帮助图渲染、SGWCMAID 二维码同步、落雪 OAuth、模块拆分与加载烟测。

## v0.1.0 (2026-05-31)

- 初始版本
