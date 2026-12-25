# Dx2H Project Harness Template

一套可直接复用于 `@Dx2H` 任意 GitHub 项目的 **Harness 工作空间模板**：把“自进化规则目录 + 多 Agent 分片 AICR + 本地 MR 预检 + 确定性 CI/CD 架构守卫 + 模块 Owner 人工终审”集成为一条可执行流水线。

> 建议在 GitHub 推送为公开或私有仓库（例如 `https://github.com/Dx2H/project-harness-template`），并在 **Settings → General → Template repository** 勾选为模板仓库。之后每开一个新项目（昇腾生态适配、算子开发、算法工程或 `CARE-CBF` 等），点击 **Use this template** 即可一键复用。

## 目录总览

- `AGENTS.md`：给 AI Agent 的极薄常驻总索引（严格控制在 `<4 KB`，避免挤占规则预算）。
- `harness.config.json`：唯一机读配置中心（模块 `A/B/C`、依赖边界矩阵、Owner 名单、AICR 阈值、维护守卫阈值）。
- `.agents/rules/`：正式生效的硬规则（**仅经人类 Owner 审批后可修改**）。
- `.agents/skills/aicr/SKILL.md`：多 Agent Map-Reduce AICR 标准评审技能与仲裁手册。
- `rules/candidates/`：AI 与研发过程沉淀的**候选规则草案区**（尚未生效，等待晋升审批）。
- `docs/adr/`：架构决策记录（Architecture Decision Records，说明“为什么选 A 不选 B”）。
- `docs/pitfalls/`：踩坑账本（记录现象、根因、反例/正例、以及是否已下沉为 CI 规则）。
- `.aicr/`：统一二维评分卡（`rubric.json`）、评审 JSON Schema（`comment.schema.json`）及 MR 报告输出区。
- `scripts/`：纯 Python 标准库（零第三方依赖）编写的确定性检查与校验脚本。
- `.github/`：`CODEOWNERS`、PR 模板、分支保护手册，以及 `harness-ci.yml` / `owner-matrix.yml` 两条工作流。
- `.githooks/pre-push`：本地推送前预检钩子。
- `tests/`：用临时 fixture 仓库验证每一条守卫脚本（正例放行 + 反例精准拦截）。

## 快速启用（本地 & GitHub）

### 1. 本地初始化

```powershell
# 查看环境与校验规则、架构和模板自身（零依赖，需要 Python 3.10+）
python scripts/init_project.py --install-hooks
python scripts/local_preflight.py --skip-aicr
python -m unittest discover -s tests -v
```

### 2. 推送为你的 GitHub 模板仓库（示例）

你在 GitHub 网页端新建空白仓库（如 `Dx2H/project-harness-template`，**不勾选** README / `.gitignore` / License）后执行：

```powershell
cd D:\data-p\github-harness
git init -b main
git config user.name "Dx2H"
git config user.email "17783506987@163.com"
git add .
git commit -m "feat: bootstrap Dx2H harness workspace template"
git remote add origin https://github.com/Dx2H/project-harness-template.git
git push -u origin main
```

### 3. 在 GitHub 开启“必须有人审批”

完整点击步骤及“单人账号无法 Approve 自己 PR”的处理方案，请见 [.github/branch-protection.md](.github/branch-protection.md)。

## 工作流闭环

1. **开发前**：Agent 读取 `AGENTS.md`，按需加载 `.agents/rules/`、相关 `docs/adr/` 与 `docs/pitfalls/`。
2. **本地预检**：运行 `python scripts/local_preflight.py`（检查规则健康、架构边界、测试、维护异常）。
3. **多 Agent AICR（Map-Reduce）**：按 `.agents/skills/aicr/SKILL.md` 派只读子 Agent 分片审查 → 主 Agent 亲自复核行号、去重、按 `Severity × Confidence` 校准打分 → 生成 `.aicr/reports/<mr-id>.{json,md}`（行级评论仅挂载到 diff 层，绝不污染业务源码）。
4. **修复并推送 MR**：清零高置信度 `P0/P1` 后提交 PR/MR，触发 GitHub Actions。
5. **CI/CD 架构守卫**：自动执行 `rules_check.py`、`arch_guard.py`、`aicr_validate.py`、`owner_matrix_check.py` 与测试。
6. **模块 Owner 终审（HITL）**：
   - **当前单人模式（`mode: "solo"`）**：所有模块默认映射到 `@Dx2H`，CI 全绿后仅需你一人审批放行或打回。
   - **未来多人模式（`mode: "team"`）**：例如 `A` 5 人、`B` 3 人、`C` 3 人。改动同时涉及 `A/B/C` 时，三个模块**各自必须至少 1 人** `APPROVED` 才允许合并；只需修改 `harness.config.json` 与 `.github/CODEOWNERS`，流水线无需重写。
7. **自进化沉淀**：每次打回或新踩坑 → 往 `rules/candidates/` 提草案 → 你审批后晋升至 `.agents/rules/` 或下沉为 `scripts/arch_guard.py` 的确定性规则。

## 与已有项目结合

- 本仓库独立存放于 `D:\data-p\github-harness`，不会污染个人主页仓库 `Dx2H/Dx2H`（`D:\data-p\github-profile`）。
- 要把本体系接入具体项目（如昇腾算子库或 `CARE-CBF`）：复制 `.agents/`、`.aicr/`、`.github/`、`.githooks/`、`docs/adr/`、`docs/pitfalls/`、`docs/governance/`、`rules/`、`scripts/`、`AGENTS.md`、`harness.config.json`，然后按实际目录修改 `harness.config.json` 与 `.github/CODEOWNERS` 的模块路径即可。
