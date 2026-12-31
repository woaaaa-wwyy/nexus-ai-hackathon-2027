# TECH.md — 技术栈、架构分层与核心模块规格

本文描述 **Xianxiaoyu** 的技术栈、代码分层、依赖规则与**已实现**的 Agent 驱动架构各模块规格。运行主链路概览另见 [`docs/architecture.md`](docs/architecture.md)，API 契约见 [`docs/api-contracts.md`](docs/api-contracts.md)，环境变量见 [`docs/configuration.md`](docs/configuration.md)。

## 1. 技术栈

| 层级 | 技术选型 |
| --- | --- |
| 后端（`service/`） | Python 3.11+、FastAPI、Uvicorn、Pydantic v2、pydantic-settings、httpx、websockets、cryptography、tenacity、`uv` |
| 后端质量工具 | `pytest`、`pytest-asyncio`、`fakeredis`、`ruff`、`mypy`（strict） |
| 桌面端（`desktop/`） | Electron 33、React 18、TypeScript 5.6（strict）、Vite 5 / `electron-vite`、React Router 6、Zustand 5、Tailwind CSS 3、`pnpm` |
| 桌面端测试与打包 | Vitest、React Testing Library、ESLint、Prettier、PyInstaller（`backend.exe`）、`electron-builder`（NSIS） |
| 会话存储（`session/`） | `memory`（默认，开发/演示） / `redis`（生产可选） |
| 安全托管 | Electron `safeStorage` + Windows Credential Manager + `LOCAL_API_TOKEN` 本机鉴权 |

## 2. 分层架构与依赖铁律

```text
desktop/ (Electron Renderer ──typed preload── Electron Main + safeStorage + 应用密码门)
    │ localhost HTTP (X-API-Token / FastAPI /docs 契约)
    ▼
service/main.py (运行期依赖注入组装 / HTTP 路由 / 生命周期)
    ├── adapter_wiring.py  出站白名单封装 (make_qq_send / make_wecom_send) 与 BackgroundTaskSlot
    ├── pipeline.py        闲鱼客服主链路（幂等 → 状态 → 定制 → Agent → 护栏 → 发送 + 审计）
    ├── items_kb.py        商品补充知识库与图片管理
    ├── xianyu/            闲鱼适配 (mock / pyxianyu) 与钥匙串 ─┐
    ├── qq/                QQ 官方 Bot (WS / Webhook / Ed25519) ├─ 严禁直接 import agent/
    ├── wecom/             企业微信 (WS / 回调加解密 / Webhook) ─┘  一律经 core/ 协议衔接
    ├── core/              UMO / AdapterManager / UnifiedPipeline / Plugins / Scheduler
    │                      AgentTool / AgentTrace / JsonlTraceStore / Commands / Dispatcher
    │                      Audit / Notifier / CompositeNotifier / ReplyReporter
    ├── session/           状态机 (auto / paused / closed)、滑动摘要与 Memory / Redis 存储
    ├── agent/             ControlledToolAgent / SingleTurnAgentRunner / builtin_tools
    │                      MCP Client / 混合 RAG / Persona / 多模型角色路由 / Guard / Rules
    │                      Intent / GroupChat / Context / RateLimit
    ├── learning/          本地互动流水、每日总结、话术库（Playbook）与客户档案
    └── monitor/           告警派生、高频问题缺口聚合、运营总览与可选看板抓取
```

## 3. 已实现的核心模块规格

### 3.1 统一寻址 UMO 与 `AdapterManager`
- **实现位置**：`service/core/channel.py`、`service/core/adapters.py`、`service/core/channel_adapters.py`、`service/adapter_wiring.py`。
- **统一寻址格式**：`<instance>:<target_type>:<id>`，例如 `xianyu_default:buyer:<buyer_id>`、`qq_default:group:<openid>`、`wecom_default:chat:<chat_id>`。
- **能力**：管理各平台实例的启停与健康状态、汇总 `config_schema()`、按 `umo` 主动出站 `send_by_umo()`；`adapter_wiring.py` 提供 `BackgroundTaskSlot` 支撑运行期入站任务热启停及目标群白名单出站。

