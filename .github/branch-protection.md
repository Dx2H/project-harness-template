# GitHub 分支保护与“必须有人 Approve”配置手册

GitHub 仓库创建后，进入 **Settings → Rules → Rulesets**（或 **Settings → Branches**）对 `main` 分支启用以下保护规则，确保代码合并前**一定有 CI 全绿 + 人类 Owner 签字**：

## 1. 必选保护项

- **Require a pull request before merging**：禁止直接向 `main` push。
- **Require status checks to pass before merging**：勾选以下必须通过的 CI 检查：
  - `harness-ci / validate`（规则自检 + 架构守卫 + 单元测试 + AICR 门禁）
  - `owner-matrix / verify-owners`（A/B/C 各模块至少 1 名人类 Owner 放行）
- **Require branches to be up to date before merging**：避免合入过时基准。
- **Require conversation resolution before merging**：所有行级 AICR/人工评论必须处理完成。
- **Dismiss stale pull request approvals when new commits are pushed**：一旦审批后又推了新代码，自动作废旧批准，防止偷梁换柱。
- **Do not allow bypassing the above settings**（团队模式下开启）。

## 2. 关于“单人项目”的 GitHub 实操提醒

> GitHub 原生机制规定：**PR 作者不能给自己开的 PR 点 `Approve`**（会提示 *"You can't approve your own pull request"*）。

因此当前仅 `@Dx2H` 一人时，有两条合法且严谨的路径：

1. **推荐方案（最贴近生产）**：另建一个 AI 专用协作账号 / GitHub App 负责推分支并开 PR；`@Dx2H` 本人作为唯一 Code Owner 登录点击正式 `Approve`（此时即可把 `harness.config.json` 切成 `"team"` 语义，完全开启原生 *Require review from Code Owners*）。
2. **单账号过渡方案（默认 `mode: "solo"`）**：当 PR 由 `@Dx2H` 账号自己提交时，`owner-matrix.yml` 会在校验 **CI 已完成且 commit SHA 匹配最新 HEAD** 的前提下，接受你本人发出的 PR 评论指令 `/approve-as-owner` 作为显式人工签字回执（不会放行任何 AI 评论或其他人评论，且一旦有新 push 必须重新签字）。

## 3. 未来扩编到多人（例如 A=5 / B=3 / C=3）

只需做 3 件事，流水线零重写：
1. 在 `harness.config.json` 中把 `owner_policy.mode` 改为 `"team"`，并更新 `modules.*.owners`。
2. 同步取消 `.github/CODEOWNERS` 底部的分组模板注释并填写真实 GitHub 用户名。
3. 在 GitHub Ruleset 中开启 **Require review from Code Owners**，此时 `owner-matrix.yml` 会强制校验“每一个被修改的模块各自至少有 1 名不同的真实 Owner 提交了正式 `APPROVED` Review”。
