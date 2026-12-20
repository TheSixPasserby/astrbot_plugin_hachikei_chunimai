# 外部接口与集成协议规范（API & Integrations）

> 适用版本：`v0.5.2`  
> 相关文档：[ARCHITECTURE.md](ARCHITECTURE.md) · [AGENTS.md](../AGENTS.md) · [DEVELOPMENT.md](DEVELOPMENT.md)

查分器、公开目录和定数快照客户端通过 [core/http.py](../core/http.py) 的 `BaseHTTPClient` 统一透传 `http_proxy` 与超时配置。

---

## 1. 水鱼查分器（DivingFish）与 Yuzuchan

源码：[clients/divingfish.py](../clients/divingfish.py) · 算法与版牌：[data/mai_data.py](../data/mai_data.py)

### 1.1 基础域名与反代
- 查分器默认基址：`https://www.diving-fish.com/api/maimaidxprober`
- 别名基址：`https://www.yuzuchan.moe/api/maimaidx`
- 当开启 `use_yuzuchan_proxy=true` 时，分别切换为 `https://proxy.yuzuchan.site/maimaidxprober` 与 `https://proxy.yuzuchan.site/maimaidxaliases`。

### 1.2 查分端点与认证头优先级
`MaimaiAPI._build_auth_headers()` 按如下优先级生成认证头：
1. `Authorization: Bearer <oauth_token>`（OAuth Token）
2. `Import-Token: <import_token>`（用户个人导入密钥，`绑定水鱼` 绑定）
3. `developer-token: <mai_divingfish_token>`（历史兼容；**注意使用连字符 `developer-token`**）

关键接口：
- **B50 查询**：`POST /query/player`（Body `{"b50": 1, "qq": ...}` 或 `{"b50": 1, "username": ...}`；绑定 `Import-Token` 时通过请求体的 `token` 字段查询）。
- **单曲成绩（现代优先）**：`POST /player/record`（Header 带 `Import-Token` 或 `Bearer`，Body `{"music_id": [str(mid)]}`）→ 兼容 `song_id`/`id` 归一化为 `PlayInfoDev`；仅未绑定 `Import-Token` 时回退 `/dev/player/record`。
- **全量游玩记录（现代优先）**：`GET /player/records`（Header 带 `Import-Token` 或 `Bearer`，用于 B40、随心配、分数列表、完成表/未完成表、版牌/等级进度、随机成绩与推分建议）；未绑定个人 Token 时在 `fetch_mai_all_scores()` 中回退 `POST /query/plate`（覆盖全部版本）并合并 B50 结果。
- **公共曲库与统计**：`GET /music_data`、`GET /chart_stats`、`GET /rating_ranking`、`POST /query/plate`。

### 1.3 封面 URL 规则（[clients/cover.py](../clients/cover.py)）
- 水鱼官方封面路径要求 **5 位数字补零**：`https://www.diving-fish.com/covers/{cid:05d}.png`。
- 兼容部分旧曲目仅提供 `.jpg` 或 DX ID（`song_id >= 10000`）与标准曲共用封面的情况，候选顺序依次为：
  1. `{song_id:05d}.png`、（若 `>=10000`）`{song_id - 10000:05d}.png`
  2. `{song_id:05d}.jpg`、（若 `>=10000`）`{song_id - 10000:05d}.jpg`
  3. 落雪封面 CDN `https://assets2.lxns.net/maimai/jacket/{lxns_id}.png`（通过 `df_id_to_lxns(song_id)` 转换）

水鱼 `fc_dist` 按非 FC、FC、FC+、AP、AP+ 排列。`ginfo` 使用五项总和作分母，展示后四项的互斥占比。缺失或总和为零时省略。

### 1.4 现行 maimai DX Rating 与版牌规则
- **单曲 Rating 公式**（`MusicDataManager.compute_ra` & [render/b50.py](../render/b50.py) 速查表）：
  $$\text{Ra} = \lfloor \text{ds} \times \frac{\min(\text{achievements}, 100.5)}{100} \times \text{factor} \rfloor + (1\text{ if AP else }0)$$
  核心系数：`100.5%→22.4`、`100.4999%→22.2`、`100.0%→21.6`、`99.5%→21.1`、`99.0%→20.8`、`98.0%→20.3`、`97.0%→20.0`、`94.0%→16.8`、`90.0%→15.2`、`80.0%→13.6`。
