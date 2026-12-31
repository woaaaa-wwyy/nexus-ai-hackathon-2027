# API 契约

运行期契约以 FastAPI 应用实际暴露的 `/docs` 和 `/openapi.json` 为准。本页登记当前**已实现**的全部接口；新增或变更接口时，先完成后端实现与 `pytest`，再更新本页，随后同步 `desktop/src/shared/` 类型及前端测试。

**鉴权约定**：除 `/healthz`、`/docs`、`/openapi.json`、`/redoc` 与平台带自身签名的回调（`/api/qq/events`、`/api/wecom/events`）外，所有 `/api/*` 请求必须携带 `X-API-Token` 或 `Authorization: Bearer`，并满足本机 `Host` / `Origin` 约束；桌面端由主进程自动注入。详见[配置与密钥](configuration.md#本地-http-api-鉴权)。

## 议价试算

源码桌面演示仅在 app://demo 独立进程提供 POST /demo/control，action 支持 start、stop、fail、recover，返回 running 和 fault。启动后 GET /api/pricing/lab 探活。复用本地议价路由，通信经子进程标准流，故障开关仅模拟复核服务不可用，不影响拒绝和接管。普通应用不提供控制接口。

### 本地模拟复核接口

这是项目内部约定。由服务端在 [lab_router](../service/deal_routes.py) 注入 [Port](../service/agent/deal_port.py)，默认 [AuthorityCheck](../service/agent/deal_authority.py)，即 LocalCheck 通过后，把同一核价结果交给[授权核心](../service/core/authority_gate.py)判定，两者不一致返回 403。替换示例见 [test_deal_port.py](../service/tests/test_deal_port.py)。此接口仅供本机模拟，不对接真实平台。

- 异步 check(Check) 返回 Receipt。请求含单次 attempt、会话 demo、操作 review 或 approve、完整 Entry 快照（消息、来源、商品、金额与运费、策略、版本和期限）。提取阶段不调用。适配器仅复核，不代替商家点击，禁止外部写操作。需支持异步取消，禁止阻塞事件循环。
- 回执必须原样返回 request。consistent 只表示可以继续本地校验，deny 或快照不符返回 403。异常或复核超时（默认一秒）返回 503。调用方应刷新，不能据此推定已有决定。旧回执不能跨尝试复用。接口没有真实身份认证和签名能力。
- 识别来源由服务端注入 [Reader](../service/agent/deal_model.py)，默认无。View.model 为接入的模型名称，未接入时为 null。Entry.reader 为 rule、model、model_rejected 或 model_unavailable，Entry.quote 为模型识别时的原文依据。模型失败或核对不通过返回 200 和 clarify，不返回错误码。
- 授权核心的动作是 accept_offer，角色 pricing_assistant，规则为 strict_review，审批人 owner。金额传让价总额（标价减预计到手，整数分），上限为标价减最低到手价，不能传成交价。适配层拒绝 NaN 和无穷大，并要求批准的金额、范围与申请逐项一致。
- 最终决定由 SimulatedBoundary 在 SQLite 事务中复核最新版本、状态、金额、时限。过期、接管、撤价、规则变化和重复提交导致冲突 409。拒绝或人工接管无需等待复核。withdrawn 为买家主动撤销，独立于店主 rejected。数据库记录业务事件，未额外保留失败的适配器调用。

实验路由 `/api/pricing/lab` 只在独立演示和桌面 mock 后端提供，使用 [SimulatedBoundary](../service/agent/deal_lab.py)。GET 返回 View，POST 发送带 revision 的 Message、Configure 或 Choice，成功返回最新 View，冲突 409，字段非法 422。应用入口用 SQLite，按事件序号恢复。独立演示限制回环 Host 与写请求 Origin，桌面主应用沿用本地鉴权。

message 仅产生 identified、shipping_question 或 clarify。review 校验后才会产生 pending、blocked 或 clarify。approve、reject 只消费相同版本的 pending。申请不会重置五分钟期限。sample100 和 keyboard 重置示例规则，seller90 插入模拟卖家上句，takeover 停止受理，resume 清空当前条件。历史按新到旧提供最近 20 条，含 source、evidence_seq、expires、policy 与 sequence。不接受客户端自行指定卖家证据或授权状态。

`POST /api/pricing/preview` 受本地鉴权保护。请求体为 `{event, policy}`，字段对应 [Offer、Policy](../service/agent/pricing.py)，金额为整数分。返回 Result，含 decision、reason、net_fen、counter_floor_fen、platform_fee_fen、reply_preview。仅试算，无状态，不执行审批、发送或平台改价。非法输入返回 422。

### 平台服务费

到手价、最低报价和授权判断都由 [decide](../service/agent/pricing.py) 计算。桌面单文件离线版另有一份 TypeScript 实现，两边用同一份 [fee_cases.json](../service/tests/fee_cases.json) 对照。

- `rate_bp` 是费率，单位万分之一，160 即 1.6%，范围 0 到 3000。`cap_fen` 是单笔封顶，null 为不封顶。`fee_fen` 仍是每单固定费用。
- 服务费 = 成交额 × 费率，四舍五入到分，再与封顶取小。费率为 0 时 `platform_fee_fen` 为 null，结果与旧记录一致。
- 最低报价是到手价不低于底线的最小整数分报价。
- 预设来自 [IT之家转载的闲鱼公示](https://www.ithome.com/0/940/559.htm)：普通卖家 0.6%，单笔封顶 60 元。鱼小铺自 2026-04-18 起合计 1.6%，不封顶。成交额含运费和平台补贴，金额四舍五入到分。未找到平台原始页面，以卖家账号实际费率为准。

以下是假设或未处理的情况：

- 买家付运费时，按运费随订单支付且等于 `shipping_fen` 计入成交额。因此费率大于 0 时必须填写运费，否则返回 check_costs。运费到付不经过平台时，服务费会略微高估。
- 1.6% 由 0.6% 和 1% 两项组成。公示没有说明是否分别取整，这里按合计费率取整一次，可能相差 1 分。
- 平台补贴在议价时无法预知，未计入。普通卖家达到高成交量后的额外 1%、拼团等免收情况，需要店主自行调整费率。

### 议价台账与店主确认页

独立进程，不挂载到主应用。MCP 工具与接入方式见[议价台账 MCP 服务](mcp-deal-desk.md)。确认页只监听 `127.0.0.1:18766`，除首页外都要求 `X-Owner-Token`，写请求另校验 `Origin`。金额为整数分。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/state` | 全部议价、店主以往决定、商品规则和有效期 |
| POST | `/api/deals/{thread}/decision` | `{revision, action, note}`，action 为 approve、reject、takeover 或 resume |
| POST | `/api/deals/{thread}/quote` | `{revision, amount, payer}`，记录店主还价，不发送 |
| POST | `/api/items/{item_id}` | `{title, price, minimum, shipping, fee, rate, cap}`，新增商品或修改规则。rate 和 cap 必填，cap 可为 null。新增时可带 stock，已有商品带 stock 返回 422 |
| POST | `/api/items/{item_id}/stock` | `{count, was}`，修改手里的件数，null 为不限制。was 与当前不符返回 409 |
| POST | `/api/deals/{thread}/stock` | `{hold, action}`，action 为 sold 或 released，同一次批准只能处理一次 |
| POST | `/api/lifetime` | `{minutes}`，只接受 5、30、120 |

口令错误 401，来源不符或授权核心拒绝 403，不存在 404，状态已变化或过期 409，字段非法 422，复核不可用 503。

## 1. 健康检查与 LLM

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/healthz` | 健康检查：规则 SHA、会话后端、闲鱼通道、激活供应商、`qq_configured`、`wecom_configured`、`learning_enabled` |
| GET | `/api/llm/providers` | 各供应商状态（`name` / `model` / `active` / `failures` / `last_error` / `roles`） |
| POST | `/api/llm/switch` | 运行时切换当前激活供应商；未知名称返回 404 |
| POST | `/api/llm/test` | 探测指定供应商连通性与延迟；未知名称返回 404 |

## 2. 渠道接入与登录态（闲鱼 / QQ / 企业微信）

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/xianyu/status` | 闲鱼通道状态与登录态（`cookie_configured`、`unb_masked`、`auth_detail`、`saved_at`、`expires_at`、`last_error`） |
| POST | `/api/xianyu/login` | 提交浏览器 Cookie：校验并验证后写入系统钥匙串；真实通道重启消费者，异步注册成功后各自动同步一次。以状态接口的 `connected` 为准 |
| POST | `/api/xianyu/sync-conversations` | 无请求体。最近 20 个会话各最多 20 条，返回 `{"count": 新导入消息数}`。只写会话与学习档案，不触发回复。系统会话、空页、不支持的内容和重复消息不计入新增。失败时审计摘要包含已导入数、阶段及脱敏原因 |
| POST | `/api/xianyu/logout` | 删除系统钥匙串中的闲鱼 Cookie 与元数据；真实通道断开连接 |
| GET | `/api/qq/status` | QQ 配置、白名单、WebSocket 状态（`ws_connected`、`last_ws_event_at`、`last_ws_error`） |
| POST | `/api/qq/events` | QQ webhook 事件入口；支持 `op=13` Ed25519 回调校验（需 `QQ_VALIDATION_TOKEN`）与事件验签，验签失败返回 401 |
| GET | `/api/wecom/status` | 企业微信配置、白名单、长连接/回调与传输状态；不返回 Secret、Token、AES Key 或 webhook URL |
| GET | `/api/wecom/events` | 企业微信 URL 回调校验（Token 签名 + AES-256-CBC 解密 `echostr`）；未配置返回 409，验签/解密失败返回 401 |
| POST | `/api/wecom/events` | 企业微信 URL 回调事件入口（Token 签名 + AES-256-CBC 加解密），复用共享指令派发并返回加密 `stream` 回复 |

## 3. Agent 控制面与扩展能力

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/adapters/schemas` | 返回全部适配器声明的配置 Schema（供桌面端动态渲染表单） |
| GET | `/api/adapters` | 平台实例列表与健康状态（`instance_id`、`channel`、`running`、`healthy`、`detail`） |
| POST | `/api/adapters/{instance_id}/toggle` | 启停指定适配器实例（`enabled: bool`）；未找到 404，未配置 409 |
| GET | `/api/sessions/{umo}/traces` | 按会话 `umo` 查询 Agent 运行轨迹（支持 `limit`） |
| GET | `/api/agent/traces` | 全局最近 Agent Trace 查询（可选 `umo` 过滤与 `limit`） |
| GET | `/api/mcp/tools` | 脱敏只读查询已挂载 MCP Server 状态与白名单工具清单 |
| GET | `/api/personas` | 只读查询已注册的 UMO 场景人设（`persona_id`、`name`、`umo_prefixes`、`has_appendix`） |
| GET | `/api/plugins` | 查询插件列表与启停状态 |
| POST | `/api/plugins/{plugin_id}/toggle` | 热启停指定插件（`enabled: bool`）；未找到返回 404 |
| GET | `/api/scheduler/jobs` | 查询 UMO 定时任务列表与最近运行状态 |
| POST | `/api/scheduler/jobs/{job_id}/toggle` | 热启停指定定时任务（`enabled: bool`）；未找到返回 404 |

## 4. 商品知识库与回复规则

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/items` | 本地商品资料清单 |
| GET | `/api/items/{item_id}` | 商品详情只读；404 表示通道拿不到，命中时自动登记本地商品资料 |
| POST | `/api/items/sync-all` | 无请求体。最多 5 页共 100 个在售商品，保留手工备注、别名和图片。返回 `{"count": 写入快照数}` |
| POST | `/api/items/{item_id}/sync` | 从闲鱼通道拉取商品快照并更新本地资料，保留已有补充文字与图片 |
| GET / PUT | `/api/items/{item_id}/knowledge` | 读取或保存商品补充文字资料与防串货识别别名 |
| POST / GET / DELETE | `/api/items/{item_id}/images[/{image_id}]` | 上传商品图片与发送说明（base64）、预览、删除 |
| POST | `/api/rules/reload` | 重新加载 `agent/reply-rules.md`，返回 `sha256`、`loaded_at` 与 `path` |

## 5. 会话、审计、告警与监控

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/sessions?state=&q=&limit=` | 会话列表；支持状态过滤、关键词搜索与最近消息摘要 |
| GET | `/api/sessions/{buyer_id}` | 单会话详情：状态、暂停原因、昵称、关联商品、最近消息及 `rich_messages` |
| POST | `/api/sessions/{buyer_id}/pause` | 暂停自动回复；409 表示状态冲突 |
| POST | `/api/sessions/{buyer_id}/resume` | 恢复自动回复并返回最近历史；409 表示非 `paused` |
| GET | `/api/audit?limit=&event=&buyer_id=` | 审计查询，按时间倒序；`event` 精确匹配，`buyer_id` 匹配目标或操作者 |
| GET | `/api/alerts?limit=&kind=&include_system=` | 从审计派生捞人、定制、告警与系统记录；默认不含 `system` |
| GET | `/api/monitor/overview?days=` | 运营总览只读聚合：会话分布、趋势、护栏原因、QQ/企微通道指标与冲突拦截、热门商品、客户/话术汇总 |
| GET | `/api/monitor/questions?days=&limit=&item_id=` | 从本地互动流水只读聚合高频问题，并检查规则或商品资料覆盖缺口 |
| GET | `/api/monitor/dashboard` | 看板只读抓取（`@experimental`）；未启用或失败时返回 `ok=false` 与可读原因 |

## 6. 学习、每日总结与客户档案

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/learning/profiles?q=` | 客户档案列表，支持搜索及收货、可删除状态 |
| GET | `/api/learning/profiles/{buyer_id}/record` | 单个客户完整记录：档案、聊天记录、关联商品、订单与图片 |
| POST | `/api/learning/profiles/{buyer_id}/received` | 人工标记「已确认收货」 |
| DELETE | `/api/learning/profiles/{buyer_id}` | 删除客户档案；仅由人工选择触发 |
| GET | `/api/learning/summaries` | 历史每日总结 |
| POST | `/api/learning/summarize` | 立即执行一次每日总结；`day` 仅接受合法 `YYYY-MM-DD`，否则 422 |
| GET | `/api/learning/playbook` | 当前话术库 |

## 7. 开发联调（仅 `mock` 通道）

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| POST | `/api/simulate/inbound` | 直接同步处理一条模拟买家消息；仅 `XIANYU_BACKEND=mock` 时可用（否则 409） |
| POST | `/api/simulate/push` | 将模拟消息入队并走后台 worker；仅 `mock` 通道可用（否则 409） |

两个批量同步接口均需登录真实通道，历史同步还需 WebSocket 就绪。未就绪返回 409，同步失败返回 502，超时返回 504。并发同类请求共享任务，已写入的记录在失败后保留，可幂等重试。

- GET /api/xianyu/status 的 `sync` 包含当前登录期间的 `items` 和 `conversations`，未启动的任务可缺省。状态包含 `state`（waiting / running / ok / partial / error）、已写入的 `count`、单项失败数 `failed`、脱敏提示 `detail` 和结束时间 `finished_at`。登出或换号清空。
- 若只有部分商品或会话失败，两项同步接口仍返回 200，并在 `count` 外返回 `failed`。会话的 count 统计新增消息，failed 统计失败会话。单个会话超时、失效或格式错误会跳过，鉴权失败、限流或断线会终止本轮。

## 契约规则

- `/api/simulate/*` 仅用于开发联调与离线演示，生产 UI 不得依赖。
- 接口新增或变更顺序：后端实现与 `pytest` → 更新本页 → 同步 `desktop/src/shared/` 类型与 `vitest`。
- 错误码约定：`409` 状态冲突、`404` 未知资源或供应商、`401`/`403` 鉴权失败、`422` 参数校验失败；前端统一映射层转换为可读文案。
- 前端类型与运行中 `/docs` 不一致时，以 `/docs` 与 `service/main.py` 为准。
