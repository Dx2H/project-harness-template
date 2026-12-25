"""Initialize Git pre-push hook and verify local environment for a Harness workspace."""

from __future__ import annotations

import argparse
import os
import stat
import subprocess
import sys
from pathlib import Path

from _harness_lib import find_repo_root, load_config


def main() -> int:
    parser = argparse.ArgumentParser(description="安装 Harness 本地 Git hook 并检查环境")
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--install-hooks", action="store_true", help="设置 core.hooksPath 为 .githooks")
    args = parser.parse_args()

    repo_root = find_repo_root(args.repo_root)
    config = load_config(repo_root)
    print(f"项目模板: {config.get('project_name')} (GitHub Owner: @{config.get('github_owner')})")
    print(f"当前审批模式: {config.get('owner_policy', {}).get('mode')}")

    hook = repo_root / ".githooks" / "pre-push"
    if args.install_hooks:
        if not (repo_root / ".git").exists():
            print("[WARN] 当前目录尚未执行 git init，跳过 core.hooksPath 设置。")
            print("       初始化 git 后请重新运行: python scripts/init_project.py --install-hooks")
            return 0
        res = subprocess.run(
            ["git", "config", "core.hooksPath", ".githooks"],
            cwd=str(repo_root),
            check=False,
        )
        if res.returncode != 0:
            print("[FAIL] 设置 git core.hooksPath 失败。")
            return res.returncode
        if hook.is_file() and os.name != "nt":
            mode = hook.stat().st_mode
            hook.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        print("[PASS] 已启用 .githooks/pre-push 本地预检钩子。")
    else:
        print("提示：运行 `python scripts/init_project.py --install-hooks` 可启用推送前自动预检。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
