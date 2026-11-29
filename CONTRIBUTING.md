# 协作约定

目标很简单：几个人同时改一个仓库，**不互相踩脚、不丢代码、随时能回滚**。
下面都是默认值，觉得不合适就开 Issue 改。

## 1. 分支

```
main            受保护，永远能跑
 └─ feat/xxx    功能
 └─ fix/xxx     修 bug
 └─ docs/xxx    文档
 └─ chore/xxx   杂务
```

- 分支名小写英文 + 连字符：`feat/voice-input`
- 一个分支一件事；合完就删
- 挂太久了先 `git rebase origin/main` 再继续

## 2. 提交信息

```
<type>: <一句话说明>
```

`type` ∈ `feat` `fix` `docs` `refactor` `test` `chore` `perf`。
例：`feat: 接入 SenseVoice 做实时转写`。

## 3. PR

1. `git push -u origin <branch>`，在 GitHub 开 PR（模板会自动出现）
2. 写清：改了什么 / 怎么验证 / 截图或录屏
3. 关联 Issue：正文写 `Closes #12`
4. CI 绿 + 至少 1 个 approve → **Squash and merge**，合并后删分支

## 4. 评审

- 看到就回，实在没空说一句「今天看不了」也行
- 只看三件事：对不对、会不会炸、以后好不好改
- 作者不能 approve 自己的 PR

## 5. 风格

- 跟随仓库根的 `.editorconfig`
- 前端 ESLint + Prettier；后端 ruff / black（技术栈定了再补配置）
- 本地跑过再推，别把 CI 当调试器

## 6. 不要进仓库

- `.env`、API Key、Token、证书私钥
- `node_modules/`、`.venv/`、模型权重、>20MB 的二进制
- 大文件放网盘/对象存储，仓库里只放链接

## 7. 隐私（这个仓库是公开的）

- 不写真人姓名、学校全称、邮箱、手机号、微信号
- 要联系谁，写 **GitHub handle**（`@someone`），点一下就能找到人
- 别人的信息没经本人同意，不进仓库、不进 Issue、不进 PR 描述
- 已经有了的个人信息，发现就删，不用讨论

## 8. 节奏

不预设周会、不预设排期。有事在 Issue 里说，需要同步就临时约。
