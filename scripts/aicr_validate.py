"""Validate Master-adjudicated AICR JSON reports and render human review packs / GitHub PR reviews."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from _harness_lib import find_repo_root, load_rubric

VALID_SEVERITIES = {"P0", "P1", "P2", "P3"}
VALID_EVIDENCE = {"reproduced", "static_trace", "heuristic"}
VALID_STATUS = {"open", "fixed", "waived"}


def validate_report(
    report: dict[str, Any],
    rubric: dict[str, Any],
    required_modules: list[str] | None = None,
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    req_top = (
        "schema_version",
        "mr_id",
        "base_ref",
        "head_ref",
        "touched_modules",
        "subagent_reports",
        "inline_comments",
        "watchlist",
        "adjudication_summary",
        "owner_focus_questions",
    )
    missing = [k for k in req_top if k not in report]
    if missing:
        return [f"AICR 报告缺少顶层字段: {missing}"], warnings

    if report["schema_version"] != "1.0":
        errors.append(f"不支持的 schema_version: {report['schema_version']}")

    covered_mods: set[str] = set()
    for sr in report.get("subagent_reports", []):
        for m in sr.get("modules", []):
            covered_mods.add(m)

    expected_mods = set(required_modules or report.get("touched_modules", []))
    uncovered = sorted(expected_mods - covered_mods)
    if uncovered:
        errors.append(f"以下改动模块缺少子 Agent 分片审查覆盖: {uncovered}")

    sev_cfg = rubric.get("severity_levels", {})
    max_inline = int(rubric.get("limits", {}).get("max_inline_comments_per_mr", 20))
    inline_comments = report.get("inline_comments", [])
    if len(inline_comments) > max_inline:
        errors.append(f"inline_comments 数量 {len(inline_comments)} 超过上限 {max_inline}，请降噪或移入 watchlist。")

    def check_finding(item: dict[str, Any], bucket: str) -> None:
        fid = item.get("id", "<missing-id>")
        req_f = (
            "id", "file", "line_start", "line_end", "module", "severity",
            "confidence", "rule_id", "evidence", "reason", "suggested_fix",
            "status", "adjudicated_by",
        )
        miss = [k for k in req_f if k not in item]
        if miss:
            errors.append(f"{bucket}[{fid}] 缺少字段: {miss}")
            return
        if item["adjudicated_by"] != "master":
            errors.append(f"{bucket}[{fid}] 必须经主 Agent 仲裁（adjudicated_by='master'）。")
        sev = item["severity"]
        conf = item["confidence"]
        if sev not in VALID_SEVERITIES:
            errors.append(f"{bucket}[{fid}] 非法 severity='{sev}'")
            return
        if not isinstance(conf, (int, float)) or not (0.0 <= float(conf) <= 1.0):
            errors.append(f"{bucket}[{fid}] confidence 必须在 0.0~1.0 之间")
            return
        if item["evidence"] not in VALID_EVIDENCE:
            errors.append(f"{bucket}[{fid}] 非法 evidence='{item['evidence']}'")
        if item["status"] not in VALID_STATUS:
            errors.append(f"{bucket}[{fid}] 非法 status='{item['status']}'")
        if int(item["line_start"]) < 1 or int(item["line_end"]) < int(item["line_start"]):
            errors.append(f"{bucket}[{fid}] 行号区间无效: {item['line_start']}-{item['line_end']}")

        rule = sev_cfg.get(sev, {})
        if bucket == "inline_comments":
            min_inline = float(rule.get("min_confidence_for_inline", 0.8))
            if float(conf) < min_inline:
                errors.append(
                    f"inline_comments[{fid}] ({sev}, conf={conf:.2f}) 低于行级评论准入阈值 {min_inline:.2f}，"
                    "应移至 watchlist 避免噪声。"
                )

        if item["status"] == "waived":
            if not str(item.get("waiver_reason", "")).strip() or not str(item.get("approved_by", "")).strip():
                errors.append(f"{bucket}[{fid}] 标记 waived 时必须同时填写 waiver_reason 与 approved_by。")

        min_block = rule.get("min_confidence_to_block")
        if bucket == "inline_comments" and rule.get("blocking") and min_block is not None:
            if item["status"] == "open" and float(conf) >= float(min_block):
                errors.append(
                    f"[阻断] {fid} ({sev}, conf={conf:.2f}, {item['rule_id']}) 位于 "
                    f"{item['file']}:{item['line_start']} 仍处于 open 状态。"
                )

    for item in inline_comments:
        check_finding(item, "inline_comments")
    for item in report.get("watchlist", []):
        check_finding(item, "watchlist")

    return errors, warnings


def render_markdown(report: dict[str, Any], errors: list[str]) -> str:
    summ = report.get("adjudication_summary", {})
    lines = [
        f"## AICR 评审包 — `{report.get('mr_id', '')}`",
        "",
        f"- **基准/目标**：`{report.get('base_ref', '')}` → `{report.get('head_ref', '')}`",
        f"- **涉及模块**：{', '.join(f'`{m}`' for m in report.get('touched_modules', [])) or '无'}",
        (
            f"- **仲裁统计**：子 Agent 原始疑点 `{summ.get('raw_total', 0)}` → "
            f"行级评论 `{summ.get('accepted_inline', 0)}` · "
            f"观察清单 `{summ.get('routed_watchlist', 0)}` · "
            f"去重合并 `{summ.get('merged_duplicates', 0)}` · "
            f"误报剔除 `{summ.get('rejected_false_positive', 0)}`"
        ),
        f"- **门禁结论**：{'PASS（可进入人工终审）' if not errors else f'FAIL（{len(errors)} 个阻断/校验问题）'}",
        "",
    ]

    if report.get("inline_comments"):
        lines.append("### 行级评论（高置信度，将挂载于 PR diff）")
        lines.append("")
        lines.append("| ID | 位置 | 严重度 | 置信度 | 规则 | 状态 | 原因与修复建议 |")
        lines.append("| :--- | :--- | :---: | :---: | :--- | :---: | :--- |")
        for item in report["inline_comments"]:
            loc = f"`{item['file']}:{item['line_start']}-{item['line_end']}`"
            desc = f"{item['reason']} / 建议：{item['suggested_fix']}".replace("|", "\\|")
            lines.append(
                f"| `{item['id']}` | {loc} | **{item['severity']}** | `{item['confidence']:.2f}` | "
                f"`{item['rule_id']}` | `{item['status']}` | {desc} |"
            )
        lines.append("")

    if report.get("watchlist"):
        lines.append("### 观察清单（低置信度/宏观建议，不刷代码行）")
        lines.append("")
        for item in report["watchlist"]:
            lines.append(
                f"- `{item['id']}` **[{item['severity']} | {item['confidence']:.2f} | {item['rule_id']}]** "
                f"`{item['file']}:{item['line_start']}` — {item['reason']}"
            )
        lines.append("")

    if report.get("owner_focus_questions"):
        lines.append("### 需要人类 Owner 重点拍板的事项")
        lines.append("")
        for idx, q in enumerate(report["owner_focus_questions"], 1):
            lines.append(f"{idx}. {q}")
        lines.append("")

    if errors:
        lines.append("### 校验与阻断明细")
        lines.append("")
        for err in errors:
            lines.append(f"- {err}")
        lines.append("")

    return "\n".join(lines)


def render_github_review(report: dict[str, Any]) -> dict[str, Any]:
    comments = []
    for item in report.get("inline_comments", []):
        body = (
            f"**[{item['severity']} | 置信度 {item['confidence']:.2f} | `{item['rule_id']}` | `{item['evidence']}`]**\n\n"
            f"{item['reason']}\n\n"
            f"**建议修复**：{item['suggested_fix']}\n\n"
            f"<sub>状态：`{item['status']}` · 经主 Agent 仲裁（ID: `{item['id']}`）</sub>"
        )
        comments.append({
            "path": item["file"],
            "line": int(item["line_end"]),
            "side": "RIGHT",
            "body": body,
        })
    return {
        "event": "COMMENT",
        "body": f"Harness AICR 自动挂载（MR `{report.get('mr_id', '')}`）：共 {len(comments)} 条高置信度行级评论。",
        "comments": comments,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 AICR 仲裁报告并生成审阅包/GitHub 行级评论载荷")
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--touched-modules", default=None, help="逗号分隔的改动模块列表")
    parser.add_argument("--render-md", type=Path, default=None)
    parser.add_argument("--render-github-review", type=Path, default=None)
    args = parser.parse_args()

    repo_root = find_repo_root(args.repo_root)
    rubric = load_rubric(repo_root)
    report = json.loads(args.report.read_text(encoding="utf-8"))
    req_mods = None
    if args.touched_modules is not None:
        req_mods = [m.strip() for m in args.touched_modules.split(",") if m.strip()]

    errors, warnings = validate_report(report, rubric, req_mods)

    if args.render_md:
        args.render_md.parent.mkdir(parents=True, exist_ok=True)
        args.render_md.write_text(render_markdown(report, errors), encoding="utf-8")
    if args.render_github_review:
        args.render_github_review.parent.mkdir(parents=True, exist_ok=True)
        args.render_github_review.write_text(
            json.dumps(render_github_review(report), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    for warn in warnings:
        print(f"[WARN] {warn}")
    if errors:
        for err in errors:
            print(f"[FAIL] {err}")
        return 1
    print("[PASS] AICR 仲裁报告校验通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
