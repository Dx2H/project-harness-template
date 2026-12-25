---
name: aicr
description: >-
  多 Agent Map-Reduce AI Code Review（AICR）标准流程。当用户要求审查本地改动、
  准备 MR/PR 预检包、或验证代码是否符合 Harness 规则时激活本技能。
---

# 多 Agent AICR 评审与仲裁流程

## 1. 目标与铁律

- **Map（分片只读探索）**：主 Agent 根据变更涉及的模块（`module_a/b/c`）与正交审查视角，并行派出多个只读子 Agent，统一使用 `.aicr/rubric.json` 评分体系各自输出疑点文档。
- **Reduce（主 Agent 仲裁打分）**：主 Agent 拿回全部疑点文档，**必须亲自打开被引用的源码行核验上下文**，剔除幻觉与误报、合并重复项、校准 `Severity × Confidence`，输出最终评审报告。
- **绝不污染源码**：最终评论只写入 `.aicr/reports/<mr-id>.json` / `.md` 或通过 GitHub API 挂载到 PR diff 行下方，**禁止把 review comment 写入业务源码文件**。
- **绝不越权放行**：AICR 只是辅助人类 Owner 做高信噪比终审，不能代替人类点 `Approved`。

## 2. 执行步骤

### 步骤 1：确定变更面与命中模块
运行 `python scripts/arch_guard.py --base origin/main --head HEAD --json`（或 `--staged`）获取变更文件列表与命中的模块集合（如 `["module_a", "module_b"]`）。

### 步骤 2：派发并行只读子 Agent（Map）
按“**每个改动模块至少 1 个视角** + **跨模块架构/维护视角 1 个**”并行派发只读子 Agent，每个子 Agent 的任务提示必须包含：
1. 其负责审查的文件/模块切片（不重叠或按视角正交）。
2. 需对照的规则文件（`.agents/rules/*.md` + 相关 `docs/pitfalls/` + `docs/adr/`）。
3. 评分标准 `.aicr/rubric.json`（禁止自造等级）。
4. 输出格式约束：每条疑点必须包含：
   - `file`（相对仓库根目录的路径）
   - `line_start` / `line_end`（精确行号，1-based）
   - `module`
   - `severity`（`P0` / `P1` / `P2` / `P3`）
   - `confidence`（`0.00` ~ `1.00`）
   - `rule_id`（如 `ARCH-001` / `QUAL-001` / `MAINT-001`，无对应规则填 `GENERAL`）
   - `evidence`（`reproduced` / `static_trace` / `heuristic`）
   - `reason`（触发场景与后果）
   - `suggested_fix`（最小可行修复建议）

> 每个子 Agent 仅返回**疑点清单**，无写文件权限、不直接改动代码、不直接给 PR 下结论。

### 步骤 3：主 Agent 逐条复核与仲裁（Reduce）
对所有子 Agent 汇总的每条疑点依次执行：
1. **核验源码行**：读取 `file` 对应行号前后上下文；若引用失实或假设不成立 → 直接丢弃并记录 `rejected_count`。
2. **去重与合并**：同一根因被多个子 Agent 报出时合并为 1 条，取核实后的精确行号与最准评分。
3. **校准分数**（对照 `.aicr/rubric.json`）：
   - 是否真能阻断运行/破架构/引安全风险？不要把代码风格抬成 `P1`。
   - 有确定复现路径才给 `confidence >= 0.85`；缺乏运行时上下文时诚实降分。
4. **通道分流**：
   - `confidence >= 0.80`（或 `severity == "P0"` 且 `confidence >= 0.70`）→ 放入 **`inline_comments`**（挂在精确代码行下方）。
   - 其余低置信度疑点或跨多文件的宏观建议 → 放入 **`watchlist`**（放总评区，不轰炸代码行）。
5. 写入 `.aicr/reports/<mr-id>.json`（结构符合 `.aicr/comment.schema.json`）。

### 步骤 4：校验并渲染“人类终审包”
```powershell
python scripts/aicr_validate.py `
  --report .aicr/reports/<mr-id>.json `
  --touched-modules module_a,module_b `
  --render-md .aicr/reports/<mr-id>.md `
  --render-github-review .aicr/reports/<mr-id>.github-review.json
```
- 若报告存在 `status == "open"` 且命中的阻断项（默认 `P0` 或 `P1` 且置信度达到阈值），先在本地修复后重新复验，再推送 MR。
- 若属于误报或刻意权衡，需在 `waiver_reason` 写明理由，并标明等待人类 Owner 审批豁免（`approved_by` 最终由 Owner 确认）。

### 步骤 5：沉淀候选规则（自进化触发）
若本轮 AICR 或后续人类打回暴露了**可复发的新坑**，在 `rules/candidates/` 新增 `CAND-XXX-<slug>.md`（`status: candidate`），随后续治理 MR 提交由 Owner 审批。
