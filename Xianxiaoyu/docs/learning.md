# 学习 / 每日总结 / 客户档案

> 数据只落本地 `service/data/learning/`（`.gitignore` 已忽略），不进仓库、不上传。
> 代码：`service/learning/`；接入点：`service/pipeline.py`、`service/qq/dispatcher.py`、`service/main.py`。

## 1. 它做什么

| 能力 | 说明 |
|---|---|
| 每日总结 | 每天 `DAILY_SUMMARY_AT`（默认 23:30）把当天互动流水交给 LLM，写 `summaries/YYYY-MM-DD.md`；也可手动 `POST /api/learning/summarize` |
| 话术学习 | 从当天互动（自动回复 + 真人回复 + 人工纠错）里提炼「套路化回复」，入库后**直接生效**：生成回复时按关键词挑最多 5 条拼进 system prompt（标注「以商品详情为准」） |
| 客户档案 | 每个买家一份档案（`profiles.json`）：只存业务要点（昵称、消息数、定制次数、真人回复次数、最近几条关键原话），文本先脱敏 |
| 收货标记与删除 | 人工标记「已确认收货」→ 前端展示已过 N 天、`deletable=true`（满 7 天）；**删除由前端人工触发**，不自动清理 |

## 2. 数据文件

```
service/data/learning/            # 不进仓库
├── profiles.json                 # 客户档案（业务要点，已脱敏）
├── playbook.json                 # 话术库
├── journal/2026-12-03.jsonl      # 当日互动流水（买家/自动回复/真人/捞人/定制）
└── summaries/2026-12-03.md       # 每日总结
```

## 3. 每日流程

1. 运行期：`LearningRecorder` 把每次互动写进当日流水 + 更新档案；自动回复/捞人由 `pipeline` 记录，`/reply`、`/note`、`/copysend` 由 QQ 指令派发记录；
2. 到点：`DailySummaryJob` 调 `DailySummarizer.run()`：
   - 读当日流水 + 受影响客户档案 → 拼提示词（只含脱敏文本，最多 200 条流水/8000 字）；
   - LLM 返回严格 JSON：`{"summary": "...", "playbook": [{"trigger","reply"}]}`；
   - 总结写 Markdown；话术**必须过 `check_reply` 护栏**（价格/交期/绝对化/隐私/站外交易一律丢弃）+ 去重 + 上限 60 条；
3. 下次生成回复时，`Playbook.prompt_section()` 按关键词挑相关话术注入；与商品详情/规则冲突时以商品详情为准。

## 4. API（`service/main.py`）

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/learning/profiles` | 客户档案列表（含 `received_at`、`days_since_received`、`deletable`） |
| POST | `/api/learning/profiles/{buyer_id}/received` | 人工标记「已确认收货」 |
| DELETE | `/api/learning/profiles/{buyer_id}` | 删除该客户档案（404 = 不存在；前端人工选择） |
| GET | `/api/learning/summaries?limit=20` | 历史每日总结 |
| POST | `/api/learning/summarize?day=YYYY-MM-DD` | 立即跑一次总结（运维/联调） |
| GET | `/api/learning/playbook` | 当前话术库 |

`/healthz` 增加 `learning_enabled` 字段。

> 这些接口已登记在 [`api-contracts.md`](api-contracts.md)；接口或字段以实际 `/docs` 为准。

## 5. 配置

| 环境变量 | 默认 | 说明 |
|---|---|---|
| `LEARNING_ENABLED` | `true` | 关闭后不启动每日总结任务（档案/话术仍可读写） |
| `LEARNING_DATA_DIR` | `service/data/learning` | 数据目录 |
| `DAILY_SUMMARY_AT` | `23:30` | 本地时间 `HH:MM`；非法值回退 23:30 |
| `PLAYBOOK_MAX_ENTRIES` | `60` | 话术库总条数上限 |
| `PLAYBOOK_INJECT_CHARS` | `700` | 单次注入提示词的字数上限 |

## 6. 隐私与清理约定

- 档案与流水**只存业务要点**并且写入前脱敏（手机号/邮箱/≥11 位数字 → `***`），不存地址、身份证、支付信息；
- 文本截断：流水单条 80 字、档案保留最近 6 条要点、档案总数上限 1024（超出淘汰最久未活跃）；
- 「确认收货 7 天」只用于**提示可删**，删除动作必须由前端/人工触发（`DELETE` 接口）；
- 关闭学习：`LEARNING_ENABLED=false` 仅停定时任务；彻底清空直接删 `service/data/learning/` 目录。

## 买家档案回读

生成回复前和调用 `get_buyer_context` 时，按宿主当前买家 ID 回读最近 5 条要点及 3 条订单摘要，脱敏并限长。它们是历史参考，草稿不代表已成交，不能覆盖回复规则。即使内存会话已清空，本地档案仍可回读。

历史同步把买卖双方消息写入本地聊天与学习记录，同一消息 ID 重复同步不会重复追加。学习开关控制每日总结任务。聊天详情按消息发生时间选取最近记录。较早的历史回填不会覆盖较新的昵称或将新要点挤出档案。实时消息缺少商品 ID 且没有文字匹配或最近商品线索时，只续接会话内唯一的商品。

本地回读不需要外部 MCP 服务。若另行启用记忆工具，需要 `AGENT_TOOL_CALLING_ENABLED=true`，写工具同时列入 `allowed_tools` 和 `write_tools`。宿主为工具声明的顶层 `buyer_id`、`umo` 参数绑定当前值，拒绝冲突值。只接入确实按这些字段隔离数据的服务，其他命名空间约定需单独适配。

## 7. 测试

`service/tests/test_learning.py` 覆盖：档案计数与脱敏、收货天数/删除、话术护栏过滤与去重、关键词选择、JSON 容错、总结写文件、空日不调 LLM、定时秒数、提示词注入、pipeline/dispatcher 记录、API 全流程。
