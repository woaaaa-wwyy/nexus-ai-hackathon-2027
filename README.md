# Hackbridge × neXus AI Hackathon 2027 · 团队仓库

> 剑桥大学学生黑客松社团 **Hackbridge** 联合 **neXus** 主办的 AI 黑客松。
> 2026.11 线上启动 → 2027.01.22–24 广州半决赛（线下 72 小时）→ 剑桥总决赛。
> 选手平台：<https://app.nexushk.tech> · 官网：<https://nexushk.tech>

这个仓库目前只有一个用途：**把一起干活的地基铺好**。
赛题还没发布，所以这里没有选题、没有技术栈、也没有分工——那些等开题后大家一起定，随时可以改。

## 一、比赛速览

| 项目 | 内容 |
| --- | --- |
| 主办 | Hackbridge（剑桥大学学生黑客松社团）+ neXus |
| 赛道 | 官方线上启动会发布；官网预告的方向：World Model / AI for Science / Safety / Multimodal / AI × Business |
| 组队 | 3–5 人一队，可跨校；报名后在选手平台建队 |
| 赛程 | 2026.11 启动 → 线上提交 → 2027.01.22–24 广州半决赛（约 200 队）→ 剑桥总决赛 |
| 资格 | 大学生赛区：任何高校、任何专业 |

细节整理在 [docs/competition.md](docs/competition.md)。

## 二、先不写死的

| 事项 | 现状 |
| --- | --- |
| 赛道与赛题 | 等官方线上启动会 |
| 选题 | 随手记到 [docs/ideas.md](docs/ideas.md)，开题后再收口 |
| 技术栈 | 跟着选题走，不预设 |
| 谁做什么 | 不预设；Issue 里认领，谁有空谁上 |

## 三、仓库结构

```
.
├── docs/
│   ├── competition.md    赛制、赛道、提交物（已知事实）
│   └── ideas.md          选题草稿本（随便写，开题后整理）
├── src/                  代码放这里
├── scripts/              本地脚本（环境初始化、文档检查）
├── .github/              Issue / PR 模板、CI、CODEOWNERS
├── CONTRIBUTING.md       协作约定（分支、提交、评审）
└── README.md
```

## 四、快速开始

```bash
git clone https://github.com/woaaaa-wwyy/nexus-ai-hackathon-2027.git
cd nexus-ai-hackathon-2027
git checkout -b feat/your-thing      # 不要在 main 上直接改
# 改完
git push -u origin feat/your-thing   # 然后开 PR，等一个人点 approve
```

改文档前可以先本地跑一遍检查：

```bash
bash scripts/ci/check-docs.sh
```

## 五、协作约定

| 事项 | 约定 |
| --- | --- |
| 分支 | `main` 受保护，只能走 PR；分支名 `feat/…` `fix/…` `docs/…` `chore/…` |
| 提交 | [Conventional Commits](https://www.conventionalcommits.org/)：`feat: 支持语音输入` |
| PR | 一件事一个 PR，CI 绿，1 个 approve 就能合；自己不合自己的 PR |
| 评审 | 看到了就回，别让 PR 挂着过夜；说清楚「哪里会出问题」，别只说「我觉得」 |
| 密钥 | 只进 `.env`（已忽略），提交 `.env.example` |
| 隐私 | 公开仓库不写真人姓名 / 邮箱 / 手机号，联系人写 GitHub handle |

完整版见 [CONTRIBUTING.md](CONTRIBUTING.md)。规则觉得别扭就提 Issue 改，别硬扛。

## 六、提交物清单（官方细则出来后校准）

- [ ] 可运行的原型（仓库链接 + 部署地址）
- [ ] 3 分钟 Demo 视频
- [ ] 项目说明 / Pitch 材料
- [ ] 技术说明（架构、数据来源、模型调用、评测结果）

## 七、链接

- 选手平台：<https://app.nexushk.tech>
- 赛事官网：<https://nexushk.tech>
