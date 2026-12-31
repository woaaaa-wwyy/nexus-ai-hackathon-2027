# xianyu-custom-agent（Xianxiaoyu）

面向闲鱼店铺客服场景的多渠道 AI Agent 项目，由 **Python / FastAPI 后端**（`service/`）和 **Electron + React 桌面端**（`desktop/`）组成。当前维护 **闲鱼（`xianyu`）+ QQ 官方 Bot（`qq`）+ 企业微信（`wecom`）** 三个渠道，默认 `mock` 模式无需真实账号即可本地运行和测试。

## 功能概览

- **统一消息管线与多渠道接入**：通过 `UMO`、`AdapterManager` 与 `UnifiedPipeline` 统一处理闲鱼、QQ 官方 Bot（WS / Webhook）和企业微信（智能机器人 WS / URL 回调 / 群机器人 Webhook）的入站、出站与适配器启停门禁。
- **受控 Tool-Calling Agent 与硬护栏**：以 `agent/reply-rules.md` 为 System Prompt 底座，支持原生 OpenAI `tools`/`tool_calls`（不支持时自动回退 Prompt JSON）、只读工具并发、写入工具串行审计及步数上限兜底转人工。所有对外回复必须经过 `agent/guard.py:check_reply()`，拦截乱报价、交期承诺、绝对化用语和站外引流。推理轨迹落盘至 `JsonlTraceStore`，可在桌面端 `AgentTracePanel` 查看。
- **扩展能力**：内置零依赖受控 MCP Client（HTTP/SSE 与 Stdio）、中文 BM25 + 可选 Embedding RRF 混合检索 RAG、多模态 `MessageChain` 与 VLM 视觉理解灰度开关、按 `UMO` 绑定的 Persona 与长对话摘要压缩、多模型按能力角色路由（`chat_fast` / `chat_agent` / `vision`）与故障转移、`PluginRegistry` 插件 Hook 和 `UmoScheduler` 定时任务引擎。
- **跨渠道人工接管**：QQ 与企业微信共享 `CommandDispatcher` 和互斥接管锁，支持 `pause` / `resume` / `status` / `reply` / `note` / `copysend` / `help`、自然语言指令（回显确认）、群答疑及旁路合并汇报（`ReplyReporter`）。
- **桌面端与密钥隔离**：Electron 主进程使用 `safeStorage` 加密凭据、Windows Credential Manager 存储闲鱼 Cookie，启动后端时注入环境变量并生成随机 `LOCAL_API_TOKEN`。渲染进程保持 `contextIsolation: true`、`nodeIntegration: false`，不接触密钥；界面提供应用级密码门、运营总览、Schema 驱动的 `AdapterSchemaPanel` 与 `AgentExtensionsPanel`。

## 目录结构

```text
Xianxiaoyu/
├── agent/          # 运行期加载的客服回复规则（reply-rules.md）
├── service/        # Python 3.11+ / FastAPI 后端
│   ├── main.py     # 应用入口、路由、生命周期与本地鉴权
│   ├── config.py   # 环境变量配置与启动校验（单一事实源）
│   ├── core/       # 跨层协议、UMO、AdapterManager、UnifiedPipeline、插件、定时任务、指令派发、审计、通知
│   ├── agent/      # Tool-Calling、MCP Client、RAG、Persona、多模型路由、护栏、规则、限流、群答疑
│   ├── session/    # 会话状态机（auto / paused / closed）与 Memory / Redis 存储
│   ├── xianyu/     # 闲鱼通道（mock / pyxianyu）与系统钥匙串
│   ├── qq/         # QQ 官方 Bot 适配
│   ├── wecom/      # 企业微信适配
│   ├── learning/   # 本地互动流水、每日总结、话术库与客户档案
│   ├── monitor/    # 告警、高频问题聚合、运营总览与可选看板抓取
│   ├── scripts/    # 联调自检与打包脚本
│   └── tests/      # 离线 pytest 单元测试
├── desktop/        # Electron 33 + React 18 + TypeScript 桌面端
│   └── src/        # main / preload / renderer / shared
├── docs/           # 专题技术与接入文档
├── AGENTS.md       # 协作规则、安全红线与按任务读文档路由（AI 助手先读这里）
├── KNOWLEDGE.md    # 领域术语、业务规则与架构决策（ADR）
├── TECH.md         # 技术栈、分层与核心模块规格
├── PROCESS.md      # 已实现能力基线、待办事项与变更记录
└── SECURITY.md     # 安全边界、本地鉴权与泄漏处置
```