### 3.2 `UnifiedPipeline` 统一消息管线与插件 Hook
- **实现位置**：`service/core/unified_pipeline.py`、`service/core/plugins.py`、`service/pipeline.py`。
- **处理顺序**：
  1. **Step 0 适配器停止门禁**：校验 `AdapterManager.is_running()`，停止态直接拦截（不污染去重窗口、写 `pipeline.adapter_stopped` 审计；QQ `op=13` 校验不受影响）。
  2. **前置硬规则**：`event_id` 幂等去重 → 白名单/管理员校验 → 限流 → 会话状态校验（`closed` 丢弃 / `paused` 只记录不自动回复）。
  3. **`before_event` 插件 Hook**：异常隔离，支持热启停。
  4. **指令优先 / Agent 运行器**：运营指令走 `CommandDispatcher`（跨渠道共享互斥接管锁）；非指令走 `ControlledToolAgent` 或 `SingleTurnAgentRunner`。
  5. **`after_reply` 插件 Hook + 强制护栏**：即使经过插件改写，最终输出仍**强制**经过 `agent/guard.py:check_reply()`。
  6. **发送 + 审计 + 轨迹 + 旁路汇报**：写入 `AuditSink`、`JsonlTraceStore`，并触发 `ReplyReporter` 窗口合并汇报。

### 3.3 受控 Tool-Calling Agent 与持久化轨迹
- **实现位置**：`service/core/agent.py`、`service/agent/tooling.py`、`service/agent/llm_tool_model.py`、`service/agent/builtin_tools.py`。
- **执行机制**：
  - `HttpLLMClient.complete_with_tools()` 与 `ProviderRegistry.complete_with_tools()` 支持原生 OpenAI `tools`/`tool_calls`，遇到不支持原生 FC 的模型自动抛出 `LLMToolsUnsupportedError` 并回退 Prompt JSON 模式。
  - 只读工具通过 `asyncio.gather` 并发执行；写入/协作工具串行执行并强制写审计。
  - 严格校验白名单与最大步数 `AGENT_TOOL_MAX_STEPS`（默认 `4`）；超步数、异常或超时一律安全降级转人工。
- **内置白名单工具**：

| 分类 | 工具名 | 说明与约束 |
| --- | --- | --- |
| 只读 | `get_item_knowledge` | 查询 `items_kb.py` 商品知识库（支持 `item_id` 精确查与 `query` 混合检索） |
| 只读 | `get_buyer_context` | 读取买家历史会话与脱敏学习档案 |
| 只读 | `search_reply_rules` | 基于 `BM25` / 混合检索检索 `agent/reply-rules.md` 相关条款 |
| 写入/协作 | `save_customer_note` | 记录脱敏业务备注，**强制写审计** |
| 写入/协作 | `extract_order_draft` | 提取订单草稿（缺失字段标未提供），**强制写审计** |
| 写入/协作 | `request_human_takeover` | 触发 `Notifier` 捞人通知并自动将当前会话置为 `paused`，**强制写审计** |

- **轨迹持久化**：`JsonlTraceStore` 默认落盘至 `service/data/traces.jsonl`（可用 `TRACE_LOG_PATH` 覆盖），支持按行追加、懒加载恢复、损坏行容错与按 `umo` 容量裁剪。

### 3.4 可扩展 Agent 能力底座（MCP / RAG / Multimodal / Persona / Routing / Scheduler）

