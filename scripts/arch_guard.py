"""Deterministic architecture & maintenance guard for Harness CI and local pre-flight."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path
from typing import Any

from _harness_lib import (
    extract_added_lines_from_diff,
    find_repo_root,
    get_changed_files_git,
    get_unified_diff_git,
    load_config,
    match_modules,
    matches_any,
    normalize_relpath,
)

MARKER_REF_RE = re.compile(r"\(#\d+\)|\[(?:ARCH|QUAL|NUM|MAINT|EVOL|SEC|PIT|ADR|CAND)-\d+\]")


def _resolve_relative_import(relpath: str, module_suffix: str | None, level: int, config: dict[str, Any]) -> str | None:
    parts = normalize_relpath(relpath).split("/")[:-1]
    up = max(level - 1, 0)
    if up > len(parts):
        return None
    base_parts = parts[: len(parts) - up] if up > 0 else parts
    if module_suffix:
        base_parts.extend(module_suffix.split("."))
    dotted = ".".join(p for p in base_parts if p)
    return dotted or None


def _target_matches_prefix(target: str, prefix: str) -> bool:
    return target == prefix or target.startswith(prefix + ".")


def _infer_target_modules(dotted: str, config: dict[str, Any]) -> list[str]:
    hits: list[str] = []
    for mod_name, mod_cfg in config.get("modules", {}).items():
        if any(_target_matches_prefix(dotted, p) for p in mod_cfg.get("python_prefixes", [])):
            hits.append(mod_name)
    return hits


def scan_python_imports(
    repo_root: Path,
    relpath: str,
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    file_path = repo_root / relpath
    if not file_path.is_file() or file_path.suffix != ".py":
        return violations
    src_modules = match_modules(relpath, config)
    if not src_modules:
        return violations

    try:
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=relpath)
    except SyntaxError as exc:
        violations.append({
            "rule_id": "QUAL-001",
            "file": relpath,
            "line": exc.lineno or 1,
            "message": f"Python 语法错误: {exc.msg}",
        })
        return violations

    forbidden_pairs = config.get("dependency_policy", {}).get("forbidden_imports", [])
    forbidden_ext = config.get("dependency_policy", {}).get("forbidden_external_imports", {})

    imports: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                resolved = _resolve_relative_import(relpath, node.module, node.level, config)
                if resolved:
                    imports.append((node.lineno, resolved))
                for alias in node.names:
                    if alias.name != "*":
                        resolved_item = _resolve_relative_import(
                            relpath,
                            f"{node.module}.{alias.name}" if node.module else alias.name,
                            node.level,
                            config,
                        )
                        if resolved_item:
                            imports.append((node.lineno, resolved_item))
            elif node.module:
                imports.append((node.lineno, node.module))

    seen_rule_keys: set[tuple[str, int, str, str]] = set()
    for lineno, target in imports:
        target_mods = _infer_target_modules(target, config)
        for src_mod in src_modules:
            for rule in forbidden_pairs:
                to_mod = rule.get("to_module")
                if rule.get("from_module") == src_mod and to_mod in target_mods:
                    rule_id = rule.get("rule_id", "ARCH-001")
                    dkey = (rule_id, lineno, src_mod, str(to_mod))
                    if dkey in seen_rule_keys:
                        continue
                    seen_rule_keys.add(dkey)
                    violations.append({
                        "rule_id": rule_id,
                        "file": relpath,
                        "line": lineno,
                        "message": (
                            f"违规跨层依赖: {src_mod} -> {to_mod} "
                            f"(import '{target}'): {rule.get('reason', '')}"
                        ),
                    })
            for ext_prefix in forbidden_ext.get(src_mod, []):
                if _target_matches_prefix(target, ext_prefix):
                    dkey = ("EXT", lineno, src_mod, str(ext_prefix))
                    if dkey in seen_rule_keys:
                        continue
                    seen_rule_keys.add(dkey)
                    violations.append({
                        "rule_id": "ARCH-001",
                        "file": relpath,
                        "line": lineno,
                        "message": f"模块 '{src_mod}' 禁止引入外部依赖 '{target}'（命中 '{ext_prefix}'）",
                    })
    return violations


def run_guard(
    repo_root: Path,
    changed_files: list[str],
    diff_text: str,
    labels: set[str],
    strict_labels: bool = True,
) -> dict[str, Any]:
    config = load_config(repo_root)
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    gov_patterns = config.get("governance_paths", [])
    dep_patterns = config.get("dependency_manifests", [])
    maint = config.get("maintenance_guard", {})
    exempt = maint.get("exempt_labels", {})

    touched_modules: set[str] = set()
    governance_files: list[str] = []
    dependency_files: list[str] = []

    for rel in changed_files:
        mods = match_modules(rel, config)
        touched_modules.update(mods)
        if matches_any(rel, gov_patterns):
            governance_files.append(rel)
        if matches_any(rel, dep_patterns):
            dependency_files.append(rel)
        if rel.endswith(".py"):
            violations.extend(scan_python_imports(repo_root, rel, config))

    # Deduplicate AST violations
    unique_violations: list[dict[str, Any]] = []
    seen_v: set[tuple[str, str, int, str]] = set()
    for v in violations:
        key = (v["rule_id"], v["file"], int(v["line"]), v["message"])
        if key not in seen_v:
            seen_v.add(key)
            unique_violations.append(v)
    violations = unique_violations

    # Governance tampering check
    gov_label = exempt.get("governance", "governance-change")
    if governance_files and gov_label not in labels:
        msg = f"检测到治理/规则/CI 路径改动（{len(governance_files)} 个文件: {governance_files[:5]}），需打标签 '{gov_label}' 并由人类 Owner 单独审批。"
        if strict_labels:
            violations.append({"rule_id": "EVOL-001", "file": governance_files[0], "line": 1, "message": msg})
        else:
            warnings.append({"rule_id": "EVOL-001", "file": governance_files[0], "line": 1, "message": msg})

    # Dependency manifest check
    dep_label = exempt.get("dependency", "dependency-change")
    if dependency_files and dep_label not in labels:
        msg = f"检测到依赖清单变动（{dependency_files}），请在 MR 打标签 '{dep_label}' 并说明新增/变更依赖原因。"
        if strict_labels:
            violations.append({"rule_id": "MAINT-001", "file": dependency_files[0], "line": 1, "message": msg})
        else:
            warnings.append({"rule_id": "MAINT-001", "file": dependency_files[0], "line": 1, "message": msg})

    # Maintenance churn guard
    large_label = exempt.get("large_refactor", "large-refactor")
    added_lines = extract_added_lines_from_diff(diff_text)
    deleted_count = sum(1 for ln in diff_text.splitlines() if ln.startswith("-") and not ln.startswith("---"))
    total_churn = len(added_lines) + deleted_count

    if large_label not in labels:
        max_files = int(maint.get("max_changed_files_without_label", 18))
        max_lines = int(maint.get("max_changed_lines_without_label", 800))
        max_mods = int(maint.get("max_touched_modules_without_label", 3))
        if len(changed_files) > max_files:
            warnings.append({
                "rule_id": "MAINT-001",
                "file": ".",
                "line": 1,
                "message": f"单次改动文件数 {len(changed_files)} > {max_files}，疑似夹带无关维护（大重构请打标签 '{large_label}'）。",
            })
        if total_churn > max_lines:
            warnings.append({
                "rule_id": "MAINT-001",
                "file": ".",
                "line": 1,
                "message": f"单次改动总行数 {total_churn} > {max_lines}（大重构请打标签 '{large_label}'）。",
            })
        if len(touched_modules) > max_mods:
            warnings.append({
                "rule_id": "MAINT-001",
                "file": ".",
                "line": 1,
                "message": f"同时涉及 {len(touched_modules)} 个模块 > {max_mods}，请确认是否需要拆分 MR。",
            })

    # Added marker check (TODO/FIXME/HACK without ticket or rule ID)
    markers = maint.get("flag_added_markers", ["TODO", "FIXME", "HACK", "XXX"])
    if markers:
        marker_re = re.compile(r"\b(" + "|".join(re.escape(m) for m in markers) + r")\b")
        for fpath, content in added_lines:
            if (
                fpath.endswith(".md")
                or fpath.startswith("docs/")
                or fpath.startswith("tests/")
                or fpath == "harness.config.json"
            ):
                continue
            match = marker_re.search(content)
            if match and not MARKER_REF_RE.search(content):
                warnings.append({
                    "rule_id": "MAINT-001",
                    "file": fpath,
                    "line": 1,
                    "message": f"新增了无关联编号的 '{match.group(1)}' 标记（请补充 (#issue) 或 [RULE-ID]）: {content.strip()[:80]}",
                })

    return {
        "changed_files": changed_files,
        "touched_modules": sorted(touched_modules),
        "governance_touched": bool(governance_files),
        "governance_files": governance_files,
        "dependency_touched": bool(dependency_files),
        "total_churn_lines": total_churn,
        "violations": violations,
        "warnings": warnings,
        "passed": len(violations) == 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="确定性架构边界与异常维护守卫")
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--base", default=None)
    parser.add_argument("--head", default=None)
    parser.add_argument("--staged", action="store_true")
    parser.add_argument("--allow-missing-base", action="store_true")
    parser.add_argument("--labels-json", default="[]", help="PR 标签 JSON 数组")
    parser.add_argument("--changed-files", default=None, help="逗号分隔的变更文件列表（用于本地测试/离线）")
    parser.add_argument("--no-strict-labels", action="store_true", help="本地模式下把缺失标签降级为警告")
    parser.add_argument("--json-out", type=Path, default=None)
    parser.add_argument("--json", action="store_true", help="直接将 JSON 结果输出到 stdout")
    args = parser.parse_args()

    repo_root = find_repo_root(args.repo_root)
    raw_labels = (args.labels_json or "").strip()
    parsed_labels = json.loads(raw_labels) if raw_labels else []
    labels = set(parsed_labels) if isinstance(parsed_labels, list) else set()

    if args.changed_files is not None:
        changed = [normalize_relpath(p) for p in args.changed_files.split(",") if p.strip()]
        diff_text = ""
    elif args.staged or (args.base and args.head):
        changed = get_changed_files_git(repo_root, args.base, args.head, args.staged, args.allow_missing_base)
        diff_text = get_unified_diff_git(repo_root, args.base, args.head, args.staged, args.allow_missing_base)
    else:
        changed = get_changed_files_git(repo_root)
        diff_text = get_unified_diff_git(repo_root)

    report = run_guard(repo_root, changed, diff_text, labels, strict_labels=not args.no_strict_labels)

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"改动文件: {len(report['changed_files'])} · 命中模块: {report['touched_modules']} · 增删行数: {report['total_churn_lines']}")
        for warn in report["warnings"]:
            print(f"[WARN][{warn['rule_id']}] {warn['file']}:{warn['line']} — {warn['message']}")
        for viol in report["violations"]:
            print(f"[FAIL][{viol['rule_id']}] {viol['file']}:{viol['line']} — {viol['message']}")
        if report["passed"]:
            print("[PASS] 架构与维护守卫检查通过。")
        else:
            print(f"[FAIL] 架构与维护守卫拦截了 {len(report['violations'])} 个违规项。")

    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
