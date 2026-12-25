"""Validate rules directory health, Antigravity size budgets, IDs, and CODEOWNERS sync."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from _harness_lib import find_repo_root, load_config, parse_codeowners, parse_frontmatter

REQUIRED_FIELDS = ("id", "status", "severity", "scope", "owner")
VALID_STATUSES = {"candidate", "active", "promoted-to-ci", "deprecated", "template", "proposed", "accepted", "superseded"}
VALID_SEVERITIES = {"P0", "P1", "P2", "P3"}


def is_template_or_index(path: Path) -> bool:
    name = path.name.lower()
    return name == "readme.md" or "-000-" in name


def check_rules(repo_root: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    config = load_config(repo_root)

    budget = config.get("rules_budget", {})
    max_file_bytes = int(budget.get("max_file_bytes", 24000))
    warn_total_bytes = int(budget.get("warn_total_bytes", 60000))
    max_agents_bytes = int(budget.get("max_agents_md_bytes", 4096))

    agents_md = repo_root / "AGENTS.md"
    total_always_on = 0
    if not agents_md.is_file():
        errors.append("缺少根目录 AGENTS.md 总索引。")
    else:
        size = agents_md.stat().st_size
        total_always_on += size
        if size > max_agents_bytes:
            errors.append(f"AGENTS.md 体积 {size} B 超出上限 {max_agents_bytes} B（请把细则下沉到 .agents/rules/ 或 docs/）。")

    rules_dir = repo_root / ".agents" / "rules"
    if not rules_dir.is_dir():
        errors.append("缺少 .agents/rules/ 目录。")
    else:
        for rule_file in sorted(rules_dir.glob("*.md")):
            size = rule_file.stat().st_size
            total_always_on += size
            if size > max_file_bytes:
                errors.append(
                    f"{rule_file.relative_to(repo_root)} 体积 {size} B 超出 Antigravity 单文件上限 {max_file_bytes} B。"
                )

    if total_always_on > warn_total_bytes:
        warnings.append(
            f"常驻规则总计 {total_always_on} B，超过预警线 {warn_total_bytes} B（建议精简或下沉至 CI/Skills）。"
        )

    # Validate frontmatter & global ID uniqueness
    seen_ids: dict[str, Path] = {}
    scan_dirs = [
        (".agents/rules", False),
        ("rules/candidates", True),
        ("docs/pitfalls", False),
        ("docs/adr", False),
    ]
    for rel_dir, must_be_candidate in scan_dirs:
        directory = repo_root / rel_dir
        if not directory.is_dir():
            continue
        for md_file in sorted(directory.glob("*.md")):
            if is_template_or_index(md_file):
                continue
            meta, _ = parse_frontmatter(md_file.read_text(encoding="utf-8"))
            rel_path = md_file.relative_to(repo_root)
            missing = [f for f in REQUIRED_FIELDS if not meta.get(f)]
            if missing:
                errors.append(f"{rel_path}: 缺少必需 frontmatter 字段 {missing}")
                continue
            rule_id = meta["id"]
            if rule_id in seen_ids:
                errors.append(f"规则/文档 ID 重复: '{rule_id}' 同时出现在 {seen_ids[rule_id]} 与 {rel_path}")
            else:
                seen_ids[rule_id] = rel_path
            if meta["status"] not in VALID_STATUSES:
                errors.append(f"{rel_path}: 非法 status='{meta['status']}'")
            if must_be_candidate and meta["status"] != "candidate":
                errors.append(f"{rel_path}: 位于 rules/candidates/ 下但 status='{meta['status']}'（必须为 candidate）")
            if meta["severity"] not in VALID_SEVERITIES:
                errors.append(f"{rel_path}: 非法 severity='{meta['severity']}'")

    # Verify CODEOWNERS consistency with harness.config.json
    codeowners_path = repo_root / ".github" / "CODEOWNERS"
    if not codeowners_path.is_file():
        errors.append("缺少 .github/CODEOWNERS。")
    else:
        co_map = parse_codeowners(codeowners_path)
        for mod_name, mod_cfg in config.get("modules", {}).items():
            expected = sorted({o.lstrip("@") for o in mod_cfg.get("owners", [])})
            if not expected:
                errors.append(f"harness.config.json: 模块 '{mod_name}' 未配置任何 owner。")
                continue
            for raw_pat in mod_cfg.get("paths", []):
                key = raw_pat.replace("/**", "").strip("/")
                actual = co_map.get(key)
                if actual is None:
                    errors.append(f".github/CODEOWNERS 缺少模块 '{mod_name}' 的路径条目 '/{key}/'。")
                elif actual != expected:
                    errors.append(
                        f"CODEOWNERS 与 harness.config.json 不一致（模块 {mod_name} 路径 /{key}/）: "
                        f"CODEOWNERS={actual} vs config={expected}"
                    )

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="检查 Harness 规则目录健康度与 CODEOWNERS 一致性")
    parser.add_argument("--repo-root", type=Path, default=None, help="仓库根目录路径")
    args = parser.parse_args()

    repo_root = find_repo_root(args.repo_root)
    errors, warnings = check_rules(repo_root)

    for warn in warnings:
        print(f"[WARN] {warn}")
    if errors:
        for err in errors:
            print(f"[FAIL] {err}")
        print(f"\n规则检查未通过：{len(errors)} 个错误，{len(warnings)} 个警告。")
        return 1

    print(f"[PASS] 规则目录检查通过（{len(warnings)} 个警告）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