| 能力 | 实现文件 | 关键设计 |
| --- | --- | --- |
| **受控 MCP Client** | `service/agent/mcp_client.py` | 零新增第三方依赖（标准库 `asyncio` + `httpx`）；支持 `http`（JSON/SSE）与 `stdio`；鉴权头仅通过 `auth_header_env` 读为 `SecretStr`；外部工具默认强制 `READ`，仅显式列入 `write_tools` 才标 `WRITE` 并走审计。 |
| **轻量混合检索 RAG** | `service/agent/rag.py` | 零依赖中文 unigram/bigram `tokenize_zh` + Okapi `BM25Index`；配置可选 `EMBEDDING_*` 时启用 `HttpEmbeddingClient` + `HybridRetriever` RRF 融合，Embedding 故障静默降级纯 BM25。 |
| **多模态与拟人分段** | `service/core/channel.py`、`service/agent/llm.py`、`service/pipeline.py` | `MessageSegment` / `MessageChain` 支持 `split_text_chunks`；`ChatTurn` 支持 OpenAI Vision `content` 块；由默认关闭的灰度开关 `VISION_UNDERSTANDING_ENABLED` 与 `HUMANLIKE_SPLIT_REPLY_ENABLED` 控制。 |
| **Persona 与长对话摘要** | `service/agent/persona.py`、`service/session/models.py` | `PersonaRegistry` 按 `umo_prefixes` 最长前缀匹配（叠加于 `reply-rules.md` 底座之上，永不绕过红线）；`BuyerSession.summary` 在滑动窗口溢出时自动脱敏压缩历史。 |
| **多模型角色路由** | `service/agent/providers.py` | `ProviderSpec.roles` 支持为供应商标注能力角色（如 `chat_fast` / `chat_agent` / `vision`）；`ProviderRegistry.for_role()` 返回共享锁与 failover 审计的 `RoleRoutedLLMClient`。 |
| **插件与定时任务引擎** | `service/core/plugins.py`、`service/core/scheduler.py` | `PluginRegistry` 支持 `before_event`/`after_reply` 热启停与异常隔离；`UmoScheduler` 支持防重入、热启停与按 `umo` 主动推送。 |

### 3.5 业务动作授权内核（黑客松原型）
- **实现位置**：`service/core/authority_gate.py`。
- **能力**：对退款、改价、采购等状态变更动作统一返回 `bounded_autonomy`、`strict_review` 或 `owner_only` 决策；没有匹配规则、金额非法或角色不符时 fail-closed。
- **审批边界**：人工批准金额不能超过智能体原申请，批准的 `scope` 必须是申请 `scope` 的子集；越界批准明确拒绝。
- **失败升级**：`failure_recipients()` 合并规则中的失败通知人与普通通知人并去重，供现有 QQ/企业微信通知抽象调用。
- **演示边界**：当前为零依赖纯内核与离线测试，不连接真实支付或订单通道；业务工具接入时必须在写操作前调用 `check()` 并写入审计。

### 3.5 Schema 驱动桌面端控制面
- **后端接口**：`/api/adapters/schemas`、`/api/adapters`、`/api/adapters/{id}/toggle`、`/api/sessions/{umo}/traces`、`/api/agent/traces`、`/api/mcp/tools`、`/api/personas`、`/api/plugins*`、`/api/scheduler/jobs*`（完整清单见 [`docs/api-contracts.md`](docs/api-contracts.md)）。
- **桌面端视图**：
  - `AdapterSchemaPanel`（设置页「通用接入」Tab）：根据 Schema 动态渲染，密钥字段仍只走 `safeStorage`。
  - `AgentExtensionsPanel`（设置页「通用接入」Tab）：只读展示 MCP 工具池与 Persona，支持插件与定时任务热启停。
  - `AgentTracePanel`（会话详情页）：按时间轴展示命中规则、工具调用链、护栏拦截状态与转人工原因。

## 4. 验证与质量门禁

```bash
# 后端（在 service/ 目录）
uv run ruff check .
uv run mypy .
uv run pytest

# 桌面端（在 desktop/ 目录）
pnpm lint
pnpm tsc --noEmit
pnpm test
pnpm build
```

所有新增与修改的架构模块均需补齐对应的离线单元测试（不依赖真实闲鱼/QQ/企业微信账号或外部网络）。
