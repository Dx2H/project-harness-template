## 变更摘要 / Summary
<!-- 用 2-3 句话说明本次 MR 解决什么问题、为什么改。 -->

## 涉及模块 / Touched Modules
- [ ] `module_a`（Core / Algorithm）
- [ ] `module_b`（Adapters / Operators）
- [ ] `module_c`（Interfaces / Pipeline）
- [ ] 治理/规则/CI 目录（需打标签 `governance-change`）
- [ ] 依赖清单变更（需打标签 `dependency-change`）
- [ ] 大规模重构（需打标签 `large-refactor`）

## 本地预检与 AICR 证据
- [ ] 已运行 `python scripts/local_preflight.py` 且本地通过
- [ ] 已完成多 Agent AICR 仲裁，报告路径：`.aicr/reports/<mr-id>.{json,md}`
- [ ] 高置信度 `P0/P1` 疑点已清零（或已在报告中填明豁免理由等待 Owner 批准）
- [ ] 未向业务源码写入任何 review comment

## 规则自进化（如适用）
- [ ] 本次暴露了可复发踩坑/新边界，已在 `rules/candidates/` 新增 `CAND-XXX.md` 草案（未直接擅改 `.agents/rules/`）

## 人类 Owner 终审重点（1–3 条）
<!-- 列出最需要模块 Owner 人工拍板的决策点或风险权衡。 -->
1.
2.
