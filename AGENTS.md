# AGENTS.md — 仓库常驻总索引

> 本文件保持极简（`<4 KB`），仅放仓库地图与不可违背的底线；细则按需查阅下方引用文件。

## 身份与定位

- 仓库模板维护者：`@Dx2H`（`17783506987@163.com`）
- 当前治理模式：由 `harness.config.json` 的 `owner_policy.mode` 控制（默认 `"solo"`，全部模块归 `@Dx2H` 终审；扩编时切为 `"team"`）。

## 必读规则与按需索引

1. **架构边界与接口契约** → `.agents/rules/architecture.md`（规则前缀 `ARCH-`）
2. **正确性、边界与数值/安全不变量** → `.agents/rules/quality-safety.md`（规则前缀 `QUAL-` / `NUM-`）
3. **维护纪律与规则自进化防腐** → `.agents/rules/maintenance-evolution.md`（规则前缀 `MAINT-` / `EVOL-`）
4. **多 Agent AICR 评审流程与评分卡** → `.agents/skills/aicr/SKILL.md` & `.aicr/rubric.json`
5. **历史决策与踩坑账本** → `docs/adr/`、`docs/pitfalls/`、`docs/governance/self-evolution.md`

## 不可违背的 5 条红线

1. **运动员不当裁判**：AI 不得静默修改 `.agents/rules/`、`AGENTS.md`、`.github/CODEOWNERS`、`.github/workflows/`、`harness.config.json` 或 `scripts/` 来放宽检查。发现新规律只能写入 `rules/candidates/` 提交草案。
2. **禁止自批自合**：无论 `"solo"` 还是 `"team"` 模式，AI 绝不可替人类 Owner 批准或合并 MR。
3. **行级评论不进源码**：AICR 产出的评论写入 `.aicr/reports/` 或 PR Diff Review 层，严禁往业务源码里插入 review 批注。
4. **确定性校验优先**：推 MR 前必须跑通 `python scripts/local_preflight.py`；能写成脚本拦截的硬约束优先提议下沉到 `scripts/arch_guard.py`。
5. **最小改动原则**：只修改当前任务与声明模块内的文件；禁止顺手大规模重排、删改无关兼容层或引入未登记依赖。
