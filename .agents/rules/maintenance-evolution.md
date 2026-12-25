---
id: MAINT-001
status: active
severity: P1
scope: maintenance-evolution
owner: Dx2H
enforced_by: scripts/arch_guard.py+scripts/rules_check.py
---

# 维护纪律与规则自进化防腐（MAINT / EVOL）

## MAINT-001 — 拒绝“莫名其妙的维护”
- **规则**：每次 MR 只做与目标直接相关的改动。禁止混入无关目录的批量格式化、无理由重命名、无 ticket 的 `TODO/FIXME/HACK` 新增，以及未在 MR 中说明原因的依赖清单变更。
- **验证方式**：`scripts/arch_guard.py` 对变更文件数、总增删行数、涉及模块数、新增 `TODO/FIXME/HACK` 及依赖清单修改进行自动检测。

## MAINT-002 — 保留兼容层或删除必须有据
- **规则**：删除已有兼容别名、迁移脚本或历史兜底逻辑前，必须搜索全仓确认零引用并在 MR 说明删除理由（最好关联 ADR）。

## EVOL-001 — 运动员不当裁判（规则目录保护）
- **规则**：`.agents/rules/`、`.agents/skills/`、`AGENTS.md`、`harness.config.json`、`.github/CODEOWNERS`、`.github/workflows/` 与 `scripts/` 均属**治理路径**。任何改动自动触发 `governance-change` 检查，必须单独说明原因并由人类 Owner 审批，禁止混杂在普通功能 PR 里静默放宽标准。

## EVOL-002 — 自进化规则生命周期
- **规则**：所有新规则或踩坑教训先以 `status: candidate` 写入 `rules/candidates/CAND-*.md`，包含触发背景、反例、正例与预期验证方式；经 Owner 审批后才晋升至 `.agents/rules/`（`active`）或 `docs/pitfalls/`。
- **淘汰与下沉**：高频、确定性强的规则优先下沉为 `scripts/arch_guard.py` 校验（状态改为 `promoted-to-ci`）；误报率高或已失效的规则应标记 `deprecated` 并移出常驻规则，守住 `24 KB`/文件与总预算红线。
