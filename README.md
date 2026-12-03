# astrbot_plugin_hachikei_chunimai

[![Version](https://img.shields.io/badge/version-0.5.2-38bdf8.svg)](metadata.yaml)
[![AstrBot](https://img.shields.io/badge/AstrBot-%3E%3D4.5.2-6366f1.svg)](metadata.yaml)
[![Python](https://img.shields.io/badge/Python-%3E%3D3.10-22c55e.svg)](requirements.txt)
[![License: MIT](https://img.shields.io/badge/License-MIT-f59e0b.svg)](README.md#许可)

适用于 **AstrBot** 的 **maimai DX（舞萌 DX）& CHUNITHM（中二节奏）** 综合插件：支持水鱼（DivingFish）与落雪（Lxns）双查分器、B50 / B30 / 帮助图渲染、7 维搜歌、猜歌游戏、定数牌桌与推分建议、版牌与等级进度、公共/本地别名管理、`SGWCMAID` 街机二维码同步，以及 **QQ 官方机器人指令面板自动注册**。

---

## 核心特性

- **双查分器 & 双游戏支持**
  - **maimai DX**：同时兼容水鱼（QQ / `Import-Token` / 现代 `/player/record(s)` 端点 / 旧开发者 Token 兜底）与落雪（Friend Code / 个人 API 密钥 / OAuth2 授权与自动续期）。
  - **CHUNITHM**：基于落雪 API 查询 `chub30`、`chuminfo`、`chusearch`、`chuid` 及中二别名查询。
- **原创「棱镜晴空街机风」B50 渲染（v0.5.2）**
  - 1800px 宽 5 列卡片网格，内置原创无版权晴空棱镜背景/横幅素材（缺失时自动渐变降级）与 `3x` 超采样矢量徽章（11 档 Rating 框、段位徽章、`DX`/`STD` 制式胶囊、评级/FC/FS 立体徽章、5 档色阶 DX 星标）。
  - 顶部集成玩家头像（自动拉取落雪头像 / QQ 头像并缓存）与 **动态推分速查表**（按玩家 B35 地板自动定位相邻 5 个定数并高亮可提分档）。
  - 渲染异常或字体缺失时自动无缝回退为清晰 Markdown 表格，绝不丢失查询结果。
- **QQ 官方机器人指令面板自动注册（v0.5.1）**
  - 插件启动时自动发现已启用的 `qq_official` / `qq_official_webhook` 适配器，将 20 条高频指令幂等注册/更新至 OpenAPI v2 `/v2/panels`（覆盖群聊 `group`、单聊 `c2c`、频道 `channel`、频道私信 `dm`）。
- **多维搜歌、猜歌与牌桌工具**
  - 支持曲名、定数/范围、BPM/范围、曲师、谱师、ID、别名查歌；支持文字提示猜歌与 FFT 裁切曲绘猜歌。
  - 支持定数表、现行算法推分建议、国服全版本版牌进度（极/将/神/舞舞/者）与等级评价进度。
- **街机扫码同步（`maimai-py==1.6.0`）**
  - 发送 `同步数据 水鱼/落雪` 后 2 分钟内直接发送 `SGWCMAID...` 二维码内容即可自动同步成绩至水鱼或落雪。

---

## 安装与部署

### 环境要求

- **AstrBot**：`>= 4.5.2`
- **Python**：`>= 3.10`
- **中文字体**：
  - Linux / Docker 容器推荐预装 `NotoSansCJK`（如 `/usr/share/fonts/opentype/noto/NotoSansCJK-*.ttc`）或将字体放入插件 `static/fonts/`。
  - macOS / Windows 自动匹配系统字体（`Hiragino Sans GB` / `STHeiti` / `微软雅黑`），找不到时回退 Pillow 默认字体或 Markdown 输出。

### 安装步骤

1. 将本仓库放入 AstrBot 的 `data/plugins/astrbot_plugin_hachikei_chunimai` 目录（或在 AstrBot 插件市场安装）。
2. 在 AstrBot 面板安装依赖，或手动执行：
   ```bash
   pip install -r requirements.txt
   ```
3. 重启或重载 AstrBot 插件。

> **关于 `maimai-py==1.6.0`**：二维码同步功能依赖 `maimai-py==1.6.0`（含二进制轮子 `maimai-ffi==0.7.1`）。若当前平台未能安装 `maimai-py`，插件采用惰性加载策略：**仅扫码同步不可用，其余查分、渲染、搜歌、猜歌、牌桌功能全部正常运行。**

---

## 配置说明

在 AstrBot WebUI 插件管理页配置（完整定义见 [_conf_schema.json](_conf_schema.json)）：

### 基础、渲染与平台

| 配置键 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `bot_name` | string | `"mai-bot"` | 机器人显示名称 |
| `enable_reply` | bool | `true` | 回复时是否引用原消息 |
| `http_proxy` | string | `""` | 全局 HTTP 代理地址（如 `http://127.0.0.1:7890`），统一作用于外部 HTTP/WS/扫码请求 |
| `use_yuzuchan_proxy` | bool | `false` | 是否启用柚子查分器反代（`proxy.yuzuchan.site`），与 `http_proxy` 独立 |
| `request_timeout_seconds` | int | `30` | HTTP 请求超时时间（5–60 秒） |
| `kook_token` | string | `""` | KOOK Bot Token（用于在 KOOK 平台自动撤回含私密 Token 的消息） |
| `enable_qqbot_cmd_sync` | bool | `true` | 启动时自动将 20 条常用指令同步至 QQ 官方 `/v2/panels` 指令面板 |

### 水鱼（DivingFish）配置

| 配置键 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `mai_divingfish_token` | string | `""` | 水鱼开发者 Token（官方已逐步废弃，仅作兼容；日常推荐引导用户使用 `绑定水鱼`） |
| `divingfish_client_id` | string | `""` | 水鱼 OAuth Client ID（`maimai-py 1.6.0` 扫码同步水鱼 OAuth 路径使用；留空则走 `Import-Token`） |
| `divingfish_client_secret` | string | `""` | 水鱼 OAuth Client Secret（同上） |

### 落雪（Lxns）配置

| 配置键 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `lxns_dev_key` | string | `""` | 落雪开发者 API 密钥（在 `maimai.lxns.net/developer` 申请，用于公开按 QQ / Friend Code 查询） |
| `lxns_client_id` | string | `""` | 落雪 OAuth 应用 Client ID（留空则 `绑定落雪` 走个人 API 密钥绑定方式） |
| `lxns_client_secret` | string | `""` | 落雪 OAuth 应用 Client Secret |
| `lxns_redirect_uri` | string | `"urn:ietf:wg:oauth:2.0:oob"` | 落雪 OAuth Redirect URI（默认 OOB 授权码模式；若后台配置了自定义回调 URI 请保持一致） |

### 数据源与游戏功能开关

| 配置键 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `mai_alias_source` | string | `"yuzuchan"` | 舞萌别名源：`"yuzuchan"`（柚子）或 `"lxns"`（落雪） |
| `chu_alias_source` | string | `"lxns"` | 中二节奏别名源：目前固定 `"lxns"` |
| `enable_guess_game` | bool | `true` | 全局开关：是否启用文字猜歌与曲绘猜歌 |
| `enable_alias_push` | bool | `false` | 全局开关：是否连接 Yuzuchan WebSocket 接收别名推送 |
| `alias_push_uuid` | string | `""` | Yuzuchan 别名推送服务的 UUID 标识 |

---

## 命令手册

> 提示：在 AstrBot 启用 `/` 唤醒前缀时，以下指令可加前缀触发（如 `/b50`）；QQ 官方平台面板点击会自动补充触发指令。

### 账号绑定与路由切换

| 主命令 | 别名 | 用法与说明 |
|---|---|---|
| `account` | `绑定账号`, `账号状态`, `我的绑定` | 查看当前 QQ / 水鱼 / 落雪绑定状态与绑定命令指引 |
| `绑定QQ` | — | `绑定QQ <QQ号>` — 绑定用于查询水鱼/落雪的 QQ 号码 |
| `unbindqq` | `解绑QQ`, `解绑QQ号` | 解除已绑定的 QQ 号码 |
| `binddf` | `绑定水鱼` | 进入 5 分钟私密等待态，发送水鱼 `Import-Token` 完成绑定 |
| `unbinddf` | `解绑水鱼` | 清除已绑定的水鱼 Token |
| `bindlxns` | `绑定落雪` | 获取落雪 OAuth 授权链接（未配 OAuth 时引导绑定个人 API 密钥） |
| `unbindlxns` | `解绑落雪` | 清除落雪 Access/Refresh Token |
| `更改游戏` | `game`, `切换游戏` | `更改游戏 舞萌/中二` 切换个人默认游戏；管理员加 `群` 可设群默认 |
| `switchprober` | `切换查分器`, `更改查分器` | `更改查分器 水鱼/落雪` — 切换当前群聊使用的 maimai 查分器 |
| `syncdata` | `同步数据` | `同步数据 水鱼/落雪` — 2 分钟内发送街机 `SGWCMAID` 二维码同步成绩 |
| `help` | `帮助` | 生成当前游戏与群设置的帮助菜单图片（失败回退 Markdown） |

### 查分与统计

| 主命令 | 别名 | 用法与说明 |
|---|---|---|
| `b50` | — | 按当前默认游戏路由到 `maib50` 或 `chub30` |
| `maib50` | — | 渲染 maimai DX Best 50 图片（支持 `@群友` 或水鱼用户名 / 落雪好友码） |
| `chub30` | `b30` | 渲染 CHUNITHM Best 30 图片 |
| `minfo` | — | 按当前默认游戏查询单曲个人成绩（`minfo <曲名/ID/别名>`） |
| `maiminfo` | — | 强制查询 maimai DX 单曲个人成绩 |
| `chuminfo` | — | 强制查询 CHUNITHM 单曲个人成绩 |
| `ginfo` / `maiginfo` | — | `ginfo <曲名/ID/别名> <难度>` — 查询全服统计分布图 |
| `分数线` / `mailine` | — | `分数线 <目标%> <歌曲> [难度]` — 计算容错分数线（如 `分数线 100.5 系ぎて 紫`） |
| `ranking` | `查看排名`, `查看排行` | 查看水鱼 Rating 排行榜 Top 15 |
| `myranking` | `我的排名` | 查看个人在水鱼排行榜中的排名 |

### 搜索歌曲

| 主命令 | 别名 | 用法与说明 |
|---|---|---|
| `查歌` | — | 按当前默认游戏搜索歌曲；`maisearch <词>` / `chusearch <词>` 可指定游戏 |
| `id` | — | 按 ID 查询歌曲详情；`maiid <ID>` / `chuid <ID>` 可指定游戏 |
| `maibase` | — | `maibase <定数>` 或 `maibase <下限>-<上限>` 按定数筛选舞萌谱面 |
| `maibpm` | — | `maibpm <BPM>` 或 `maibpm <下限>-<上限>` 按 BPM 搜索舞萌歌曲 |
| `maiartist` | — | `maiartist <曲师>` 按曲师名称搜索 |
| `maicharter` | — | `maicharter <谱师>` 按谱师名称搜索 |

### 牌桌、猜歌、别名与管理

| 主命令 | 别名 | 用法与说明 |
|---|---|---|
| `maitable` | — | `maitable <等级>`（也支持自然语言 `<等级>定数表`）— 生成等级定数分布图 |
| `mairise` | — | `mairise [目标或难度]`（也支持 `我要在...`）— 生成舞萌 DX 推分建议 |
| `maiguess` | — | 开启一局群聊文字提示猜歌游戏（直接发歌名或别名抢答） |
| `maiguesspic` | — | 开启一局群聊曲绘局部裁切猜歌游戏 |
| `maiguessreset` | — | 强制结束当前卡住的猜歌对局 |
| `aliasadd` | `添加别名`, `增加别名`, `增添别名`, `添加别称` | `添加别名 <歌曲> <别名>` — 向公共别名库发起投票 |
| `aliaslocal` | `添加本地别名`, `添加本地别称` | `添加本地别名 <歌曲> <别名>` — 添加仅本地插件生效的别称 |
| `aliasvote` | `同意别名`, `同意别称` | `同意别名 <投票ID>` — 为待审核别名投票 |
| `aliasstatus` | `当前投票`, `当前别名投票`, `当前别称投票` | 查看当前正在投票中的公共别名列表 |
| `aliastoggle` | `开启别名推送`, `关闭别名推送` | 管理员开关本群的别名变更推送 |
| `gametoggle` | `开启功能`, `关闭功能`, `maitoggle` | 管理员开启或关闭当前群聊的全部插件功能 |
| `maiguesstoggle` | — | `maiguesstoggle 开启/关闭` — 管理员开关群猜歌功能 |
| `switchalias` | `更改别名源`, `切换别名源` | `更改别名源 舞萌/中二 水鱼/落雪` — 管理员切换并重载别名源 |
| `maiupdate` | `更新maimai数据` | 管理员强制联网刷新 maimai 与 CHUNITHM 曲库及别名缓存 |
| `qqpanel` | `同步QQ指令`, `注册QQ指令` | 管理员手动强制同步 20 条常用指令到 QQ 官方指令面板 |
| `插件状态` | — | 管理员查看曲库、API、maimai-py、QQ 官Bot 面板及代理状态 |
| `ahelp` | `管理帮助` | 管理员查看管理专用指令列表 |

### 无前缀自然语言指令

无需命令前缀、无需唤醒（受群聊开关控制）直接发送文本即可触发：
- 分数计算：`<定数>的<达成率>是多少分`（如 `14.2的100.5是多少分`）
- 别名反查 / 查询：`<别名>是什么歌`、`<别名>是啥歌`、`<歌曲>有什么别名`
- 定数表 / 推分 / 进度：`<等级>定数表`、`我要在<...>上分`、`<版本><评价>进度`（如 `舞将进度`）、`<等级> <评价> 进度`（如 `13+ SSS+ 进度`）
- 趣味选曲：`今日mai` / `今日舞萌` / `今日运势`、`mai什么`、`来个<难度><等级>` / `随个...` / `给个...`
- 分数线简写：`分数线 <目标%> <歌曲> [难度]`

---

## 本地开发、预览与测试

### 运行单元测试与语法烟测

```bash
# 运行全部单元测试
python -m pytest tests -v

# 全仓库 Python AST 语法校验
python -c "import ast, pathlib; [ast.parse(p.read_text('utf-8')) for p in pathlib.Path('.').rglob('*.py')]; print('Repo AST OK')"
```

### 离线图片渲染预览（无需启动 AstrBot）

```bash
python tools/preview_b50.py /tmp/b50_preview.png   # 完整 50 首仿真实战 B50 预览
python tools/preview_b30.py /tmp/b30_preview.png   # CHUNITHM B30 预览
python tools/preview_render.py                     # B50 + B30 + Help 一键预览
```

---

## 项目结构

```text
├── AGENTS.md                 # AI Coding Agent 首读交接与红线规范
├── README.md                 # 用户手册、配置说明与命令总览
├── CHANGELOG.md              # 版本变更日志
├── main.py                   # 插件薄入口（@register、生命周期、50 个 @command 委托路由）
├── metadata.yaml             # AstrBot 插件元数据（v0.5.2）
├── _conf_schema.json         # 插件配置 Schema（19 项配置）
├── requirements.txt          # 运行依赖（含 maimai-py==1.6.0）
├── core/                     # 基础设施层（零外部业务依赖）
│   ├── context.py            # PluginRuntime（子系统装配、Token 自动续期、QQ 面板自动同步）
│   ├── errors.py             # 统一异常体系与中文错误描述
│   ├── event.py              # 跨平台群号/QQ提取与 Plain/Markdown/Image 结果构建
│   ├── http.py               # BaseHTTPClient（ClientSession、代理、安全 JSON 解析）
│   ├── logging.py            # 统一日志封装（AstrBot / 标准库双兼容）
│   ├── models.py             # Pydantic 数据模型
│   ├── pending.py            # PendingManager[T] 限时交互状态管理器
│   ├── storage.py            # UserStore & GroupConfigStore（JSON 原子读写）
│   └── utils.py              # 纯工具函数（ID 映射、难度/范围解析、评级格式化）
├── clients/                  # 外部服务客户端层
│   ├── divingfish.py         # 水鱼查分器 + Yuzuchan 别名 HTTP 客户端
│   ├── lxns.py               # 落雪查分器 HTTP + OAuth2 客户端
│   ├── qr_sync.py            # SGWCMAID 二维码同步服务（maimai-py==1.6.0）
│   ├── cover.py              # 封面与玩家头像并发下载及本地缓存
│   └── qqbot_panel.py        # QQ 官方机器人 OpenAPI v2 /v2/panels 指令面板客户端
├── data/                     # 领域数据与曲库层
│   ├── unified.py            # UnifiedScore 统一成绩模型与 DX 星数计算
│   ├── mai_data.py           # 舞萌曲库/别名 O(1) 索引、Rating/版牌进度、猜歌状态机
│   └── chu_data.py           # 中二曲库/别名与 CHUNITHM Rating 计算
├── render/                   # 图片渲染层（Pillow + NumPy）
│   ├── assets/               # 原创晴空棱镜背景（b50_bg.jpg）与页眉横幅（b50_banner.jpg）
│   ├── badges.py             # 3x 超采样矢量徽章（11 档 Rating 框、段位、Rank/FC/FS、DX 星标）
│   ├── b50.py                # 原创「棱镜晴空街机风」5 列 B50 引擎与动态推分速查表
│   ├── board.py / b30.py     # CHUNITHM B30 分表画布渲染
│   ├── help.py               # 帮助菜单图片渲染（基于 commands.help.HELP_SECTIONS）
│   ├── font.py / emoji.py    # 跨平台 CJK/圆体数字字体加载与 Emoji 回退清理
│   ├── image_utils.py        # 饼图、封面 FFT 裁切与 Base64 转换
│   └── cache.py              # 内容哈希图片缓存辅助
├── commands/                 # 命令业务与自然语言路由层
│   ├── account.py / admin.py / sync.py / nlp.py / score_common.py
│   ├── mai_score.py / mai_search.py / mai_table.py / mai_guess.py
│   └── chu_score.py / alias.py / fun.py / help.py
├── docs/                     # 架构、接口协议与开发运维文档
│   ├── ARCHITECTURE.md
│   ├── API_AND_INTEGRATIONS.md
│   └── DEVELOPMENT.md
├── tests/                    # 30 个测试文件与共享夹具
└── tools/                    # 离线渲染预览脚本
```

---

## 深入文档

- [AGENTS.md](AGENTS.md) — 面向 AI Coding Agent 的架构红线、踩坑备忘与验证清单
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — 分层职责、模块全表、运行链路与持久化存储规范
- [docs/API_AND_INTEGRATIONS.md](docs/API_AND_INTEGRATIONS.md) — 水鱼、落雪、QQ 官方 `/v2/panels`、二维码同步与别名协议细节
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — 新功能开发 SOP、测试套件索引、视觉验收与部署规范
- [CHANGELOG.md](CHANGELOG.md) — 版本历史记录

---

## 许可

MIT License
