"""One-shot local pre-flight verification before pushing a branch or opening an MR."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from _harness_lib import find_repo_root


def run_step(name: str, cmd: list[str], cwd: Path) -> bool:
    print(f"\n=== [{name}] ===", flush=True)
    res = subprocess.run(cmd, cwd=str(cwd), check=False)
    if res.returncode != 0:
        print(f"[FAIL] {name} 退出码 {res.returncode}", flush=True)
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="推送前一键本地预检（规则 + 架构 + 测试 + AICR）")
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--aicr-report", type=Path, default=None, help="待校验的 AICR 仲裁报告路径")
    parser.add_argument("--skip-aicr", action="store_true", help="暂未生成 AICR 报告时跳过报告门禁")
    parser.add_argument("--skip-tests", action="store_true", help="跳过单元测试")
    args = parser.parse_args()

    repo_root = find_repo_root(args.repo_root)
    py = sys.executable

    ok = True
    ok = run_step("1. 规则目录自检", [py, "scripts/rules_check.py"], repo_root) and ok

    # Check git repo availability before running diff-based arch_guard
    has_git = (repo_root / ".git").exists()
    if has_git:
        ok = run_step(
            "2. 架构与维护守卫",
            [py, "scripts/arch_guard.py", "--no-strict-labels"],
            repo_root,
        ) and ok
    else:
        print("\n=== [2. 架构与维护守卫] ===\n[SKIP] 当前目录尚未初始化 git，跳过 diff 检查（仍可单独跑 --changed-files）。")

    if not args.skip_tests and (repo_root / "tests").is_dir():
        ok = run_step("3. 单元测试", [py, "-m", "unittest", "discover", "-s", "tests", "-v"], repo_root) and ok

    if not args.skip_aicr and args.aicr_report:
        ok = run_step(
            "4. AICR 报告校验",
            [py, "scripts/aicr_validate.py", "--report", str(args.aicr_report)],
            repo_root,
        ) and ok
    elif not args.skip_aicr:
        print("\n=== [4. AICR 报告校验] ===\n[INFO] 未指定 --aicr-report；正式提 MR 前请按 .agents/skills/aicr/SKILL.md 完成仲裁。")

    print("\n" + ("=" * 48))
    if ok:
        print("[PASS] 本地预检全部通过，可以进入多 Agent AICR / 提交 MR。")
        return 0
    print("[FAIL] 本地预检未通过，请先修复上述问题再推送。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