## 使用说明

### 环境要求

- Python 3.11+ 与 [`uv`](https://docs.astral.sh/uv/)
- Node.js 20+ 与 [`pnpm`](https://pnpm.io/)
- 离线 `mock` 开发与测试支持跨平台；真实闲鱼钥匙串与 NSIS 安装包面向 Windows。

### 1. 启动后端（默认 `mock` 模式）

```powershell
# Windows PowerShell
cd service
uv sync
Copy-Item .env.example .env
$env:LOCAL_API_TOKEN = "dev-local-token-change-me"
uv run uvicorn main:app --reload --port 10086
```

```bash
# macOS / Linux / Git Bash
cd service
uv sync
cp .env.example .env
LOCAL_API_TOKEN=dev-local-token-change-me uv run uvicorn main:app --reload --port 10086
```

- 在 `service/.env` 中填入任意 OpenAI 兼容的 `LLM_API_KEY` 即可调用真实模型；仅运行离线 `pytest` 不需要真实 Key。
- 独立启动后端默认开启 `LOCAL_API_TOKEN` 鉴权（`/healthz`、`/docs` 及带签名的平台回调除外）；本地开发也可显式设置 `LOCAL_API_AUTH_ENABLED=false`。
- 启动后可访问：
  - 健康检查：`http://127.0.0.1:10086/healthz`
  - 接口文档：`http://127.0.0.1:10086/docs`
- 注入一条模拟买家消息（PowerShell 的 `Invoke-RestMethod` 会弄坏中文 UTF-8，建议直接用 `/docs` 或 Node）：

  ```bash
  node -e "fetch('http://127.0.0.1:10086/api/simulate/inbound',{method:'POST',headers:{'Content-Type':'application/json','X-API-Token':'dev-local-token-change-me'},body:JSON.stringify({msg_id:'demo-1',buyer_id:'buyer-1001',buyer_nick:'测试买家',item_id:'item-1',text:'这款能便宜点吗？'})}).then(r=>r.json()).then(console.log)"
  ```

### 2. 启动桌面端

```bash
cd desktop
pnpm install
pnpm dev
```

桌面端主进程会自动拉起 Python 后端、生成并注入 `LOCAL_API_TOKEN`，并将敏感凭据写入 Electron `safeStorage`。首次打开需设置至少 6 位应用级管理密码及找回问题，随后可在「系统设置」中配置 LLM 供应商、QQ / 企业微信凭据与通用接入参数。

### 3. 真实渠道与进阶配置

| 需求 | 参考文档 |
| --- | --- |
| 接入真实闲鱼通道（`pyxianyu`，可选依赖） | [docs/xianyu-setup.md](docs/xianyu-setup.md) |
| 接入 QQ 官方 Bot（WS / Webhook、群指令与通知） | [docs/qq-bot.md](docs/qq-bot.md) |
| 接入企业微信（智能机器人 WS / URL 回调 / 群 Webhook） | [docs/wecom-bot.md](docs/wecom-bot.md) |
| 配置多供应商 LLM、能力角色路由与连通性自检 | [docs/llm-providers.md](docs/llm-providers.md) |
| 开启 Tool-Calling / MCP / RAG / Vision / Persona | [docs/configuration.md](docs/configuration.md) · [TECH.md](TECH.md) |
| 用 AI 客户端查询和申请议价（MCP） | [docs/mcp-deal-desk.md](docs/mcp-deal-desk.md) |
| 打包 Windows 安装包 | [docs/desktop-development.md](docs/desktop-development.md) |

## 验证与检查

```bash
# 后端（在 service/ 目录执行）
uv run ruff check .
uv run mypy .
uv run pytest

# 桌面端（在 desktop/ 目录执行）
pnpm lint
pnpm tsc --noEmit
pnpm test
pnpm build
```

Windows / 沙箱环境下的常见坑（`uv` 缓存路径、`pytest` 临时目录、中文路径打包等）见 [docs/development-plan.md](docs/development-plan.md)。

## 文档索引

如果让 AI 助手参与开发，请先让它读取 [`AGENTS.md`](AGENTS.md)（里面有按任务分支查文档的路由表和安全/架构约束）。

| 文档 | 内容 |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | 协作规则、安全红线、依赖边界与验收标准 |
| [`KNOWLEDGE.md`](KNOWLEDGE.md) | 术语表、业务规则与架构决策（ADR） |
| [`TECH.md`](TECH.md) | 技术栈、分层结构与已实现模块规格 |
| [`PROCESS.md`](PROCESS.md) | 已实现能力基线、待办事项与变更记录 |
| [`SECURITY.md`](SECURITY.md) | 凭据隔离、本地鉴权与泄漏处置 |
| [`agent/reply-rules.md`](agent/reply-rules.md) | 运行期加载的客服回复底线规则 |
| [`docs/architecture.md`](docs/architecture.md) | 运行结构、消息主链路与模块职责 |
| [`docs/api-contracts.md`](docs/api-contracts.md) | FastAPI 全部已实现接口索引与错误码约定（以 `/docs` 为准） |
| [`docs/configuration.md`](docs/configuration.md) | 环境变量分组与密钥存储流向（以 `service/config.py` 为准） |
| [`docs/desktop-development.md`](docs/desktop-development.md) | Electron 进程边界、IPC 安全、界面约定与打包说明 |
| [`docs/llm-providers.md`](docs/llm-providers.md) | 多供应商 LLM 接入、角色路由、故障转移与自检脚本 |
| [`docs/xianyu-setup.md`](docs/xianyu-setup.md) | 闲鱼真实通道（`pyxianyu`）Cookie 登录与推送探测 |
| [`docs/qq-bot.md`](docs/qq-bot.md) | QQ 官方 Bot 接入、群指令、通知与自检 |
| [`docs/wecom-bot.md`](docs/wecom-bot.md) | 企业微信智能机器人、URL 回调与群机器人接入 |
| [`docs/mcp-deal-desk.md`](docs/mcp-deal-desk.md) | 议价台账 MCP 服务、店主确认页与安全边界 |
| [`docs/learning.md`](docs/learning.md) | 本地互动流水、每日总结、话术库与客户档案 |
| [`docs/development-plan.md`](docs/development-plan.md) | 开发排序原则与环境踩坑记录 |
| [`docs/wecom-integration-design.md`](docs/wecom-integration-design.md) | （存档）企业微信接入前期技术调研 |
| [`docs/wecom-implementation-plan.md`](docs/wecom-implementation-plan.md) | （存档）企业微信分阶段实施清单 |

## 说明与约定

- **渠道范围**：仅维护闲鱼（`xianyu`）、QQ 官方 Bot（`qq`）、企业微信（`wecom`），不包含个人微信接入代码；防站外引流护栏完整保留。
- **真实通道与数据边界**：`pyxianyu` 为可选依赖且属逆向协议，联调前请用测试小号执行 `scripts/xianyu_probe.py` 校准字段；看板抓取默认关闭并标为 `@experimental`，统计指标均来自本地流水与审计。
- **协作与隐私**：新改动走 `feat/` / `fix/` / `docs/` / `chore/` 分支与 PR，提交信息遵循 Conventional Commits。禁止提交 `.env`、`service/data/`、真实密钥、姓名、邮箱、手机号或微信号，联系人统一写 GitHub handle（`@handle`）。
