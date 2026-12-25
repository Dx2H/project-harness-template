---
id: QUAL-001
status: active
severity: P0
scope: quality-safety
owner: Dx2H
enforced_by: aicr+tests
---

# 正确性、边界与安全不变量（QUAL / NUM）

## QUAL-001 — 空输入、越界与异常路径必须显式处理
- **规则**：所有对外函数与核心算子必须明确处理空集合、`None`、零除、越界索引、类型不匹配及硬件/IO 超时；禁止静默吞掉异常（裸 `except:` 或 `except Exception: pass`）。
- **原因**：静默吞错会把上游故障伪装成下游数值错乱，极大增加排障成本。

## QUAL-002 — 改动必须附带可复现验证
- **规则**：修复 bug 必须补充能复现该 bug 的回归测试（改前红、改后绿）；新增核心分支必须至少覆盖正常路径 + 1 个关键边界路径。

## QUAL-003 — 禁止隐式全局状态与不可复现随机性
- **规则**：算法、评估与对比实验必须接受显式 `seed` 或配置对象；禁止在函数内部悄悄修改全局随机状态、全局环境变量或跨调用缓存可变默认值。

## NUM-001 — 数值稳定性与单位/形状一致性（算法与算子项目）
- **规则**：涉及浮点除法的分母须防零或加有物理意义的 `eps`；涉及矩阵/张量/算子 Tiling 须校验 shape、dtype、device 与边界尾块（tail block）；禁止隐式 `float64 -> float32` 降精度未留说明。
- **适用场景**：昇腾 `Ascend C` / `torch_npu` 算子适配、PyTorch/NumPy 算法实现及控制滤波器。

## SEC-001 — 零秘密泄露原则
- **规则**：严禁向仓库提交任何 Token、密码、私钥、真实 Cookie 或带凭证的 URL；示例配置一律使用 `<PLACEHOLDER>` 占位符。
