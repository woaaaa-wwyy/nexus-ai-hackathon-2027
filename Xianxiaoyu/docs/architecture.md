# 系统架构

本文概览 **Xianxiaoyu** 当前代码的运行结构、消息主链路、模块职责与依赖边界。详细模块规格见 [`../TECH.md`](../TECH.md)。

## 运行结构

```text
Electron Renderer
    │ typed preload API / HTTP client (X-API-Token)
    ▼
Electron Main Process ── manages Python backend process, safeStorage secrets & app password gate
    │ localhost FastAPI
    ▼
service/main.py ── runtime wiring / routes / lifecycle
    ├── adapter_wiring.py  outbound whitelists & BackgroundTaskSlot
    ├── pipeline.py        inbound support pipeline
    ├── items_kb.py        item supplemental knowledge & images
    ├── xianyu/            Xianyu message & item adapter (mock / pyxianyu)
    ├── qq/                official QQ Bot adapter (WS / Webhook / Ed25519)
    ├── wecom/             official WeCom adapter (WS / URL callback / Webhook / media)
    ├── core/              UMO, AdapterManager, UnifiedPipeline, plugins, scheduler,
    │                      commands, dispatcher, audit, notify, reply_report
    ├── session/           auto / paused / closed state machine, sliding summary & store
    ├── agent/             ControlledToolAgent, MCP, hybrid RAG, Persona, role routing,
    │                      guardrails, reply rules, intent, group chat & rate limit
    ├── learning/          local summaries, playbook & buyer records
    └── monitor/           alerts, overview, question aggregation & optional scraper
```

## 消息主链路

1. **入站接收与停止门禁**：`xianyu/`、`qq/`、`wecom/` 将消息标准化为 `ChannelEvent(umo=...)` 后进入 `UnifiedPipeline` / `SupportAgent`；Step 0 检查 `AdapterManager.is_running()`，停止态直接拦截并写 `pipeline.adapter_stopped` 审计。
2. **前置硬规则**：按 `event_id` 幂等去重、白名单/管理员校验、限流与会话状态校验（`closed` 丢弃、`paused` 只记录不自动回复）。
3. **插件前置 Hook 与指令优先**：执行 `PluginRegistry` 的 `before_event`；命中运营指令走共享 `CommandDispatcher`（跨渠道互斥接管锁，冲突记 `<channel>.channel.conflict`）。
4. **受控 Agent 推理**：非指令消息进入 `ControlledToolAgent`（启用 `AGENT_TOOL_CALLING_ENABLED`）或 `SingleTurnAgentRunner`，以 `agent/reply-rules.md` 为底座叠加 `PersonaRegistry` 与商品/话术/RAG 上下文，按能力角色路由多供应商 LLM。
5. **后置插件 Hook 与强制护栏**：经过 `after_reply` Hook 后仍强制执行 `agent/guard.py:check_reply()`；不通过或异常时安全降级转人工并触发 `Notifier`。
6. **发送、审计、轨迹与旁路汇报**：经 `AdapterManager.send_by_umo()` 或渠道客户端出站，落盘审计与 `JsonlTraceStore`；旁路 `ReplyReporter` 默认按 `REPLY_REPORT_WINDOW_SECONDS=60` 窗口合并汇报至 QQ 群（失败静默，不影响主链路）。

## 闲鱼连接与历史记录

真实通道通过 `ManagedLive` 复用 SDK 注册、心跳和发送格式，单个接收循环按请求 ID 分发 RPC 响应和推送。注册、刷新及商品 HTTP 调用在线程池执行。换号先停止适配器和同步，关闭连接并替换队列，然后重连并启动新消费者。

`service/xianyu_sync.py` 在应用层组装商品库、会话状态机和学习记录器。历史消息只进入导入流程并登记去重 ID，不进入 `InboundWorker` 或 Agent。实时消息沿用原有护栏。实时入站判重和会话写入与回填使用同一个买家锁，监控、模型生成和平台请求在锁外执行。同步进度仅在当前通道运行期间保留。

## 模块职责

| 路径 | 职责 | 状态 |
| --- | --- | --- |
| `desktop/` | Electron 外壳与 React 界面（含 `AdapterSchemaPanel`、`AgentTracePanel`、`AgentExtensionsPanel`） | 已实现 |
| `service/main.py` | FastAPI 应用、路由、鉴权中间件、生命周期与依赖注入 | 已实现 |
| `service/adapter_wiring.py` | QQ / 企业微信白名单出站封装与 `BackgroundTaskSlot` 热启停 | 已实现 |
| `service/core/` | 跨层协议、UMO、`AdapterManager`、`UnifiedPipeline`、插件、定时任务、指令派发、审计与通知 | 已实现 |
| `service/agent/` | Tool-Calling、MCP Client、混合 RAG、Persona、多模型角色路由、护栏、规则与群答疑 | 已实现 |
| `service/xianyu/` | `mock` 与 `pyxianyu` 通道适配及系统钥匙串 | 已实现（真实账号字段待校准） |
| `service/qq/` | QQ 官方 Bot 事件、指令、WS、Webhook（Ed25519）与通知 | 已实现 |
| `service/wecom/` | 企业微信智能机器人 WS、URL 回调加解密、群机器人 Webhook 与媒体上传 | 已实现 |
| `service/session/` | 会话状态机、长对话滑动摘要与 Memory / Redis 存储 | 已实现 |
| `service/items_kb.py` | 商品补充知识与图片存储 | 已实现 |
| `service/learning/` | 本地互动流水、每日总结、话术库与客户档案 | 已实现 |
| `service/monitor/` | 告警派生、运营总览、高频问题缺口与可选只读看板抓取 | 已实现（看板 `@experimental`） |

## 依赖规则

- `desktop/` 仅通过 FastAPI 与受限 preload IPC 交互，渲染进程不能直接调用平台 API 或接触密钥。
- 适配层（`xianyu/`、`qq/`、`wecom/`）只依赖 `core/`、`session/` 与 `config.py`，**严禁直接 import `agent/`**。
- 跨层能力（通知、群答疑、意图解析、买家上下文、工具）一律以 `core/` `Protocol` 表达，由 `main.py` 运行期注入。
- API Schema 以运行中的 FastAPI `/docs` 为准，前端共享类型同步跟随。

## 本地数据与密钥

桌面端主进程通过 Electron `safeStorage` 加密敏感配置，并以环境变量形式注入后端子进程；后端只读环境变量，不读取桌面端 `config.json`。运行数据位于 `service/data/`（已被 `.gitignore` 排除）。详见 [配置与密钥](configuration.md) 与 [桌面端开发约定](desktop-development.md)。