- **分表显示**：14000 起每 250 分一星，每千分重置。15000 为虹，16000 为虹·極，16750 以上封顶四星。
- **版牌版本映射与判定规则**（[commands/mai_table.py](../commands/mai_table.py)）：
  - 覆盖完整国服版本与别名：`舞萌DX`（`舞萌DX`、`maimai でらっくす`、`maimai でらっくす PLUS`）、`舞萌DX 2021`（`Splash`/`Splash PLUS`）、`2022`（`UNiVERSE`/`UNiVERSE PLUS`）、`2023`（`FESTiVAL`/`FESTiVAL PLUS`）、`2024`（`BUDDiES`/`BUDDiES PLUS`）、`2025`（`PRiSM`/`PRiSM PLUS`）、`2026`（`CiRCLE`/`CiRCLE PLUS`）及更早期世代（真~舞、丸、镜等）。
  - 镜兼容 PRiSM PLUS，丸（环、圆）覆盖 CiRCLE 与 PLUS，魔覆盖 MAGiCAL 和国服 2026 / 2027。日文前缀后有无空格均可匹配。
  - 评价判定：
    - **极**：`fc` 非空（任意 FC / FC+ / AP / AP+）
    - **将**：达成率 `>= 100.0`（SSS 及以上）
    - **神**：`fc in ("ap", "app")`
    - **舞舞**：`fs in ("fsd", "fsdp")`（FDX / FDX+）
    - **者**（含 `霸者`）：达成率 `>= 80.0`（Clear A 及以上）

---

## 2. 落雪咖啡屋查分器（Lxns API）

源码：[clients/lxns.py](../clients/lxns.py) · 数据管理：[data/chu_data.py](../data/chu_data.py)

### 2.1 基址与两套认证方式
- API 基址：`https://maimai.lxns.net/api/v0`
- 素材 CDN：`https://assets2.lxns.net/maimai/...` 与 `https://assets2.lxns.net/chunithm/...`
- 认证方式分为两路（[commands/score_common.py](../commands/score_common.py) `resolve_lxns_player()`）：
  1. **用户 OAuth2（优先）**：`Authorization: Bearer <access_token>` 调用 `/user/maimai/player`、`/user/maimai/player/bests`、`/user/chunithm/player/bests` 等；token 交换/刷新端点 `POST /oauth/token` 动态读取服务端 `expires_in`（默认 900s），到期前 60s 内由 `PluginRuntime.get_lxns_token()` 加 per-user 锁自动续期。
  2. **开发者 API（按 QQ / 好友码公开查询）**：`Authorization: <lxns_dev_key>` 调用 `/maimai/player/qq/{qq}`、`/maimai/player/{fc}/bests`（`minfo` 按标准/DX 两类各查一次并合并结果；`403` 映射为 `UserDisabledQueryError`）。

