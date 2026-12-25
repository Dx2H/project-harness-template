---
id: CAND-000
status: candidate
severity: P2
scope: architecture
owner: Dx2H
source_mr: example
---

# CAND-000：示例候选规则（可删或替换）

- **来源**：模板示例（演示候选规则必须包含的最小字段）。
- **建议动作**：晋升至 `.agents/rules/quality-safety.md` 或下沉至 CI。

## 反例
```python
try:
    result = risky_op()
except Exception:
    pass
```

## 正例
```python
try:
    result = risky_op()
except SpecificError as exc:
    logger.warning("risky_op failed: %s", exc)
    raise
```
