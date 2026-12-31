# 配置与密钥

## 配置流向

桌面版由 Electron 主进程管理配置：普通设置写入 `userData/config.json`，敏感设置经 `safeStorage` 加密；启动 Python 后端时主进程把解密后的敏感值和普通配置作为环境变量注入。后端只读环境变量，不读取桌面端 `config.json`。渲染进程通过带 session token 校验的 preload API 读写设置。

本地 CLI 开发可使用 `service/.env.example` 创建本机 `.env`。`.env` 不得提交，自动化代理不得修改 `.env`。配置具体解析和默认值以 `service/config.py` 为单一事实源；下表用于说明主要配置分组。

## 敏感配置

| 数据 | 桌面保存 | 后端变量 / 用途 |
| --- | --- | --- |
| 闲鱼 Cookie | 系统钥匙串 | 扫码后由主进程提交，后端验证、分片和刷新，仅保存在 Windows 凭据管理器，不写 `.env` 或普通配置 |
| LLM API Key | `safeStorage` | `LLM_API_KEY`（单供应商模式） |
| 多供应商 API Key | `safeStorage`（按 `api_key_env` 分别加密） | 与 `LLM_PROVIDERS_JSON` 中声明的 `api_key_env` 同名环境变量 |
| Embedding API Key | `safeStorage` / 环境变量 | `EMBEDDING_API_KEY`（可选 RAG 向量检索密钥） |
| MCP 鉴权头 | 环境变量 | 由 `MCP_SERVERS_JSON` 中 `auth_header_env` 指向的环境变量读取为 `SecretStr` |
| QQ Bot Secret | `safeStorage` | `QQ_BOT_SECRET` |
| QQ 回调校验令牌 | `safeStorage` / 环境变量 | `QQ_VALIDATION_TOKEN`（`op=13` 地址校验一次性令牌） |
| 企业微信 Bot Secret | `safeStorage` | `WECOM_BOT_SECRET`；仅后端读取，不写审计 |
| 企业微信 URL 回调 Token / EncodingAESKey | `safeStorage` | `WECOM_CALLBACK_TOKEN` / `WECOM_CALLBACK_ENCODING_AES_KEY`；仅后端读取，不写审计 |
| 企业微信群机器人 webhook URL | `safeStorage` | `WECOM_WEBHOOK_URL`；仅后端读取，不写审计 |
| 设置管理密码、找回问题与答案哈希、受信任设备标记、锁定状态 | 主进程 `safeStorage` 加密存储；密码与找回答案只存不可逆哈希 | 不传入后端 |

密钥不得回显，不得写日志、审计、明文 `config.json` 或提交内容。有关设置密码门、IPC token 与渲染进程禁区见[桌面端开发约定](desktop-development.md)。

## 本地 HTTP API 鉴权

后端默认开启本地 HTTP API 鉴权：除 `/healthz`、`/docs`、`/openapi.json`、`/redoc` 与各平台带自身签名的回调入口（`/api/qq/events`、`/api/wecom/events`）外，所有 `/api/*` 请求必须携带 `X-API-Token: <token>` 或 `Authorization: Bearer <token>`，并校验 `Host` / `Origin` 为允许的本机来源。

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `LOCAL_API_AUTH_ENABLED` | `true` | 本地 API token 鉴权开关；仅本机开发/测试可显式设为 `false` |
| `LOCAL_API_TOKEN` | 空 | 本地 API token；桌面端由 Electron 主进程每次启动随机生成并注入，独立启动后端时必须手动设置，开启鉴权但为空时启动失败 |
| `LOCAL_API_ALLOWED_HOSTS` | `127.0.0.1,localhost,::1` | 允许的 `Host` 与 `http(s)` `Origin` 主机名，逗号分隔 |

桌面端打包态由 `app://` 协议代理在后端请求上自动附加 token；开发态（存在 `ELECTRON_RENDERER_URL`）由主进程对后端传入 `LOCAL_API_AUTH_ENABLED=false`。渲染进程始终拿不到 token。

## 主要环境变量

### LLM

| 变量 | 默认 / 说明 |
| --- | --- |
| `LLM_API_KEY` | 单供应商 API 密钥 |
| `LLM_BASE_URL` | OpenAI 兼容 API 地址（默认 `https://api.deepseek.com/v1`） |
| `LLM_MODEL` | 模型名（默认 `deepseek-flash`） |
| `LLM_TIMEOUT_SECONDS` / `LLM_EXTRA_BODY` | 请求超时（默认 `30.0`）与供应商私有请求字段 JSON |
| `LLM_PROVIDERS_JSON`（兼容 `LLM_PROVIDERS`）/ `LLM_PROVIDER` | 多供应商 JSON（含 `priority`、`api_key_env`、`roles`）与启动激活项 |

