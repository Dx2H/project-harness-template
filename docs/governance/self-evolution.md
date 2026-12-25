# 自进化规则目录治理闭环

本项目的规则目录不是静态文档，而是随踩坑、AICR 和人类 Owner 打回持续演化的活体系。为防止**规则腐化、上下文膨胀、AI 自降标准**，必须遵循以下闭环：

## 1. 四阶段生命周期

```text
踩坑 / AICR 高价值发现 / Owner 打回
        │
        ▼
rules/candidates/CAND-XXX.md   (status: candidate, 尚未生效)
        │  [必须通过独立治理 MR + 人类 Owner Approved]
        ▼
.agents/rules/*.md             (status: active, 常驻/按需生效)
        │  [高频、确定性强 -> 写成脚本]
        ▼
scripts/arch_guard.py          (status: promoted-to-ci, 机器硬拦截)
        │  [架构演进失效 / 长期零命中或高误报]
        ▼
deprecated / 归档清理          (移出常驻规则，释放 20k token 预算)
```

## 2. 防腐化三条硬约束

1. **运动员不当裁判**：AI 只能新建 `rules/candidates/CAND-*.md` 提案，**不得**擅自修改 `.agents/rules/`、`AGENTS.md`、`harness.config.json`、`.github/CODEOWNERS`、`.github/workflows/` 或 `scripts/`。
2. **双计数复盘**：每条正式规则关注 `hit_count`（真实拦住问题次数）与 `false_positive_count`（被 Owner 判定误报次数）。连续误报的规则必须降级、收紧触发条件或清理。
3. **规则下沉优先**：凡能用 AST、正则、路径矩阵或单元测试 100% 确定判断的规则，优先下沉到 CI 脚本，让 `.agents/rules/` 始终保持短小锐利（单文件 `<24 KB`、总预算 `<60 KB`）。
