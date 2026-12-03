# 架构规范与新功能开发指南

> 适用版本：`v0.5.0+`

## 1. 分层架构与单向依赖规则

代码严格按如下有向无环图（DAG）组织，**底层不得反向导入上层**：

```text
main.py  (AstrBot 装饰器注册 & 生命周期委托)
   │
   ▼
commands/ (命令处理、服务状态、自然语言路由)
   │
   ├──▶ render/   (Pillow 渲染：分表引擎、帮助图、图表/裁切、字体、emoji 回退)
   │
   ▼
data/     (领域模型与曲库/别名/猜歌管理：MusicDataManager, ChuDataManager, UnifiedScore)
   │
   ▼
clients/  (外部协议客户端：MaimaiAPI, LxnsAPI, QRSyncService, CoverCache)
   │
   ▼
core/     (零外部业务依赖的基础设施：logging, errors, models, utils, event, http, storage, pending, context)
```

### 各层职责边界

- **`core/`**
  - `logging.py`：`get_logger()` 统一处理 AstrBot logger 与标准库 fallback。
  - `errors.py`：`MaimaiError` 异常继承体系与 `describe_error()`。
  - `models.py`：Pydantic 模型（`Music`, `UserInfo`, `Alias`, `GuessData` 等）。
  - `utils.py`：纯函数（难度解析、范围解析、ID 映射 `lxns_id_to_df`/`df_id_to_lxns`、评级/FC 格式化、代理规范化）。
  - `event.py`：跨平台消息事件解析（`user_key`, `group_id`, `is_group_message`, `extract_at_qq`, `plain_result`, `markdown_result`, `image_result`）。
  - `http.py`：`BaseHTTPClient` 封装 `ClientSession` 生命周期、代理透传与非 JSON 容错解析。
  - `storage.py`：`UserStore`（`users.json`）与 `GroupConfigStore`（群级开关/默认游戏/查分器/推送 session）。
  - `pending.py`：`PendingManager[T]` 统一管理限时交互等待状态，覆盖重入取消旧超时任务与 `terminate()` 清理。
  - `context.py`：`PluginRuntime` 持有各子系统与双游戏 `CoverCache`，提供带 per-user 锁的 `get_lxns_token()`、`resolve_credentials()`、`resolve_game()`、`initialize()`、`close()`。
- **`clients/`**
  - `divingfish.py`：`MaimaiAPI(BaseHTTPClient)`，无共享用户凭据。
  - `lxns.py`：`LxnsAPI(BaseHTTPClient)`，所有用户态接口显式接收 `access_token`。
  - `qr_sync.py`：`QRSyncService`（基于 `maimai-py==1.6.0`），异常映射惰性加载。
  - `cover.py`：`CoverCache(BaseHTTPClient)`，复用连接池并安全关闭图像句柄。
  - `qqbot_panel.py`：`QQBotPanelClient(BaseHTTPClient)`，在插件初始化或管理员触发时将常用命令同步至 QQ 官方机器人 `/v2/panels` 指令面板。
- **`data/`**
  - `unified.py`：`UnifiedScore` 及各数据源转换器。
  - `mai_data.py`：`MusicList`（O(1) 索引）、`AliasList`（O(1) 索引）、`GuessManager`（`round_id` + 后台任务生命周期）、`MusicDataManager`。
  - `chu_data.py`：`ChuSong`、`ChuDataManager`（含定数表缓存）及 CHUNITHM 评级/Rating 计算。
- **`render/`**
  - `board.py`：B30 通用分表画布引擎（`BoardTheme` + `render_score_board`），内置标题超长省略截断。
  - `badges.py`：3x 超采样街机元素绘制库（11 档 Rating 框、段位、评级/FC/FS 徽章、DX 星标、默认头像）。
  - `assets/`：原创无版权晴空棱镜 B50 背景图与页眉横幅素材（支持缺失时纯渐变回退）。
  - `b50.py`（5 列晴空棱镜街机卡片网格与动态推分表）/ `b30.py` / `help.py` / `font.py` / `emoji.py` / `image_utils.py` / `cache.py`。
- **`commands/`**
  - 服务类：`AccountService`、`AdminService`、`SyncService`、`NlpService`、`AliasPushService`。
  - 纯路由/无状态 handler：`mai_score.py`、`chu_score.py`、`mai_search.py`、`mai_table.py`、`mai_guess.py`、`alias.py`、`fun.py`、`help.py`、`score_common.py`。

---

## 2. 新增功能接入规范

1. **新增命令**：
   - 在 `commands/` 对应模块编写 `async def xxx_handler(event, ...)`（使用 `core.event.plain_result` / `markdown_result` / `image_result` 产出结果，不在 async generator 内 `return <value>`）。
   - 若为无前缀自然语言触发，在 `commands/nlp.py` 的 `NlpService.handle()` 添加预编译正则分支。
   - 在 `main.py` 注册 `@command(...)` 并委托给对应 handler 或 service（检查 `self.rt.is_group_disabled(event)` 与曲库就绪状态）。
   - 在 `commands/help.py` 的 `HELP_SECTIONS`（或 `ADMIN_HELP_TEXT`）同步登记；文本与图片帮助会自动同步。
2. **新增外部 API 方法**：
   - 继承 `BaseHTTPClient`，通过 `self._get_session()` 与 `self._read_json()` 发请求，**禁止**在客户端实例上保存任何用户级共享 token。
3. **新增限时交互流程**：
   - 使用 `core.pending.PendingManager`，确保重入自动取消旧任务且在插件 `terminate()` 时调用 `cancel_all()`。
4. **新增渲染图**：
   - 在 `render/` 中消费 `UnifiedScore` 或纯数据字典，避免直接依赖外部 API 模型；文本绘制统一经过 `sanitize_emoji()` 并使用 `render.font.get_font()`。
