# PROCESS.md — 项目进度、里程碑与变更记录

本文记录 **Xianxiaoyu** 的已实现能力基线、待办事项与变更记录。协作规则见 [`AGENTS.md`](AGENTS.md)，领域知识见 [`KNOWLEDGE.md`](KNOWLEDGE.md)，技术规格见 [`TECH.md`](TECH.md)。

---

## 本地实验 · 单件议价

买家出价后识别条件、计算到手价、校验底线，再由店主批准。只使用虚构数据，不发消息，不改平台价格。接口见[议价试算](docs/api-contracts.md#议价试算)，MCP 台账见[单独说明](docs/mcp-deal-desk.md)。

### 运行演示

以下启动器需要 `service/.venv`，三种演示的数据互相独立。

| 入口 | 另外需要 | 说明 |
| --- | --- | --- |
| [start-deal-desk.cmd](start-deal-desk.cmd) | 端口 18766 | 多买家台账和店主确认页，供 MCP 客户端使用 |
| [start-desktop-demo.cmd](start-desktop-demo.cmd) | desktop 装好依赖并执行 `pnpm build` | 桌面离线演示，不监听端口，不加载账号 |
| [start-deal-demo.cmd](start-deal-demo.cmd) | desktop 执行 `node scripts/pricing-demo.mjs`，端口 18765 | 浏览器演示，可加 `--model fake` 或 `--model real` |

普通桌面端的「议价工作台」只在 mock 通道下可用。

桌面演示可以这样走：

1. 输入 160 包邮，分析并申请，会因低于底线被拦下。
2. 输入 185 包邮并申请，点「模拟买家撤价」，批准按钮消失。
3. 输入 180 包邮并申请，点「模拟复核故障」后批准会失败，但仍可人工接管。停止再启动，接管状态保留。
4. 恢复复核和模拟，输入 187 包邮，申请并批准。关窗重开后不能重复批准。

### 模型识别

[deal_model.py](service/agent/deal_model.py) 只在本地规则认不出时调用，默认关闭。模型只摘录原文依据，金额由代码解析，对不上原文就转为澄清。提示词只含买家原话和公开标价。模型超过五秒或出错也转为澄清。伪装授权靠固定词表识别，不能覆盖所有说法，所以仍由店主批准。

`--model real` 会把买家消息发给 `service/.env` 里配置的供应商，请只用虚构消息。桌面离线演示和便携包不接模型。

2026-12-30 用 deepseek-flash 测过一次，20 条自编消息符合 17 条，没有把非报价误认成报价，单条 0.4 至 0.8 秒。只用规则是 11 条。不符合的 M3、M5、M7 都转为澄清，其中 M5 的「今天发」算不算条件有争议，标签没有事后修改。样本少且只跑一次，不代表真实准确率。原始回答见 [deal_model_run1.json](service/scripts/deal_model_run1.json)。

之后修改了提示词，**还没有用真实模型重测**。重测用另外 30 条，在改提示词前已提交冻结：

`python -m scripts.deal_model_bench --source real --group hold --save <新文件>`

### 授权核心

复核使用 Whisper7081 的 `core/authority_gate.py`（fork 分支 feat/xianxiaoyu，84b87ad），文件未改动，接入代码在 [deal_authority.py](service/agent/deal_authority.py)。它只能否决，撤价、接管、过期和版本冲突由本地状态机处理。

核心要求批准金额不超过申请金额，而议价是成交价越低风险越大，所以传入让价总额。核心会把 NaN 批准金额判为通过，也接受空的批准范围，适配层两者都拒绝。是否在核心内修复，待与 Whisper7081 确认。`failure_recipients` 和通知还没有使用。

### 便携包

已构建的 r1 不含授权核心、平台服务费和本次文案修改。改过脚本后的 r2 还没有构建。

复建需要 Windows x64、CPython 3.12.14 和独立的构建环境，并先提交源码：

1. 在 service 设置 `UV_PROJECT_ENVIRONMENT` 指向独立目录，运行 `uv sync --frozen --group build --no-dev`。
2. 用该环境运行 `python -m PyInstaller --onedir --console --noupx --name deal-worker --paths . --distpath <输出目录> --workpath <工作目录> --specpath <规格目录> scripts/deal_stdio.py`。
3. 在 desktop 运行 `./scripts/assemble-portable.ps1 -Worker <输出目录>/deal-worker -OutputRoot <全新绝对路径> -BuildPython <构建环境的 python.exe> -Version <版本名>`。
4. 运行 `node scripts/verify-offline.cjs <Playwright 模块路径> <解压目录>` 验收。

便携包只在一台 Windows 11 电脑上验收过，没有在第二台电脑上测试。

### 检查

在 `service` 目录运行：

| 命令 | 作用 |
| --- | --- |
| `python -m pytest` | 全部后端测试 |
| `python -m scripts.deal_acceptance dev`（或 `hold`） | 回放冻结的状态用例，12 条开发、16 条留出 |
| `python -m scripts.deal_model_bench --source off` | 复杂表达识别，仅规则 |
| `python -m scripts.deal_bench` | 30 条自编报价的分流，和关键词拒价对照 |
| `python -m scripts.replay_deals` | 只读复核演示库的金额和审批顺序 |

`--source fake` 的答案按用例写成，20/20 只说明接线正确，不是效果数据。这些用例都由团队编写，不能证明线上效果。

在 `desktop` 目录，`python scripts/verify-deal.py` 用 Edge 走浏览器演示，`node scripts/verify-offline.cjs` 走桌面演示，两者都需要 Playwright，使用临时数据库。

冻结用例用 `git hash-object` 核对，不要修改：

| 文件（service/scripts） | 标识 |
| --- | --- |
| deal_dev.json | 38433fbe6108c8a963bce956e3ec487bed28d4cd |
| deal_hold.json | 3af3203a2a95a3143dac09eb8f40a50480f8f593 |
| deal_model_cases.json | 5f400a7d35b5e59302b2906c21e409205dbc3c69 |
| deal_model_hold.json | 11f32df51b008aab1045a578b699c154ba64289b |

演示库只保存在本机，没有自动清理，也没有操作人身份认证和防篡改保证。

## 1. 已实现能力基线

### 客服主链路与多渠道适配
- **闲鱼消息接入（`service/xianyu/`）**：`mock`（离线开发与评审演示默认）与 `pyxianyu`（可选 extra，Windows Credential Manager 存储 Cookie）。
- **会话状态机（`service/session/`）**：`auto` / `paused` / `closed`，支持 `memory` / `redis` 与长对话滑动摘要压缩。
- **核心统一抽象（`service/core/`）**：`channel.py`（`UMO`、`ChannelEvent`、`MessageChain`）、`adapters.py`、`channel_adapters.py`、`unified_pipeline.py`、`commands.py`、`dispatcher.py`（共享接管锁互斥）、`audit.py`、`notify.py`、`reply_report.py`。
- **QQ 官方 Bot（`service/qq/`）**：WS / Webhook（含 `op=13` 令牌门禁与 Ed25519 验签）、群指令（`pause` / `resume` / `status` / `reply` / `note` / `copysend` / `help`）、自然语言二次确认、群答疑与三条主动通知链路。
- **企业微信（`service/wecom/`）**：智能机器人 WS 长连接、URL 回调（SHA-1 验签 + AES-256-CBC 加解密）、群机器人 Webhook、媒体上传与图片通知。
- **旁路汇报**：`ReplyReporter` 默认按 60 秒窗口合并闲鱼自动回复与人工代发摘要至 QQ 群。

### 受控 Agent 与可扩展架构（全部落地）

| 阶段 | 目标 | 关键交付 | 状态 |
| --- | --- | --- | --- |
| **Stage 1–3** | Agent 驱动架构最小闭环 | `UMO`、`AdapterManager`、`UnifiedPipeline`、`ControlledToolAgent`、Schema 驱动 `AdapterSchemaPanel` 与 `AgentTracePanel`。 | 已完成 |
| **P0-1** | AdapterManager 真实接线 | `adapter_wiring.py` 白名单出站与 `BackgroundTaskSlot`；三渠道入站/出站统一接入。 | 已完成 |
| **P0-2** | UnifiedPipeline 停止门禁 | Step 0 适配器停止门禁（`pipeline.adapter_stopped` 审计）；`SingleTurnAgentRunner`；QQ / 企微全部入站接入。 | 已完成 |
| **P0-3** | 原生 `tools`/`tool_calls` | OpenAI 原生 Function Calling（自动回退 Prompt JSON）、并发只读工具、串行写入强审计。 | 已完成 |
| **P0-4** | `TraceStore` 持久化 | `JsonlTraceStore` 按行追加落盘（默认 `service/data/traces.jsonl`），损坏行容错与容量裁剪。 | 已完成 |
| **P1-1** | 受控 MCP Client | 零依赖 `agent/mcp_client.py`（HTTP JSON/SSE + Stdio），默认 `READ`，暴露 `GET /api/mcp/tools`。 | 已完成 |
| **P1-2** | 多模态 `MessageChain` 与 VLM | `ChatTurn` 支持 OpenAI Vision，灰度开关 `VISION_UNDERSTANDING_ENABLED` 与 `HUMANLIKE_SPLIT_REPLY_ENABLED`。 | 已完成 |
| **P1-3** | Persona 与长对话摘要 | `agent/persona.py` 最长前缀路由（`GET /api/personas`）；`BuyerSession.summary` 自动脱敏压缩。 | 已完成 |
| **P1-4** | 轻量混合检索 RAG | 零依赖中文 `BM25Index` + 可选 `HttpEmbeddingClient` RRF 融合；升级 `search_reply_rules` / `get_item_knowledge`。 | 已完成 |
| **P1-5** | 多模型角色路由 | `ProviderSpec.roles` + `RoleRoutedLLMClient`（`chat_fast` / `chat_agent` / `vision`）与 failover 审计。 | 已完成 |
| **P2-1** | 插件 Hook 与定时任务 | `core/plugins.py`（`before_event` / `after_reply` + 强制护栏）与 `core/scheduler.py`（防重入 + `send_by_umo`）。 | 已完成 |
| **P2-2** | 桌面端扩展控制面 | `AgentExtensionsPanel.tsx`（MCP/Persona 展示，插件与定时任务热启停）与 LLM 角色标签。 | 已完成 |

### 桌面端与安全能力（`desktop/`）
- 应用级密码门（3 次失败按 5/10/15 分钟阶梯锁定，持久化至 `safeStorage`）、找回问题重置、受信任设备记住登录。
- 通用接入 Schema 字段交互（`select` / `string` 就地保存，密钥不回显）。
- 多供应商 LLM 卡片支持“获取模型”（`config:fetch-provider-models` 由主进程请求 `GET {base_url}/models`）。
- 运营总览看板（`/overview`）、会话详情与轨迹面板、商品资料与图片管理、客户档案/每日总结/话术库、告警与审计流。

---

## 2. 待验证与待办事项

- [ ] **离线演示数据与脚本**：整理精选 Mock 对话样本，便于无真实账号下快速验证主链路。
- [ ] **`pyxianyu` 真实账号字段校准**：在测试小号上运行 `service/scripts/xianyu_probe.py` 校准推送字段、稳定消息 ID 与商品 ID 位置。
- [ ] **多渠道端到端回归**：在真实 QQ 群、企业微信内部群与打包桌面端上完成完整回归。

---

## 3. 项目变更记录（只追加，不覆盖）

### 2026-12-31 · feat · 议价台账轻量库存
- 每件商品可登记手里的件数，存在原有 SQLite。店主批准时占住一件，没货时不能申请或批准。规则见 `docs/mcp-deal-desk.md`。
- 验证：覆盖并发批准、重复点卖出、每步重新打开数据库的随机操作和旧数据升级。未接平台订单，未使用真实买家数据。

### 2026-12-31 · feat · 平台服务费按比例计算
- 商品规则新增平台费率和单笔封顶，由店主填写。到手价、最低报价和授权判断使用同一结果，桌面端、店主确认页和 MCP 同步显示。
- 例子：172 元包邮、运费 12 元、费率 1.6%，服务费 2.75 元，到手 157.25 元，低于 160 元底线，最低报价为 174.80 元。
- 旧数据的费率默认为 0，金额不变。冻结用例未改动。规则来源与假设见 `docs/api-contracts.md`。

### 2026-12-30 · feat · 议价台账 MCP 服务与店主确认页
- 新增 `service/deal_mcp.py`、`service/deal_desk_app.py`、`service/agent/deal_desk.py` 和 `start-deal-desk.cmd`，未增加依赖。议价状态规则与授权复核沿用原实现，存储改为可按买家和商品分开。
- MCP 客户端可以查询、登记和申请，批准只在店主确认页提供。
- 验证：新增测试通过，官方 Python SDK 2.4.1 客户端完成查询、登记和申请，浏览器完成批准、改底线和还价。未用带模型的 AI 客户端测试，未接真实买家。

### 2026-12-28 · feat · 黑客松授权与审计层内核
- 新增 `service/core/authority_gate.py`：统一表达动作请求、三类决策、金额阈值、通知名单、审批越界检查与失败升级名单。
- 新增 `service/tests/test_authority_gate.py`：覆盖自主退款、未知动作 fail-closed、审批金额越界和失败通知去重。
- 当前只实现离线授权内核，不连接真实支付；后续业务工具接入必须把授权检查放在写操作之前。
- 验证：本地虚拟环境定向 pytest（授权内核、审计 API、受控工具）14 项通过。

### 2026-12-27 · docs · 独立拆出与比赛文档架构重写
- **范围**：`README.md`、`AGENTS.md`、`SECURITY.md`、`TECH.md`、`KNOWLEDGE.md`、`PROCESS.md`、`docs/*.md`（不改代码与依赖）。
- **改动**：
  - 将 `Xianxiaoyu/` 整理为完全自包含的独立项目文档体系；
  - 彻底清除旧仓库的历史目录编号、失效外部日志/旧渠道文档链接与模版占位符；
  - 重写 `README.md`（功能概览、本地启动与使用说明、全量文档索引）、`AGENTS.md`（按任务分支的 Context Router、安全红线与验收标准）、`SECURITY.md`、`TECH.md`、`KNOWLEDGE.md`、`PROCESS.md`；
  - 补齐 `docs/api-contracts.md`（新增 Agent 控制面、MCP、Persona、插件、定时任务与 LLM 测试接口）和 `docs/configuration.md`（新增 Agent/MCP/RAG/Vision/Persona 环境变量），并同步清理 `docs/` 中其他专题文档。
- **验证**：全量 Markdown 相对链接检查、末尾换行检查、历史残留 grep 检查、隐私与密钥特征检查（见交付汇报）。

### 2026-12-30 · 闲鱼登录、商品与历史同步

- 保留 Electron、React、FastAPI 和默认模拟模式。在独立窗口扫码，主进程合并双域登录态，后端校验并将刷新结果分片写入 Windows 凭据管理器。取消两个渲染进程手动输入入口。
- 无凭据时等待登录。重新登录重建入站队列与消费者，托管注册、心跳、刷新和退避重连。状态接口增加最近连接错误。
- 新增批量在售商品同步和只读会话同步。后台自动执行，桌面端提供重试。多条推送逐一解析，保留商品 ID、消息 ID 和图片，历史记录不进入自动回复链路。
- 回合前和买家上下文工具可回读本地档案。MCP 工具声明买家或会话字段时，校验宿主身份。未启用外部记忆服务。
- 离线测试覆盖重复登录、历史去重与禁发、断线重连、商品映射、渲染进程边界和记忆回读。真实账号字段、会话列表参数和发送能力仍需重新扫码验证，步骤见[闲鱼接入说明](docs/xianyu-setup.md)。

### 2026-12-31 · 修复闲鱼历史会话同步

- 只读实测确认旧会话列表请求返回 404。改用 `listNewest`、SDK 消息编号和初始化等待，解析单聊嵌套字段，跳过系统会话和平台省略消息数组的正常空页。
- 审计区分列表和消息请求失败，记录受控原因或数字状态码。回归覆盖空页后继续导入、拒绝响应、请求超时和异常分页。实网仅验证读取与解析，未测试发送。

### 2026-12-31 · 合并议价实验后的闲鱼同步与商品试算

- 在本地议价实验基础上保留扫码登录与历史回填。逐件保存商品，单会话失败可继续，登录页展示分项状态、部分成功和重试。
- 实时入站与历史回填共享买家锁，按消息时间读取近期档案，商品线索唯一时可续接上下文。历史回填不触发回复。
- 商品看板支持用当前商品做只读议价试算，费用与底线需店主填写。保持原模拟审批与真实通道隔离。
