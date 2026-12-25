"""Verify per-module human owner approval matrix for GitHub PRs and local tests."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from _harness_lib import find_repo_root, load_config, match_modules, matches_any


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    norm = ts.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(norm)
    except ValueError:
        return None


def _latest_review_states(
    reviews: list[dict[str, Any]],
    head_sha: str,
) -> tuple[dict[str, str], set[str]]:
    """Return (latest_state_by_user_lc, stale_approved_users_lc).

    `COMMENTED` does not overwrite an earlier APPROVED / CHANGES_REQUESTED / DISMISSED.
    An `APPROVED` review is valid only when its `commit_id` matches `head_sha`.
    """
    latest: dict[str, tuple[str, str]] = {}
    stale_approved: set[str] = set()
    ordered = sorted(
        reviews,
        key=lambda r: (r.get("submitted_at") or "", int(r.get("id") or 0)),
    )
    for rev in ordered:
        state = str(rev.get("state") or "").upper()
        if state not in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
            continue
        user = str((rev.get("user") or {}).get("login") or "").lower()
        if not user:
            continue
        commit_id = str(rev.get("commit_id") or "")
        latest[user] = (state, commit_id)

    effective: dict[str, str] = {}
    for user, (state, commit_id) in latest.items():
        if state == "APPROVED" and head_sha and commit_id and commit_id != head_sha:
            stale_approved.add(user)
            continue
        effective[user] = state
    return effective, stale_approved


def evaluate_owner_matrix(
    config: dict[str, Any],
    changed_files: list[str],
    pr_author: str,
    head_sha: str,
    head_commit_at: str | None,
    reviews: list[dict[str, Any]],
    comments: list[dict[str, Any]],
) -> tuple[bool, list[str], dict[str, Any]]:
    policy = config.get("owner_policy", {})
    mode = str(policy.get("mode", "solo")).lower()
    solo_owner = str(policy.get("solo_owner") or config.get("github_owner") or "").lower()
    approve_cmd = str(policy.get("solo_approval_command") or "/approve-as-owner").strip().lower()
    min_per_mod = int(policy.get("min_approvals_per_touched_module", 1))
    allow_self_team = bool(policy.get("allow_self_approval_in_team_mode", False))
    author_lc = (pr_author or "").lower()

    touched_mods: set[str] = set()
    gov_touched = False
    gov_patterns = config.get("governance_paths", [])
    for fpath in changed_files:
        touched_mods.update(match_modules(fpath, config))
        if matches_any(fpath, gov_patterns):
            gov_touched = True

    states, stale_approved = _latest_review_states(reviews, head_sha)
    active_changes_requested = {u for u, s in states.items() if s == "CHANGES_REQUESTED"}
    approved_users = {u for u, s in states.items() if s == "APPROVED"}

    errors: list[str] = []
    module_status: dict[str, Any] = {}

    if mode == "solo":
        if not solo_owner:
            return False, ["solo 模式未配置 owner_policy.solo_owner。"], {}
        if solo_owner in active_changes_requested:
            errors.append(f"唯一 Owner @{solo_owner} 当前提交了 CHANGES_REQUESTED，MR 已被打回。")

        head_dt = _parse_iso(head_commit_at)
        solo_cmd_approved = False
        solo_cmd_rejected = False
        for cmt in sorted(comments, key=lambda c: c.get("created_at") or ""):
            user_lc = str((cmt.get("user") or {}).get("login") or "").lower()
            if user_lc != solo_owner:
                continue
            body_first = (str(cmt.get("body") or "").strip().splitlines() or [""])[0].strip().lower()
            cmt_dt = _parse_iso(cmt.get("created_at"))
            if head_dt and cmt_dt and cmt_dt < head_dt:
                continue
            if body_first.startswith(approve_cmd):
                solo_cmd_approved = True
                solo_cmd_rejected = False
            elif body_first.startswith("/reject-as-owner"):
                solo_cmd_rejected = True
                solo_cmd_approved = False

        formal_ok = solo_owner in approved_users
        ok = (formal_ok or (solo_cmd_approved and not solo_cmd_rejected)) and (solo_owner not in active_changes_requested)
        if not ok:
            if solo_owner in stale_approved:
                errors.append(f"@{solo_owner} 的历史审批已过期（有新 commit `{head_sha[:8]}`），请重新审批。")
            elif solo_cmd_rejected:
                errors.append(f"@{solo_owner} 通过评论指令打回了本次 MR。")
            else:
                errors.append(
                    f"solo 模式等待唯一人类 Owner @{solo_owner} 放行"
                    f"（正式 Approve Review，或在最新提交后评论 `{approve_cmd}`）。"
                )
        summary = {
            "mode": "solo",
            "touched_modules": sorted(touched_mods),
            "governance_touched": gov_touched,
            "approved_by": [solo_owner] if ok else [],
            "module_status": {m: ok for m in sorted(touched_mods)},
        }
        return ok and not errors, errors, summary

    # Team mode: every touched module must have >= min_per_mod distinct non-author APPROVED owners
    eligible_approvers = approved_users if allow_self_team else (approved_users - {author_lc})
    modules_cfg = config.get("modules", {})

    if active_changes_requested:
        # Fail if any owner of a touched module (or governance) requested changes
        relevant_owners: set[str] = set()
        for m in touched_mods:
            relevant_owners.update(o.lstrip("@").lower() for o in modules_cfg.get(m, {}).get("owners", []))
        if gov_touched and solo_owner:
            relevant_owners.add(solo_owner)
        blockers = sorted(active_changes_requested & relevant_owners)
        if blockers:
            errors.append(f"以下模块 Owner 当前提交了 CHANGES_REQUESTED，已打回: {blockers}")

    required_groups: dict[str, list[str]] = {}
    for m in sorted(touched_mods):
        required_groups[m] = [o.lstrip("@").lower() for o in modules_cfg.get(m, {}).get("owners", [])]
    if gov_touched:
        gov_owners = [o.lstrip("@").lower() for o in policy.get("governance_owners", [])]
        if not gov_owners and solo_owner:
            gov_owners = [solo_owner]
        if gov_owners:
            required_groups["__governance__"] = gov_owners

    if not required_groups and solo_owner:
        required_groups["__default__"] = [solo_owner]

    for grp, owners in required_groups.items():
        owners_set = set(owners)
        hits = sorted(eligible_approvers & owners_set)
        ok_grp = len(hits) >= min_per_mod
        module_status[grp] = {"owners": owners, "approved_by": hits, "ok": ok_grp}
        if not ok_grp:
            extra = ""
            if author_lc in approved_users and not allow_self_team and author_lc in owners_set:
                extra = "（不允许 PR 作者自审自批）"
            elif stale_approved & owners_set:
                extra = f"（检测到旧 commit 过期批准: {sorted(stale_approved & owners_set)}）"
            errors.append(
                f"模块 '{grp}' 缺少 Owner 审批：需要 >= {min_per_mod} 人，当前有效批准={hits}，"
                f"候选 Owner={owners}{extra}"
            )

    summary = {
        "mode": "team",
        "touched_modules": sorted(touched_mods),
        "governance_touched": gov_touched,
        "approved_users": sorted(eligible_approvers),
        "module_status": module_status,
    }
    return len(errors) == 0, errors, summary


def _gh_get_json(url: str, token: str) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _gh_get_paginated(base_url: str, token: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    page = 1
    while page <= 10:
        sep = "&" if "?" in base_url else "?"
        chunk = _gh_get_json(f"{base_url}{sep}per_page=100&page={page}", token)
        if not isinstance(chunk, list) or not chunk:
            break
        items.extend(chunk)
        if len(chunk) < 100:
            break
        page += 1
    return items


def run_github_live(repo_root: Path) -> int:
    token = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    event_path = os.environ.get("GITHUB_EVENT_PATH", "")
    if not token or not repo or not event_path:
        print("[FAIL] 缺少 GITHUB_TOKEN / GITHUB_REPOSITORY / GITHUB_EVENT_PATH 环境变量。")
        return 1

    event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    pr_number = None
    if "pull_request" in event and event["pull_request"]:
        pr_number = event["pull_request"]["number"]
    elif "issue" in event and event["issue"].get("pull_request"):
        pr_number = event["issue"]["number"]
    if not pr_number:
        print("[SKIP] 当前事件无关联 PR，跳过 Owner 矩阵校验。")
        return 0

    api_base = f"https://api.github.com/repos/{repo}"
    pr = _gh_get_json(f"{api_base}/pulls/{pr_number}", token)
    files = _gh_get_paginated(f"{api_base}/pulls/{pr_number}/files", token)
    reviews = _gh_get_paginated(f"{api_base}/pulls/{pr_number}/reviews", token)
    comments = _gh_get_paginated(f"{api_base}/issues/{pr_number}/comments", token)

    head_sha = str((pr.get("head") or {}).get("sha") or "")
    commit_info = _gh_get_json(f"{api_base}/commits/{head_sha}", token) if head_sha else {}
    head_commit_at = ((commit_info.get("commit") or {}).get("committer") or {}).get("date")
    pr_author = str((pr.get("user") or {}).get("login") or "")
    changed_files = [str(f.get("filename") or "") for f in files if f.get("filename")]

    config = load_config(repo_root)
    passed, errors, summary = evaluate_owner_matrix(
        config, changed_files, pr_author, head_sha, head_commit_at, reviews, comments
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not passed:
        for err in errors:
            print(f"[FAIL] {err}")
        return 1
    print("[PASS] 所有命中模块均已取得规定数量的人类 Owner 审批。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="校验各涉及模块的人类 Owner 审批矩阵")
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--github-live", action="store_true", help="在 GitHub Actions 中通过 REST API 实时拉取")
    parser.add_argument("--fixture", type=Path, default=None, help="离线 JSON 输入文件（用于本地测试/演练）")
    args = parser.parse_args()

    repo_root = find_repo_root(args.repo_root)
    if args.github_live:
        return run_github_live(repo_root)
    if not args.fixture:
        print("请指定 --github-live 或 --fixture <file.json>")
        return 2

    data = json.loads(args.fixture.read_text(encoding="utf-8"))
    config = load_config(repo_root)
    passed, errors, summary = evaluate_owner_matrix(
        config=config,
        changed_files=data.get("changed_files", []),
        pr_author=data.get("pr_author", ""),
        head_sha=data.get("head_sha", ""),
        head_commit_at=data.get("head_commit_at"),
        reviews=data.get("reviews", []),
        comments=data.get("comments", []),
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not passed:
        for err in errors:
            print(f"[FAIL] {err}")
        return 1
    print("[PASS] Owner 审批矩阵校验通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
