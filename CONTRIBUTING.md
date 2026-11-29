# 协作规范

目标：4–5 个人同时改一个仓库，**不互相踩脚、不丢代码、随时能回滚**。

## 1. 分支模型

```
main            受保护，永远可运行/可演示
 └─ feat/xxx    功能
 └─ fix/xxx     修 bug
 └─ docs/xxx    文档
 └─ chore/xxx   杂务（依赖、配置、脚本）
```

- 分支名用小写英文+连字符：`feat/voice-input`、`fix/login-500`
- 一个分支只做一件事；做完就合并、删除，不要长期挂着
- 超过 2 天没合的分支，先 `git rebase origin/main` 再继续

## 2. 提交信息

```
<type>: <一句话说明>

可选正文：为什么这么改、有什么副作用
```

`type` ∈ `feat` `fix` `docs` `refactor` `test` `chore` `perf`。
例：`feat: 接入 SenseVoice 做实时转写`。

## 3. PR 流程

1. `git push -u origin <branch>`，在 GitHub 上开 PR（模板会自动出现）
2. PR 标题同提交规范；正文写清：改了什么 / 怎么验证 / 截图或录屏
3. 关联 Issue：正文里写 `Closes #12`
4. CI 必须绿；至少 1 个 approve 才能合
5. 用 **Squash and merge**，合并后删分支

## 4. 评审规则

- 24 小时内给出第一轮反馈（哪怕只是「今天没空，明天看」）
- 评审只看三件事：**对不对、会不会炸、以后好不好改**
- 不要用「我觉得」当理由；用「这里在 X 情况下会 Y」说话
- 作者自己不能 approve 自己的 PR

## 5. 代码风格

- 统一用仓库根的 `.editorconfig`（缩进/换行/编码）
- 前端：ESLint + Prettier；后端：ruff/black（按技术栈落定后补脚本）
- 提交前本地跑一遍测试，别把 CI 当调试器

## 6. 不许进仓库的东西

- `.env`、API Key、Token、证书私钥
- `node_modules/`、`.venv/`、模型权重、>20MB 的二进制
- 大文件放对象存储/网盘，仓库里只放链接

## 7. 周节奏

| 时间 | 动作 |
| --- | --- |
| 周一 | 同步本周目标，拆 Issue，认领 |
| 周三 | 15 分钟站会：卡点先说 |
| 周日 | 合并 + 打 tag + 更新 `docs/weekly/` |