显式好友码优先于本人 OAuth。指定好友码时只使用开发者查询。
- 两款游戏的 `/{game}/song/list` 优先传 `all=true`，包含历史删除曲与未上线曲，失败后无参重试。不要同时传 `version`。
- `b50` 固定查询舞萌，`b30` 与 `o30` 固定查询中二。`o30` 优先请求 `/user/chunithm/player/scores`（OAuth）或 `/chunithm/player/{fc}/scores`（好友码）。异常或空列表时请求同路径下的 `bests`，合并 `bests`、`new_bests` 和 `selections`。回退结果只覆盖接口返回的谱面。
- O30 跨版本按谱面去重，按 Rating、分数降序取前 30，合计固定除以 30 并保留两位小数，无 R10。
- `ap50` 请求 `/maimai/player/{fc}/bests/ap` 或 `/user/maimai/player/bests/ap`，复用 B50 图片与 Markdown 回退。
- `r50` / `recent` 优先请求 `/user/{game}/player/recents`（OAuth），失败或开发者路径回退 `/{game}/player/{fc}/recents`。
- 成绩上传历史与底分趋势使用 `/{game}/player/{fc}/score/history`、`/user/{game}/player/score/history` 或玩家趋势接口，缺失时基于全量成绩 `upload_time` 按日推演阶段峰值曲线；详见[舞萌文档](https://maimai.lxns.net/docs/api/maimai)与[中二文档](https://maimai.lxns.net/docs/api/chunithm)。

### 2.2 曲目 ID 映射（重要坑点）
源码：[core/utils.py](../core/utils.py)
- 落雪采用相同 `song_id` + `song_type`（`"standard"` / `"dx"` / `"utage"`）区分标准谱与 DX 谱；水鱼用 ID 段区分（`<10000` 为标准、`10000~99999` 为 DX、`>=100000` 为宴会场）。
- **正确转换规则**：
  - `lxns_id_to_df(lxns_id, song_type="dx")`：`song_type == "standard"` 且 `<10000` **原样保留**；仅 `dx`（或兼容缺省）且 `0 < lxns_id < 10000` 时 `+10000`。
  - `df_id_to_lxns(df_id)`：`10000 <= df_id < 100000` 时减去 `10000`；`>=100000` 或 `<10000` 原样返回。

### 2.3 素材 CDN 与 CHUNITHM 公式
- **在线玩家视觉素材**（由 `CoverCache.get_image_url()` 并发拉取并按游戏缓存至 `static/avatars/` 或 `chunithm/avatars/`，超时或 404 时由调用方处理缺图）：
  - maimai 头像 / 姓名框 / 背景框：`https://assets2.lxns.net/maimai/{icon|plate|frame}/{id}.png`
  - CHUNITHM 角色 / 姓名框：`https://assets2.lxns.net/chunithm/{character|plate}/{id}.png`
- **段位贴图索引对齐**（`render/sprites.py` `mai_course_sprite_index`）：落雪 `course_rank` 直接对应 `0..23`（`11=真传`、`12..21=真初段..真十段`、`22=真皆传`、`23=里皆传`）；水鱼 `additional_rating` 在 `>=11` 时映射 `+1` 对齐。
- **CHUNITHM Rating**：实现在 `data/unified.py` / `data/chu_data.py` 的 `chu_rating(level_value, score)`，遵循 CHUNITHM NEW+ 分段规则并按街机规范截断保留至两位小数（`SSS+` 上限 `level_value + 2.15`）。

---

## 3. SGWCMAID 街机二维码同步（`maimai-py==1.7.0` / `maimai-ffi==0.7.2`）

源码：[clients/qr_sync.py](../clients/qr_sync.py) · 流程服务：[commands/sync.py](../commands/sync.py)

1. **惰性加载**：`QRSyncService` 在首次使用 `client` 或 `describe_error()` 时才从 `maimai_py` 导入 `MaimaiClient`、`ArcadeProvider`、`DivingFishProvider`、`LXNSProvider`、`PlayerIdentifier` 及异常类，未安装时不影响插件主流程。
2. **安全与时效校验**：
   - `extract_sgid()` 从文本中提取 `SGWCMAID...`（大小写归一化）。
   - `sgid_fresh()` 解析其内嵌时间戳（`SGWCMAID{YYMMDDHHMMSS}`，东八区 `+08:00`），有效期 180 秒。
   - `_check_one_time()` 基于 SHA-256 摘要维护 300 秒防重放窗口，防止同一张二维码被重复消费。
3. **水鱼 1.6.0 OAuth 与 Import-Token 兼容**：
   - 若配置了 `divingfish_client_id` + `divingfish_client_secret`，构造 `DivingFishProvider(client_id=..., client_secret=...)`；未配置时退回无参 `DivingFishProvider()`（用户通过 `Import-Token` 仍可正常同步，源码绝不使用已废弃的 `developer_token` 关键字）。
   - 支持双异常映射：`PlayerNotAuthorizedError`、`RateLimitError`、`TitleServerBlockedError` 等均转为中文提示。

---

## 4. QQ 官方机器人 OpenAPI v2 指令面板（`/v2/panels`）

源码：[clients/qqbot_panel.py](../clients/qqbot_panel.py) · 装配：[core/context.py](../core/context.py)

### 4.1 凭据发现（启动顺序兼容）
在 AstrBot 核心生命周期中，`plugin_manager.reload()` 先于 `platform_manager.initialize()` 运行。因此 `PluginRuntime.discover_qqbot_credentials()` 按如下顺序提取已启用且 `type in ("qq_official", "qq_official_webhook")` 的 `(appid, secret)` 并按 `appid` 去重：
1. 读取 `context.get_config()["platform"]` / `context._config["platform"]` / `context.platform_manager.astrbot_config["platform"]`
2. 补充读取运行时 `context.platform_manager.get_insts()`
> 日志中仅输出 `appid` 与各场景结果，严禁打印 `secret` 或 `access_token`。

### 4.2 协议规范与幂等同步细节
- **鉴权**：`POST https://bots.qq.com/app/getAppAccessToken` (`{"appId": ..., "clientSecret": ...}`) → Header `Authorization: QQBot <access_token>`。
- **场景（4 个）**：`group`（群聊）、`c2c`（单聊）、`channel`（文字子频道）、`dm`（频道私信），单场景异常隔离，互不阻断。
- **硬限制**：
  - 每个全局（`target_type="all"`）面板最多 **20** 个 `type="command"` 条目（默认 `DEFAULT_QQBOT_COMMANDS` 精选 20 条，且全部由单测锁定必须在 `main.py` 已注册）。
  - `name` **不得包含前导 `/`**（QQ 客户端点击时会自动添加前缀），显示宽度 `display_width(name) <= 14`、`display_width(desc) <= 28`（非 ASCII 字符计 2 宽度，ASCII 计 1 宽度；超限会触发服务端 `HTTP 400: 超出数量限制`）。
- **幂等保护（10 QPM 限频友好）**：先 `GET /v2/panels?scope={scope}` 对比规范化后的元素列表；一致且非管理员手动 `force=True` 强制同步时直接跳过写请求；存在但变更时 `PUT /v2/panels/{panel_id}`（兼容空响应体 `""`），不存在时 `POST /v2/panels`。

---

## 5. Yuzuchan 别名与 WebSocket 推送

源码：[commands/alias.py](../commands/alias.py) · [clients/divingfish.py](../clients/divingfish.py)

- **数据拉取**：`GET https://www.yuzuchan.moe/api/maimaidx/maimaidxalias` 获取全部曲目别名映射；管理命令 `aliasadd`、`aliasvote`、`aliasstatus` 分别对接 `/applyalias`、`/agreeuser`、`/aliasstatus`。
- **实时推送（`AliasPushService`）**：配置 `enable_alias_push=true` 与 `alias_push_uuid` 后连接 `wss://www.yuzuchan.moe/ws/alias/{uuid}`（走 `http_proxy`），向开启推送的群聊发送新别名审核/通过通知；插件 `terminate()` 时优雅取消并 `await` 退出后台任务。


## 6. 公开收藏目录与定数快照

- `LxnsAPI._public_get` 无需用户认证。舞萌请求 `/maimai/{plate|icon|trophy}/list`，中二请求 `/chunithm/{plate|character|trophy}/list`。响应数组对应 `plates`、`icons`、`characters`、`trophies`。成功结果按游戏和类别缓存一小时，刷新失败可沿用已有数据。
- `commands/prober_ext.py` 按页并发拉取最多 12 个头像。缓存键为 `lxns_{game}_{kind}_{id}`，单图失败保留名称和 ID，缺少 `get_image_url` 时使用每页 20 项的文本列表。
- 管理员执行 `更新定数历史` 时，`clients/ds_history.py` 经代理读取 [maimaiinfo](https://raw.githubusercontent.com/Dale2003/maimaiinfo/main/static/dschange.json) 和 [otoge-db](https://raw.githubusercontent.com/zvuc/otoge-db/master/chunithm/data/music-ex.json)，不携带查分器凭据。`data/ds_history.py` 分游戏转换并保存到 `<plugin_data>/ds_history_cache/`，失败的一侧保留旧数据，临时客户端在 `finally` 关闭。
- 离线基线为 `data/mai_ds_history.json`（1881 首）与 `data/chu_ds_history.json`（1823 首）。单曲卡、定数历史和日服表共用该索引，查询时无需访问上述下载地址。