### 受控 Agent 与扩展能力

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `AGENT_TOOL_CALLING_ENABLED` | `false` | 开启后由 `ControlledToolAgent` + 白名单工具驱动 |
| `AGENT_TOOL_MAX_STEPS` | `4` | Tool-Calling 单轮最大工具步数上限，超限安全转人工 |
| `MAX_REPLY_CHARS` | `200` | 输出护栏单条回复最大字符数 |
| `TRACE_LOG_PATH` | `service/data/traces.jsonl` | AgentTrace 持久化落盘路径（空串自动回退默认值） |
| `MCP_SERVERS_JSON` | 空 | 受控 MCP Server 列表 JSON 数组（留空关闭） |
| `AGENT_PERSONAS_JSON` | 空 | 按 UMO 前缀绑定的场景人设列表 JSON 数组（留空使用内置默认人设） |
| `EMBEDDING_API_KEY` / `EMBEDDING_BASE_URL` / `EMBEDDING_MODEL` | 空 | 可选 OpenAI 兼容 Embedding 服务（留空时 RAG 使用零依赖纯中文 BM25） |
| `VISION_UNDERSTANDING_ENABLED` | `false` | 灰度开关：开启后纯图片入站交由 VLM / Agent 看图决策 |
| `HUMANLIKE_SPLIT_REPLY_ENABLED` | `false` | 灰度开关：开启后按换行拆分为最多 3 段依次发送 |

### 通道与会话

| 变量 | 说明 |
| --- | --- |
| `XIANYU_BACKEND` | `mock`（默认）或 `pyxianyu`。扫码后可以一键切换并重启，真实模式无凭据时等待登录 |
| `SESSION_BACKEND` / `REDIS_URL` | `memory`（默认）或 `redis` 会话存储 |
| `SESSION_HISTORY_LIMIT` | 会话历史滑窗长度（默认 `10`） |
| `QQ_BOT_APPID` / `QQ_BOT_SECRET` / `QQ_TARGET_GROUP_OPENID` | QQ 官方 Bot 凭据与目标群；三项半配置启动失败 |
| `QQ_ADMIN_USER_IDS` / `QQ_ALLOW_ALL_GROUP_MEMBERS` | QQ 指令授权；默认仅允许白名单管理员 |
| `QQ_VALIDATION_TOKEN` / `QQ_WEBHOOK_MAX_SKEW_SECONDS` | QQ webhook `op=13` 校验令牌与时间戳最大偏差（默认 `300` 秒） |
| `QQ_WS_ENABLED` / `QQ_WS_URL` / `QQ_WS_INTENTS` | QQ WebSocket 事件接入 |
| `QQ_NL_*` / `QQ_CHAT_*` | QQ 自然语言指令（默认开）与群答疑（默认关） |
| `WECOM_BOT_ID` / `WECOM_BOT_SECRET` / `WECOM_TARGET_CHAT_ID` | 企业微信智能机器人长连接凭据与目标群；半配置启动失败 |
| `WECOM_ADMIN_USER_IDS` / `WECOM_ALLOW_ALL_GROUP_MEMBERS` | 企业微信指令授权；默认仅允许白名单 |
| `WECOM_WS_ENABLED` / `WECOM_WS_URL` / `WECOM_WS_HEARTBEAT_SECONDS` | 企业微信官方 WebSocket 接入与心跳 |
| `WECOM_CALLBACK_TOKEN` / `WECOM_CALLBACK_ENCODING_AES_KEY` / `WECOM_CALLBACK_RECEIVE_ID` | 企业微信 URL 回调签名与 AES-256-CBC 加解密 |
| `WECOM_WEBHOOK_URL` / `WECOM_NOTIFY_TRANSPORT` | 群机器人 webhook 或智能机器人主动推送 |
| `WECOM_NL_*` / `WECOM_CHAT_*` | 企业微信自然语言指令（默认开）与群答疑（默认关） |
| `REPLY_REPORT_WINDOW_SECONDS` | 跨渠道回复汇报聚合窗口（秒，默认 `60`；`0` = 逐条汇报） |

### 学习、限流与监控

| 变量 | 说明 |
| --- | --- |
| `LEARNING_ENABLED` / `LEARNING_DATA_DIR` | 学习功能开关（默认 `true`）与本地数据目录 |
| `DAILY_SUMMARY_AT` | 每日总结时间（本地 `HH:MM`，默认 `23:30`） |
| `PLAYBOOK_MAX_ENTRIES` / `PLAYBOOK_INJECT_CHARS` | 话术库条数上限（`60`）与注入字数上限（`700`） |
| `AUTO_REPLY_RATE_LIMIT_PER_MINUTE` | 自动回复限速（默认 `0` = 不限制） |
| `HUMANLIKE_TYPING_ENABLED` / `HUMANLIKE_*` | 模拟打字等待时间 |
| `DASHBOARD_ENABLED` / `DASHBOARD_URL` / `DASHBOARD_TIMEOUT_SECONDS` / `DASHBOARD_HEADLESS` | 看板只读抓取（默认关闭，`@experimental`） |
| `XIANYU_COOKIE_TTL_HOURS` | UI 对登录态预计有效期的估算参数（默认 `24` 小时） |
| `ITEMS_DATA_DIR` / `AUDIT_LOG_PATH` / `REPLY_RULES_PATH` | 本地数据与规则文件路径 |

## 本地数据

学习数据默认位于 `service/data/learning/`，商品资料默认位于 `service/data/items/`，Agent 轨迹默认位于 `service/data/traces.jsonl`，审计日志默认位于 `service/data/audit.jsonl`。打包桌面版会把数据放到应用用户数据目录；运行数据已由 `.gitignore` 排除。

各渠道接入操作详见 [QQ Bot 接入](qq-bot.md)、[企业微信 Bot 接入](wecom-bot.md) 与 [闲鱼接入准备](xianyu-setup.md)。
