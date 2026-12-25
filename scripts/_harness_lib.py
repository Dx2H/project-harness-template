"""Shared pure-stdlib helpers for Dx2H Harness scripts."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any


def find_repo_root(start: Path | None = None) -> Path:
    if start is not None:
        current = start.resolve()
        for candidate in (current, *current.parents):
            if (candidate / "harness.config.json").is_file():
                return candidate
        return current
    cwd = Path.cwd().resolve()
    for candidate in (cwd, *cwd.parents):
        if (candidate / "harness.config.json").is_file():
            return candidate
    script_repo = Path(__file__).resolve().parents[1]
    if (script_repo / "harness.config.json").is_file():
        return script_repo
    return cwd


def load_config(repo_root: Path) -> dict[str, Any]:
    config_path = repo_root / "harness.config.json"
    with config_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_rubric(repo_root: Path) -> dict[str, Any]:
    rubric_path = repo_root / ".aicr" / "rubric.json"
    with rubric_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def normalize_relpath(raw: str) -> str:
    norm = raw.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Convert a POSIX glob supporting `*`, `?`, and `**` into a regex."""
    pat = normalize_relpath(pattern)
    if pat.endswith("/"):
        pat = pat + "**"
    out: list[str] = ["^"]
    i = 0
    n = len(pat)
    while i < n:
        ch = pat[i]
        if ch == "*":
            if i + 1 < n and pat[i + 1] == "*":
                if i + 2 < n and pat[i + 2] == "/":
                    out.append("(?:.*/)?")
                    i += 3
                else:
                    out.append(".*")
                    i += 2
            else:
                out.append("[^/]*")
                i += 1
        elif ch == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(ch))
            i += 1
    out.append("$")
    return re.compile("".join(out))


def matches_any(relpath: str, patterns: list[str]) -> bool:
    norm = normalize_relpath(relpath)
    return any(glob_to_regex(p).match(norm) for p in patterns)


def match_modules(relpath: str, config: dict[str, Any]) -> list[str]:
    norm = normalize_relpath(relpath)
    matched: list[str] = []
    for mod_name, mod_cfg in config.get("modules", {}).items():
        if matches_any(norm, mod_cfg.get("paths", [])):
            matched.append(mod_name)
    return matched


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Parse minimal flat YAML frontmatter delimited by `---` lines."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    meta: dict[str, str] = {}
    end_idx = None
    for idx in range(1, len(lines)):
        line = lines[idx]
        if line.strip() == "---":
            end_idx = idx
            break
        if ":" in line:
            key, val = line.split(":", 1)
            meta[key.strip()] = val.strip().strip('"').strip("'")
    if end_idx is None:
        return {}, text
    return meta, "\n".join(lines[end_idx + 1 :])


def parse_codeowners(codeowners_path: Path) -> dict[str, list[str]]:
    """Return mapping of normalized path prefix -> sorted unique lowercase owner handles."""
    mapping: dict[str, list[str]] = {}
    if not codeowners_path.is_file():
        return mapping
    for raw_line in codeowners_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("["):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        pattern = parts[0].strip("/")
        owners = sorted({p.lstrip("@").strip() for p in parts[1:] if p.startswith("@")})
        mapping[pattern] = owners
    return mapping


def run_git(repo_root: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def get_changed_files_git(
    repo_root: Path,
    base: str | None = None,
    head: str | None = None,
    staged: bool = False,
    allow_missing_base: bool = False,
) -> list[str]:
    if staged:
        res = run_git(repo_root, ["diff", "--cached", "--name-only", "--diff-filter=ACMRD"])
    elif base and head:
        res = run_git(repo_root, ["diff", "--name-only", "--diff-filter=ACMRD", base, head])
        if res.returncode != 0 and allow_missing_base:
            res = run_git(repo_root, ["show", "--pretty=", "--name-only", head])
    else:
        res = run_git(repo_root, ["diff", "--name-only", "--diff-filter=ACMRD", "HEAD"])
    if res.returncode != 0:
        raise RuntimeError(f"git diff failed: {res.stderr.strip()}")
    return [normalize_relpath(line) for line in res.stdout.splitlines() if line.strip()]


def get_unified_diff_git(
    repo_root: Path,
    base: str | None = None,
    head: str | None = None,
    staged: bool = False,
    allow_missing_base: bool = False,
) -> str:
    if staged:
        res = run_git(repo_root, ["diff", "--cached", "-U0"])
    elif base and head:
        res = run_git(repo_root, ["diff", "-U0", base, head])
        if res.returncode != 0 and allow_missing_base:
            res = run_git(repo_root, ["show", "-U0", head])
    else:
        res = run_git(repo_root, ["diff", "-U0", "HEAD"])
    if res.returncode != 0:
        return ""
    return res.stdout


def extract_added_lines_from_diff(diff_text: str) -> list[tuple[str, str]]:
    """Return list of (relpath, added_line_content) excluding diff headers."""
    added: list[tuple[str, str]] = []
    current_file = ""
    for line in diff_text.splitlines():
        if line.startswith("+++ "):
            target = line[4:].strip()
            if target == "/dev/null":
                current_file = ""
            else:
                current_file = normalize_relpath(target[2:] if target.startswith("b/") else target)
        elif line.startswith("+") and not line.startswith("+++"):
            if current_file:
                added.append((current_file, line[1:]))
    return added
