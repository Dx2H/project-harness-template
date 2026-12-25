# 候选规则暂存区（Candidates）

当 AI 在编码、AICR 评审或人类 Owner 打回时发现**值得沉淀的新规则或踩坑点**，必须先放在本目录下，命名格式 `CAND-XXX-<slug>.md`，且 frontmatter 必须标记：

```yaml
status: candidate
```

- 本目录中的规则**尚未生效**，不会绕过人类审批自动写入 `.agents/rules/`。
- 由人类 Owner 在 MR 中评审决定：**晋升**（移入 `.agents/rules/` 或 `docs/pitfalls/` 并改为 `active`）、**下沉 CI**（改写进 `scripts/arch_guard.py`）或**驳回删除**。
