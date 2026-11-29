# Hackbridge × neXus AI Hackathon 2027 · 团队仓库

> 剑桥大学学生黑客松社团 **Hackbridge** 联合 **neXus** 主办的 AI 黑客松。
> 2026.11 线上启动 → 2027.01.22–24 广州半决赛（线下 72 小时）→ 剑桥总决赛。
> 选手平台：<https://app.nexushk.tech> · 官网：<https://nexushk.tech>

## 一、比赛速览

| 项目 | 内容 |
| --- | --- |
| 主办 | Hackbridge（剑桥大学学生黑客松社团）+ neXus |
| 赛道 | ① World Model ② AI for Science ③ Safety ④ Multimodal ⑤ AI × Business |
| 组队 | 3–5 人一队，可跨校；报名后在选手平台建队 |
| 赛程 | 2026.11 启动 → 线上初赛提交 → 2027.01.22–24 广州半决赛（200 队）→ 剑桥总决赛 |
| 资格 | 大学生赛区：任何高校、任何专业 |

完整规则、评分维度与提交要求见 **[docs/competition.md](docs/competition.md)**。

## 二、我们做什么

<!-- TODO(周会): 一段话写清楚「我们解决谁的什么问题、用什么方法、凭什么是我们」 -->

- 参赛赛道：`待定`
- 一句话项目描述：`待定`
- 目标用户：`待定`

## 三、团队与分工

| 角色 | 成员 | GitHub | 负责模块 |
| --- | --- | --- | --- |
| 队长 / PM | `待填` | @`待填` | 节奏、提交物、对外沟通 |
| 算法 / 模型 | `待填` | @`待填` | 模型选型、Prompt/训练、评测 |
| 后端 | `待填` | @`待填` | API、数据、部署 |
| 前端 / Demo | `待填` | @`待填` | 界面、演示脚本、视频 |
| 设计 / 研究 | `待填` | @`待填` | 视觉、竞品调研、PPT |

> 详细职责与每周排期见 [docs/team.md](docs/team.md) 与 [docs/roadmap.md](docs/roadmap.md)。

## 四、仓库结构

```
.
├── docs/                  文档：赛制、分工、路线图、选题、架构
│   └── weekly/            周会记录（每周一个 md）
├── src/                   代码主目录
├── scripts/               本地脚本（环境初始化、数据准备、评测）
├── .github/               Issue/PR 模板、CI、CODEOWNERS
├── CONTRIBUTING.md        协作规范（分支、提交、评审）★ 新人先读
└── README.md
```

## 五、快速开始

```bash
git clone <本仓库地址>
cd <repo>
git checkout -b feat/your-task        # 永远不要直接在 main 上改
# ... 开发 ...
git push -u origin feat/your-task     # 然后开 PR，等 1 个 approve
```

环境初始化（技术栈确定后补充）：

```bash
bash scripts/bootstrap.sh
```

## 六、协作流程速查

| 事项 | 约定 |
| --- | --- |
| 分支 | `main` 受保护，只能经 PR 合入；分支名 `feat/…` `fix/…` `docs/…` `chore/…` |
| 提交 | [Conventional Commits](https://www.conventionalcommits.org/)：`feat: 支持语音输入` |
| PR | 单一目的、≤400 行、CI 绿、1 个 approve、关联 Issue |
| 评审 | 24 小时内响应；作者自己不合自己的 PR |
| 敏感信息 | 密钥只进 `.env`（已在 .gitignore），提交 `.env.example` |

完整版见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 七、关键时间线

- [ ] 2026.11 — 报名 + 组队完成（3–5 人）
- [ ] 2026.12 上 — 选题定稿、技术验证跑通
- [ ] 2026.12 下 — MVP 可演示
- [ ] 2027.01.15 — 提交物冻结（代码 / Demo 视频 / PPT）
- [ ] 2027.01.22–24 — 广州半决赛

## 八、提交物清单（按官方要求校准）

- [ ] 可运行的原型（仓库链接 + 部署地址）
- [ ] 3 分钟 Demo 视频
- [ ] 项目说明 / Pitch 材料
- [ ] 技术说明（架构、数据来源、模型调用、评测结果）

## 九、链接

- 选手平台：<https://app.nexushk.tech>
- 赛事官网：<https://nexushk.tech>
