# astrbot_plugin_hachikei_chunimai

[![Version](https://img.shields.io/badge/version-0.5.2-38bdf8.svg)](metadata.yaml)
[![AstrBot](https://img.shields.io/badge/AstrBot-%3E%3D4.5.2-6366f1.svg)](metadata.yaml)
[![Python](https://img.shields.io/badge/Python-%3E%3D3.10-22c55e.svg)](requirements.txt)
[![License: MIT](https://img.shields.io/badge/License-MIT-f59e0b.svg)](README.md#许可)

适用于 **AstrBot** 的 **maimai DX（舞萌 DX）& CHUNITHM（中二节奏）** 综合插件：支持水鱼（DivingFish）与落雪（Lxns）双查分器、官方高清游戏素材 B50 / AP50 / B40 / R50 / 歌50 / B30 / O30 与双栏主题帮助图渲染、通用「随心配」组合筛选、高清曲绘完成表/未完成表/定数表与底分趋势折线图、10 维搜歌、猜歌与舞萌开字母、公共/本地别名管理、`SGWCMAID` 街机二维码同步，以及 **QQ 官方机器人指令面板自动注册**。

---

## 核心特性

- **双查分器 & 双游戏支持（支持个人与群级数据源切换）**
  - **maimai DX**：兼容水鱼（QQ / `Import-Token` / 现代 `/player/record(s)` 端点 / 旧开发者 Token 兜底）与落雪（Friend Code / 个人 API 密钥 / OAuth2 授权与自动续期）；支持个人级 `设置查分器 [舞萌/中二] 水鱼/落雪/自动` 覆盖群配置。
  - **CHUNITHM**：基于落雪 API 支持 `chub30`、`o30`、`chub50`、`r50 中二`、`chuminfo`、`cscorelist`、`中二进度表`、`中二定数表`、`trend 中二`、`秋什么`、`chusearch`、`chuid` 及中二别名查询。
- **官方高清游戏素材 B50 / B30 与个性化外观（舞萌DX 2027 & 中二节奏 2027）**
  - **maimai B50 / AP50 / B40 / R50**：1800px 宽 5 列网格，默认采用 **舞萌DX 2027（CiRCLE）** 视觉（支持 `设置主题 circle/prism/magical` 切换），全面使用官方高清素材：**CiRCLE 2027 新版评级图标**、**CiRCLE PLUS 原版 Rating 框 + 官方数字图集 + 14000+ 右侧 1~4★ 勋章星标**（含 16000+ 虹·極 `kiwami`）、官方 FC-AP/FS-FDX-SYNC/DX 星标/段位牌/友人对战阶级/谱面类型贴图；并发拉取 `assets2.lxns.net` 真实玩家头像、姓名框与背景框（缺失素材时自动回退至 3x 矢量徽章与渐变背景）。
  - **CHUNITHM B30**：采用 **中二节奏 2027（X-VERSE-X）** 官方壁纸与 `中二节奏 2027` Logo、6 难度含黑红 `ULTIMA` 与 `WORLD'S END` 官方卡片底框、官方称号条、Class Emblem、原版 `RATING` 数字图集（含 17.00+ `kiwami`）及评级/达成贴图，自动展示 Best 30、New Best 20 与 Selection 10。
  - **街机字体**：分表和单曲卡的成绩使用 [Chakra Petch Bold](https://github.com/google/fonts/tree/main/ofl/chakrapetch)（[OFL 许可证](static/fonts/ChakraPetch-OFL.txt)），中日文曲名使用资源圆体 ResourceHanRoundedCN，英文徽章及备用数字使用 FOT-RodinNTLGPro-EB。字体随插件本地加载。
  - **图片发送**：大幅不透明卡片使用原分辨率 JPEG（质量 90、4:4:4 色度采样），小图、透明图及单独发送的原始曲绘保留 PNG。
  - 两款分表顶部均内置 **动态推分速查表**，且渲染异常时无缝回退 Markdown 表格。
- **通用「随心配」筛选、高清完成表/定数表与底分趋势图**
  - 支持舞萌与中二双游戏自由组合分类、全版本代号（含 2026 彩/镜/丸/环/圆/魔及 CHUNITHM AIR~X-VERSE）、谱师、难度、等级/定数、成绩状态（`寸`/`锁`/`名刀`/`理论`/`大将`/`将`/`极`/`神`/`舞舞`/`霸`/`1~5星`/`牛逼`/`越级`/`纯X`/`仅X`）及 `理想`/`拟合`/`随机`/`全`/`含new` 修饰符。
  - 可直接生成高清曲绘 **完成表**（`<条件>完成表` / `中二进度表`）、**未完成表**（`<条件>未完成表`）、**定数表**（`<条件>定数表` / `中二定数表`）与 **底分趋势折线图**（`trend` / `底分趋势`）。
- **多维搜歌、段位工具、群聊小游戏**
  - 支持曲名、定数、BPM、曲师、谱师、ID、别名、正则（`正则查歌`）、版本（`版本查歌`）、随心配条件搜歌与高清封面获取（`maijacket`）。
  - 内置 `段位表`、`随机段位`、`sjcj` 随机成绩、`roll` 随机选择、`mai什么 [推分]` 与 `秋什么`。
  - 群聊娱乐与实用系统：文字猜歌、FFT 曲绘猜歌、**舞萌开字母**（8 首限时猜曲）。
- **QQ 官方机器人指令面板自动注册 & 街机扫码同步（`maimai-py==1.7.0`）**
  - 启动时自动发现 `qq_official` / `qq_official_webhook` 适配器并幂等同步 20 条常用命令至 OpenAPI v2 `/v2/panels`。
  - 发送 `同步数据 水鱼/落雪` 后 2 分钟内直接发送 `SGWCMAID...` 二维码内容即可同步成绩。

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

> **关于 `maimai-py==1.7.0`**：二维码同步功能依赖 `maimai-py==1.7.0`（含二进制轮子 `maimai-ffi==0.7.2`，已修复华立 Aime Chime `errorID: 54` 鉴权变更并适配舞萌 DX 2027）。若当前平台未能安装 `maimai-py`，插件采用惰性加载策略：**仅扫码同步不可用，其余查分、渲染、搜歌、猜歌、牌桌功能全部正常运行。**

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

### 账号绑定与偏好设置

| 主命令 | 别名 | 用法与说明 |
|---|---|---|
| `account` | `绑定账号`, `账号状态`, `我的绑定` | 查看当前 QQ / 水鱼 / 落雪绑定状态与绑定命令指引 |
| `绑定QQ` | — | `绑定QQ <QQ号>` — 绑定用于查询水鱼/落雪的 QQ 号码 |
| `unbindqq` | `解绑QQ`, `解绑QQ号` | 解除已绑定的 QQ 号码 |
| `binddf` | `绑定水鱼` | 进入 5 分钟私密等待态，发送水鱼 `Import-Token` 完成绑定 |
| `unbinddf` | `解绑水鱼` | 清除已绑定的水鱼 Token |
| `bindlxns` | `绑定落雪` | 获取落雪 OAuth 授权链接（未配 OAuth 时引导绑定个人 API 密钥） |
| `unbindlxns` | `解绑落雪` | 清除落雪 Access/Refresh Token |
| `switchprober` | `切换查分器`, `更改查分器` | `更改查分器 水鱼/落雪` — 切换当前群聊使用的 maimai 查分器 |
| `setprober` | `设置查分器`, `舞萌数据源`, `中二数据源` | `设置查分器 [舞萌/中二] 水鱼/落雪/自动` — 设置个人查分器数据源偏好 |
| `seticon` / `setplate` / `setframe` / `settheme` | `设置头像`, `设置牌子`, `设置背景框`, `设置主题` | 自定义 B50/B30 头像、姓名框、背景框 ID 与 `prism`/`circle`/`magical` 主题 |
| `syncdata` | `同步数据` | `同步数据 水鱼/落雪` — 2 分钟内发送街机 `SGWCMAID` 二维码同步成绩 |
| `help` | `帮助` | 默认生成舞萌亮色海报，`help 中二` 或 `help chu` 生成中二深色海报（失败回退 Markdown） |

### 查分、随心配、图表与统计

推分规划、个人分析、对比、清牌路线、底分分析、OP 和分数线默认生成 2027 高清卡片，渲染失败时自动返回文字。命令或自然语言末尾加 `文字`、`纯文本` 或 `text` 可直接查看文字，例如 `我要上15500 文字`、`中二我要上16.50 b50 文字`。如果查分器只返回最佳成绩，统计仅基于可用成绩，清牌路线可能将未返回的谱面列为未完成。

| 主命令 | 别名 | 用法与说明 |
|---|---|---|
| `推分规划` | `规划推分` / `推分路线` / `maiplan` | `推分规划 15500` 或 `我要上15500`，按 B35 + B15 规划。默认参考拟合定数，可追加 `不看拟合` 或 `原定数` |
| `中二推分规划` | `中二规划推分` / `中二推分路线` / `chuplan` | `中二推分规划 16.50` 默认按 O30 规划，`中二我要上16.50 b50` 按旧 30 + 新 20 规划 |
| `个人分析` | `玩家画像` / `舞萌画像` / `maiprofile` | 查看舞萌高难熟练度、擅长分类、全连与同步徽章、DX 星级 |
| `中二个人分析` | `中二画像` / `中二玩家画像` / `chuprofile` | 查看中二高难熟练度、擅长分类、全连徽章与评级分布 |
| `对比` | `pk` / `maipk` / `舞萌对比` | `对比 Alice` 与自己比较，`对比 Alice Bob` 比较两人。可用水鱼用户名或落雪好友码 |
| `中二对比` | `chupk` / `中二pk` | 输入一个或两个落雪数字好友码，对比共同谱面胜负 |
| `清牌路线` | `牌子路线` / `攻坚路线` / `plateroadmap` | `清牌路线 晓将`、`清牌路线 14+ sss+`、`清牌路线 13+ ap 原定数`。仅给筛选条件时以 SSS 为目标，可加 `不看拟合` |
| `中二清牌路线` | `中二称号路线` / `中二攻坚路线` / `churoadmap` | `中二清牌路线 14 aj`，按等级、版本或组合条件规划，默认目标 SSS |
| `b50分析` | `成分分析` / `底分体检` / `maianalyze` | 诊断舞萌 B35 和 B15 的底分、难度分布与可替换谱面 |
| `o30分析` | `中二分析` / `中二体检` / `chuanalyze` | 默认分析全版本 O30，`o30分析 b50` 分析 B30 和 N20 |
| `chuline` | `中二分数线` | `chuline sss 2184 紫` 查看 JUSTICE、ATTACK 和 MISS 容错 |
| `chuop` | `中二op` / `中二OP` / `op分析` / `overpower` | 默认每曲取最高 OP，列出最高 OP 和已玩补分榜各前 10 名。可指定 1–20 名，图片每栏最多 10 条，查看完整榜单用 `chuop 20 文字`。`chuop 按谱面 5` 改为逐谱统计，`按谱面` 也可写作 `谱面`、`chart` 或 `all` |
| `b50` | — | 固定查询舞萌 DX Best 50，与 `maib50` 相同 |
| `maib50` | — | 渲染 maimai DX Best 50 图片（支持 `@群友` 或水鱼用户名 / 落雪好友码） |
| `b40` | `maib40` | 模拟 maimai DX 旧版 B25+N15（B40）Rating 分表 |
| `ap50 [好友码]` | — | 落雪舞萌 AP Best 50，按 AP 分表合计显示 Rating |
| `r50` | `recent`, `最近50` | 默认查舞萌最近 50 次游玩。中二用 `r50 中二 [好友码]` |
| `song50` | `歌50` | `歌50 <曲名/别名/ID>` — 单曲 50× 重复模拟 Rating 分表，中二用 `歌50 中二 <歌曲>` |
| `cb50` | `随心配` | `随心配 <条件>`（也支持 `<条件>50` / `理想b50` / `拟合b50` / `寸50`）— 自由组合条件查分 |
| `chub50 [好友码]` | `中二b50` | 中二 Best 30 + New 20。落雪未返回新曲分区时，从全部成绩按当前版本筛选并按 Rating 排序 |
| `查称号 [关键词] [页码]` / `中二查称号 [关键词] [页码]` | — | 显示称号编号、颜色、名称和解锁条件 |
| `头像列表 [关键词] [页码]` / `中二头像列表 [关键词] [页码]` | — | 图鉴每页 12 项，缺图保留编号与名称。无头像缓存接口时使用每页 20 项的文字列表 |
| `设置头像 [mai或chu] <ID或关键词或重置>` | `seticon` | 默认设置舞萌头像。用 `设置头像 chu 天王洲` 选择中二角色，匹配多个时再指定 ID |
| `拟合定数查歌 <下限> [上限] [页码]` | — | 如 `拟合定数查歌 13.4 13.8`，按拟合定数升序显示原定数和差值。只填一个值时精确匹配 |
| `churise [等级] [条数]` | `中二推分` | 按单曲 Rating 从低到高推荐目标分数和增量，默认 15 条，如 `churise 14+ 5` |
| `<版牌>进度` | — | 查看官方牌子、各难度进度与未完成谱面示例，如 `晓将进度` |
| `chub30` | `b30` | 固定查询 CHUNITHM Best 30 |
| `o30 [好友码]` | `chuo30`, `中二o30` | 中二全曲 Best 30。新旧版本合并，每张谱面取最高 Rating，平分时取更高分数。排除 WORLD’S END 和停用谱面，无 R10。总 Rating 固定除以 30，横幅均值按实际入选数计算 |
| `scorelist` / `cscorelist` | `分数列表` | 按随心配条件分页筛选舞萌 / 中二成绩（无参查看全部条件手册） |
| `查牌子 <名称或ID>` | `牌子列表 [关键词] [页码]`、`中二牌子列表 [关键词] [页码]` | 默认查舞萌，中二用 `查牌子 中二 <关键词>`，或分页浏览对应游戏的牌子，每页 12 张 |
| `设置牌子 [mai或chu] <名称或ID>` | `设置牌子 晓将`、`设置牌子 chu 默认` | 仅修改插件分表外观，多个候选时请指定 ID |
| `中二完成表` / `中二未完成表` | `中二牌子完成表`、`中二称号完成表` | 如 `中二VERSE全SSS完成表`。称号横幅按筛选条件生成，不代表已获得游戏内称号。超过 240 张可用 `中二完成表 VERSE全SSS 第2页` 或 `完成表 霸者 第2页` 翻页 |
| `完成表` / `未完成表` | `<条件>完成表`, `<条件>未完成表` | 渲染高清曲绘版牌或随心配完成表 / 未完成表（含进度条与官方评级贴图） |
| `cprogress` | `中二进度表` | `中二进度表 <条件>` — 渲染 CHUNITHM 高清曲绘进度表 |
| `trend` | `底分趋势` | `trend [舞萌/中二]` — 基于落雪历史记录绘制高清底分趋势折线图 |
| `sjcj` | `随机成绩` | `sjcj [牛逼/丢人] [数量]` — 随机抽取个人舞萌成绩 |
| `minfo` / `maiminfo` / `chuminfo` | `中二minfo` 对应 `chuminfo` | `minfo <曲名/ID/别名>` 显示高清单曲卡和个人成绩。JP 与国服定数相差至少 0.05 时，红色 ↑ 表示日服更高，蓝色 ↓ 表示日服更低。ID 查询和单曲搜索显示无成绩版，图片不可用时回退文字 |
| `ginfo` / `maiginfo` | — | `ginfo <曲名/ID/别名> <难度>` — 查询全服统计分布图与 FC/AP 占比 |
| `分数线` / `mailine` | — | `分数线 <目标%> <歌曲> [难度]` — 计算容错分数线（如 `分数线 100.5 系ぎて 紫`） |
| `ranking` / `myranking` | `查看排名`, `我的排名` | 查看水鱼 Rating 排行榜与个人排名 |

### 搜索歌曲与封面

| 主命令 | 别名 | 用法与说明 |
|---|---|---|
| `查歌` | `maisearch` | 搜索舞萌曲名。中二用 `chusearch` 或 `中二查歌` |
| `id` | `maiid` | 按 ID 查询舞萌歌曲。中二用 `chuid` 或 `中二id` |
| `maibase` / `maibpm` / `maiartist` / `maicharter` | `定数查歌`, `bpm查歌`, `曲师查歌`, `谱师查歌` | 按定数、BPM、曲师、谱师多维搜歌 |
| `regexsearch` / `versearch` / `filtersearch` | `正则查歌`, `版本查歌`, `条件搜索` | 正则匹配曲名、按版本检索或使用随心配条件搜歌（支持 `<条件>有什么歌`） |
| `maijacket` | `封面`, `获取封面` | `maijacket <ID/歌名/别名>` — 获取高清歌曲封面与谱面/谱师信息 |

### 牌桌、段位、小游戏、别名与管理

| 主命令 | 别名 | 用法与说明 |
|---|---|---|
| `定数历史 <歌名/别名/ID>` / `中二定数历史 <关键词>` | `maids` / `chuds`，如 `8定数历史`、`中二2184定数历史` | 对比国服当前与日服最新定数。长历史保留首发和近期变化，增减值相对上一显示列，短横线表示没有记录 |
| `maitable 日服 14+` / `中二定数表 日服 14+` | `日服14+定数表`、`中二日服14+定数表`，也可用 `jp` | 每页最多 240 张，翻页示例 `chutable jp 14+ 2` |
| `更新定数历史` | 管理员 | 从 [maimaiinfo](https://github.com/Dale2003/maimaiinfo) 和 [otoge-db](https://github.com/zvuc/otoge-db) 更新本地快照，失败时保留原数据 |
| `maitable` / `chutable` | `<条件>定数表`, `舞萌定数表`, `中二定数表` | 生成高清曲绘定数表图片（支持等级与任意随心配条件，失败回退 Markdown） |
| `mairise` | `推分` | `mairise [目标或难度]`（也支持 `我要在...`）— 生成舞萌 DX 推分建议 |
| `dan` / `randomdan` | `段位表`, `随机段位` | 查询舞萌 DX 段位课题与血条规则 / 随机抽取四曲模拟段位挑战 |
| `maiguess` / `maiguesspic` / `maiguessreset` | `猜歌`, `猜曲绘`, `重置猜歌` | 群聊文字猜歌、曲绘裁切猜歌与重置 |
| `mailetter` / `openletter` / `opensong` / `letterstop` | `舞萌开字母`, `开字母`, `开歌`, `不玩了` | 群聊 8 曲限时开字母猜歌（支持附带随心配条件开局） |
| `roll` / `chuwhat` | `帮我选`, `秋什么` | 随机选择或抽随机数 / 中二节奏随机选曲（舞萌支持 `mai什么 推分`） |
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
- 随心配与图表：`<条件>50` / `<条件>b50` / `<条件>b40` / `<条件>b30` / `<条件>o30`、`<条件>分数列表 [页码]`、`<条件>完成表` / `<条件>未完成表`、`<条件>定数表`、`<条件>有什么歌`
- 舞萌开字母进行中：`开字母 <字符>`、`开歌 <序号> <歌名/别名/ID>`、`不玩了`
- 分数计算与分数线：`<定数>的<达成率>是多少分`（如 `14.2的100.5是多少分`）、`分数线 <目标%> <歌曲> [难度]`
- 别名反查 / 查询：`<别名>是什么歌`、`<别名>是啥歌`、`<歌曲>有什么别名`。优先查舞萌，未命中时查中二。加 `中二` 前缀可直接查中二
- 推分、进度与段位：`我要在<...>上分`、`<版本><评价>进度`（如 `舞将进度`）、`<等级> <评价> 进度`、`随机<段位/模式>`
- 趣味选曲：`今日mai` / `今日舞萌` / `今日运势`、`mai什么 [推分]`、`秋什么`、`来个<条件>` / `随个<条件>` / `给个<条件>`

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
python tools/preview_b50.py /tmp/b50_preview.png circle     # 舞萌 B50 CiRCLE 主题预览（支持 prism/circle/magical）
python tools/preview_b30.py /tmp/b30_preview.png           # 同时生成 /tmp/o30_preview.png
python tools/preview_extra.py                              # 推分路线、玩家画像、完成表、定数表、趋势图等
python tools/preview_help.py                               # 舞萌 & 中二双栏高清帮助图预览
```

---

## 项目结构

```text
├── AGENTS.md                 # AI Coding Agent 首读交接与红线规范
├── README.md                 # 用户手册、配置说明与命令总览
├── CHANGELOG.md              # 版本变更日志
├── __init__.py               # 为 PluginRuntime 注入服务工厂
├── main.py                   # 插件薄入口（@register、生命周期、116 个 @command 委托路由）
├── metadata.yaml             # AstrBot 插件元数据（v0.5.2）
├── _conf_schema.json         # 插件配置 Schema（19 项配置）
├── requirements.txt          # 运行依赖（含 maimai-py==1.7.0）
├── core/                     # 基础设施层（零外部业务依赖）
│   ├── context.py            # PluginRuntime（子系统装配、Token 自动续期、QQ 面板自动同步）
│   ├── errors.py             # 统一异常体系与中文错误描述
│   ├── event.py              # 跨平台群号/QQ提取与 Plain/Markdown/Image 结果构建
│   ├── http.py               # BaseHTTPClient（ClientSession、代理、安全 JSON 解析）
│   ├── logging.py            # 统一日志封装（AstrBot / 标准库双兼容）
│   ├── models.py             # Pydantic 数据模型
│   ├── pending.py            # PendingManager[T] 限时交互状态管理器
│   ├── storage.py            # UserStore / GroupConfigStore（JSON 原子读写）
│   └── utils.py              # 纯工具函数（ID 映射、难度/范围解析、评级格式化）
├── clients/                  # 外部服务客户端层
│   ├── ds_history.py         # 公开定数快照下载
│   ├── divingfish.py         # 水鱼查分器 + Yuzuchan 别名 HTTP 客户端
│   ├── lxns.py               # 落雪查分器 HTTP + OAuth2 客户端（含 ap_bests / recents / score/history）
│   ├── qr_sync.py            # SGWCMAID 二维码同步服务（maimai-py==1.7.0）
│   ├── cover.py              # 封面与玩家头像/姓名框/背景框并发下载及本地缓存
│   └── qqbot_panel.py        # QQ 官方机器人 OpenAPI v2 /v2/panels 指令面板客户端
├── data/                     # 领域数据与曲库层
│   ├── rating_planner.py     # 双游戏目标 Rating 规划
│   ├── chu_op.py             # 中二 Over Power 与补分榜
│   ├── player_stats.py       # 双游戏玩家画像统计
│   ├── unified.py            # UnifiedScore 统一成绩模型、DX 星数、B40 与理想升档公式
│   ├── filters.py            # 舞萌 & 中二通用「随心配」组合筛选解析与匹配引擎
│   ├── plates.py             # 舞萌版牌与中二称号条件
│   ├── ds_history.py         # 历代定数与日服最新谱面索引
│   ├── mai_ds_history.json   # 舞萌内置快照
│   ├── chu_ds_history.json   # 中二内置快照
│   ├── courses.json          # 舞萌 DX 段位认定课题与血条规则表
│   ├── mai_data.py           # 舞萌曲库/别名 O(1) 索引、Rating/版牌进度、猜歌状态机
│   └── chu_data.py           # 中二曲库/别名与 CHUNITHM Rating 计算
├── render/                   # 图片渲染层（Pillow + NumPy，仅依赖 data.unified）
│   ├── assets/game/          # 186 个官方高清游戏 UI 素材（mai & chu 壁纸、Logo、评级、卡框、段位等）
│   ├── board.py              # 通用条形分表
│   ├── song_card.py          # 高清单曲卡
│   ├── ds_history.py         # 定数变更对照图
│   ├── plate_preview.py      # 牌子详情、牌子图鉴与头像图鉴
│   ├── sprites.py            # 官方贴图缓存加载与组合辅助（DX 星标、Class Emblem、段位索引对齐）
│   ├── badges.py             # 3x 超采样矢量徽章（12 档 Rating 框与缺失素材回退绘制）
│   ├── canvas.py             # B50 / B30 / O30 / 完成表 / 趋势图 / 帮助图共享画布原语
│   ├── b50.py / b30.py       # 官方高清素材 5 列 B50（3 主题）与 CHUNITHM B30 / O30 引擎
│   ├── completion.py         # 高清曲绘完成表 / 未完成表 / 定数表三合一渲染器
│   ├── rating_plan.py        # 推分路线卡
│   ├── profile_card.py       # 玩家画像卡
│   ├── trend.py              # 高清底分趋势折线图渲染器
│   ├── help.py               # 双栏官方游戏主题高清帮助海报渲染器
│   ├── font.py / emoji.py    # 跨平台 CJK/圆体数字字体加载与 Emoji 回退清理
│   ├── image_utils.py        # 饼图、封面 FFT 裁切与 Base64 转换
│   └── cache.py              # 内容哈希图片缓存辅助
├── commands/                 # 命令业务与自然语言路由层
│   ├── collections.py / plate_catalog.py / song_card.py
│   ├── account.py / admin.py / sync.py / nlp.py / score_common.py
│   ├── mai_score.py / mai_search.py / mai_table.py / mai_guess.py / mai_letter.py
│   └── chu_score.py / prober_ext.py / alias.py / fun.py / help.py
├── docs/                     # 架构、接口协议与开发运维文档
│   ├── ARCHITECTURE.md
│   ├── API_AND_INTEGRATIONS.md
│   └── DEVELOPMENT.md
├── tests/                    # 58 个测试文件（780 项测试）与共享夹具
└── tools/                    # 离线渲染预览脚本（preview_b50/b30/extra/help/render）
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
