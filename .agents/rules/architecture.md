---
id: ARCH-001
status: active
severity: P0
scope: architecture
owner: Dx2H
enforced_by: scripts/arch_guard.py
---

# 架构边界与分层契约（ARCH）

> 说明：凡带有 `enforced_by` 的规则，以确定性脚本拦截为准；语义层越界由 AICR 审查把关。

## ARCH-001 — 单向依赖原则
- **规则**：模块依赖必须遵循 `module_c -> module_b -> module_a` 的单向层次；底层核心模块（`module_a`）严禁反向 `import` 上层适配/接口模块（`module_b`、`module_c`）。
- **原因**：防止核心算法与框架/硬件/IO 细节耦合，避免单测无法独立运行及循环依赖。
- **验证方式**：`scripts/arch_guard.py` 通过 Python AST 自动拦截违规 `import`（含相对导入）。

## ARCH-002 — 同层/跨层私有访问禁止
- **规则**：`module_b` 不得依赖 `module_c`；跨模块调用仅允许引用对方公开接口（非 `_` 开头的符号），不得直接访问私有函数、私有属性或内部数据结构。
- **原因**：私有实现随时可能重构，跨层私调会制造隐式破坏性回归。

## ARCH-003 — 公开接口变更须显式说明与兼容
- **规则**：修改已有公共函数签名、返回结构、类构造参数、环境变量名或配置 Schema 时，必须在 MR 描述中标明 `Breaking` 与迁移方案；涉及核心契约变动须新增或更新 `docs/adr/ADR-*.md`。
- **反例**：顺手改了公开函数默认参数或返回值元组顺序，未同步测试与调用方。
- **正例**：保留兼容别名/参数默认值，或同步更新 ADR、全部调用方与回归测试。

## ARCH-004 — 配置单一事实源
- **规则**：模块路径、Owner 名单、依赖矩阵与阈值以 `harness.config.json` 为唯一事实源；`.github/CODEOWNERS` 必须与其保持一致（由 `scripts/rules_check.py` 校验）。
