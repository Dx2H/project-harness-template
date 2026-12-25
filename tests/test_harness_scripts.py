"""Unit tests verifying every Harness guard catches real violations and passes valid changes."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import aicr_validate  # noqa: E402
import arch_guard  # noqa: E402
import owner_matrix_check  # noqa: E402
import rules_check  # noqa: E402
from _harness_lib import load_config, load_rubric, normalize_relpath  # noqa: E402


class HarnessScriptsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config(REPO_ROOT)
        self.rubric = load_rubric(REPO_ROOT)

    def _copy_skeleton(self, dst: Path) -> None:
        for rel in ("AGENTS.md", "harness.config.json", ".agents", ".github", ".aicr", "rules", "docs"):
            src = REPO_ROOT / rel
            target = dst / rel
            if src.is_dir():
                shutil.copytree(src, target)
            elif src.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)

    def test_repo_rules_pass(self) -> None:
        errors, _warnings = rules_check.check_rules(REPO_ROOT)
        self.assertEqual(errors, [])

    def test_normalize_relpath_preserves_dotfiles(self) -> None:
        self.assertEqual(normalize_relpath(".agents/rules/architecture.md"), ".agents/rules/architecture.md")
        self.assertEqual(normalize_relpath("./.github/workflows/ci.yml"), ".github/workflows/ci.yml")
        self.assertEqual(normalize_relpath("./src/module_a/x.py"), "src/module_a/x.py")
        self.assertEqual(normalize_relpath("/src\\module_b\\y.py"), "src/module_b/y.py")

    def test_rules_check_catches_bad_candidate_and_codeowners_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._copy_skeleton(root)
            (root / "rules" / "candidates" / "CAND-001-bad.md").write_text(
                "---\nid: ARCH-001\nstatus: active\nseverity: P1\nscope: arch\nowner: Dx2H\n---\nbody\n",
                encoding="utf-8",
            )
            (root / ".github" / "CODEOWNERS").write_text("* @someone-else\n", encoding="utf-8")
            errors, _ = rules_check.check_rules(root)
            joined = "\n".join(errors)
            self.assertIn("重复", joined)
            self.assertIn("必须为 candidate", joined)
            self.assertIn("缺少模块", joined)

    def test_rules_check_catches_agents_md_bloat(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._copy_skeleton(root)
            (root / "AGENTS.md").write_text("x" * 5000, encoding="utf-8")
            errors, _ = rules_check.check_rules(root)
            self.assertTrue(any("AGENTS.md" in e for e in errors))

    def test_arch_guard_catches_forbidden_absolute_and_relative_imports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._copy_skeleton(root)
            bad_a = root / "src" / "module_a" / "algo.py"
            bad_a.parent.mkdir(parents=True)
            bad_a.write_text(
                "import src.module_b.op\nfrom ..module_c import api\n",
                encoding="utf-8",
            )
            res = arch_guard.run_guard(
                root,
                changed_files=["src/module_a/algo.py"],
                diff_text="+++ b/src/module_a/algo.py\n+TODO quick hack\n",
                labels=set(),
                strict_labels=True,
            )
            self.assertFalse(res["passed"])
            self.assertEqual(res["touched_modules"], ["module_a"])
            self.assertEqual(len(res["violations"]), 2)
            self.assertTrue(any("TODO" in w["message"] for w in res["warnings"]))

    def test_arch_guard_governance_and_dependency_labels(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._copy_skeleton(root)
            res_block = arch_guard.run_guard(
                root,
                changed_files=[".agents/rules/architecture.md", "pyproject.toml"],
                diff_text="",
                labels=set(),
                strict_labels=True,
            )
            self.assertFalse(res_block["passed"])
            self.assertTrue(res_block["governance_touched"])
            self.assertTrue(res_block["dependency_touched"])

            res_ok = arch_guard.run_guard(
                root,
                changed_files=[".agents/rules/architecture.md", "pyproject.toml"],
                diff_text="",
                labels={"governance-change", "dependency-change"},
                strict_labels=True,
            )
            self.assertTrue(res_ok["passed"])

    def _base_aicr_report(self) -> dict:
        return {
            "schema_version": "1.0",
            "mr_id": "mr-001",
            "base_ref": "origin/main",
            "head_ref": "feat/demo",
            "touched_modules": ["module_a", "module_b"],
            "subagent_reports": [
                {"agent_id": "sa-a", "modules": ["module_a"], "perspective": "correctness", "raw_findings_count": 2},
                {"agent_id": "sa-b", "modules": ["module_b"], "perspective": "architecture", "raw_findings_count": 1},
            ],
            "inline_comments": [],
            "watchlist": [],
            "adjudication_summary": {
                "raw_total": 3,
                "accepted_inline": 0,
                "routed_watchlist": 1,
                "rejected_false_positive": 1,
                "merged_duplicates": 1,
            },
            "owner_focus_questions": ["是否需要为兼容别名补充废弃时间表？"],
        }

    def test_aicr_validate_blocks_open_p0_and_low_conf_inline(self) -> None:
        report = self._base_aicr_report()
        report["inline_comments"] = [
            {
                "id": "F-001",
                "file": "src/module_a/algo.py",
                "line_start": 10,
                "line_end": 12,
                "module": "module_a",
                "severity": "P0",
                "confidence": 0.92,
                "rule_id": "ARCH-001",
                "evidence": "static_trace",
                "reason": "反向导入上层模块",
                "suggested_fix": "抽取接口协议到 module_a",
                "status": "open",
                "adjudicated_by": "master",
            },
            {
                "id": "F-002",
                "file": "src/module_b/op.py",
                "line_start": 4,
                "line_end": 4,
                "module": "module_b",
                "severity": "P2",
                "confidence": 0.55,
                "rule_id": "MAINT-001",
                "evidence": "heuristic",
                "reason": "猜测命名略长",
                "suggested_fix": "保持或微调",
                "status": "open",
                "adjudicated_by": "master",
            },
        ]
        errors, _ = aicr_validate.validate_report(report, self.rubric, ["module_a", "module_b", "module_c"])
        joined = "\n".join(errors)
        self.assertIn("module_c", joined)
        self.assertIn("[阻断] F-001", joined)
        self.assertIn("低于行级评论准入阈值", joined)

    def test_aicr_validate_passes_and_renders_outputs(self) -> None:
        report = self._base_aicr_report()
        report["inline_comments"] = [
            {
                "id": "F-001",
                "file": "src/module_a/algo.py",
                "line_start": 10,
                "line_end": 12,
                "module": "module_a",
                "severity": "P1",
                "confidence": 0.88,
                "rule_id": "QUAL-001",
                "evidence": "reproduced",
                "reason": "空输入触发 ZeroDivisionError",
                "suggested_fix": "增加 len == 0 守卫",
                "status": "fixed",
                "adjudicated_by": "master",
            }
        ]
        errors, _ = aicr_validate.validate_report(report, self.rubric, ["module_a", "module_b"])
        self.assertEqual(errors, [])
        md = aicr_validate.render_markdown(report, errors)
        self.assertIn("PASS（可进入人工终审）", md)
        gh_payload = aicr_validate.render_github_review(report)
        self.assertEqual(len(gh_payload["comments"]), 1)
        self.assertEqual(gh_payload["comments"][0]["line"], 12)

    def test_owner_matrix_team_mode_a5_b3_c3(self) -> None:
        team_cfg = json.loads(json.dumps(self.config))
        team_cfg["owner_policy"]["mode"] = "team"
        team_cfg["modules"]["module_a"]["owners"] = ["a1", "a2", "a3", "a4", "a5"]
        team_cfg["modules"]["module_b"]["owners"] = ["b1", "b2", "b3"]
        team_cfg["modules"]["module_c"]["owners"] = ["c1", "c2", "c3"]

        files = ["src/module_a/x.py", "src/module_b/y.py", "src/module_c/z.py"]

        # Missing C approval + self approval ignored
        ok, errs, _ = owner_matrix_check.evaluate_owner_matrix(
            team_cfg,
            files,
            pr_author="a1",
            head_sha="sha-new",
            head_commit_at="2026-12-25T10:00:00Z",
            reviews=[
                {"id": 1, "user": {"login": "a1"}, "state": "APPROVED", "commit_id": "sha-new"},
                {"id": 2, "user": {"login": "b2"}, "state": "APPROVED", "commit_id": "sha-new"},
                {"id": 3, "user": {"login": "c1"}, "state": "APPROVED", "commit_id": "sha-old"},
            ],
            comments=[],
        )
        self.assertFalse(ok)
        self.assertEqual(len(errs), 2)

        # All three modules have 1 valid non-author approval -> PASS
        ok2, errs2, _ = owner_matrix_check.evaluate_owner_matrix(
            team_cfg,
            files,
            pr_author="a1",
            head_sha="sha-new",
            head_commit_at="2026-12-25T10:00:00Z",
            reviews=[
                {"id": 1, "user": {"login": "a3"}, "state": "APPROVED", "commit_id": "sha-new"},
                {"id": 2, "user": {"login": "b1"}, "state": "APPROVED", "commit_id": "sha-new"},
                {"id": 3, "user": {"login": "c2"}, "state": "APPROVED", "commit_id": "sha-new"},
            ],
            comments=[],
        )
        self.assertTrue(ok2, errs2)

        # Owner requests changes -> FAIL
        ok3, errs3, _ = owner_matrix_check.evaluate_owner_matrix(
            team_cfg,
            files,
            pr_author="a1",
            head_sha="sha-new",
            head_commit_at="2026-12-25T10:00:00Z",
            reviews=[
                {"id": 1, "user": {"login": "a3"}, "state": "APPROVED", "commit_id": "sha-new"},
                {"id": 2, "user": {"login": "b1"}, "state": "APPROVED", "commit_id": "sha-new"},
                {"id": 3, "user": {"login": "c2"}, "state": "APPROVED", "commit_id": "sha-new"},
                {"id": 4, "user": {"login": "c3"}, "state": "CHANGES_REQUESTED", "commit_id": "sha-new"},
            ],
            comments=[],
        )
        self.assertFalse(ok3)
        self.assertTrue(any("c3" in e for e in errs3))

    def test_owner_matrix_solo_mode_dx2h(self) -> None:
        files = ["src/module_a/x.py"]
        # Stale /approve-as-owner before head commit -> FAIL
        ok_stale, _, _ = owner_matrix_check.evaluate_owner_matrix(
            self.config,
            files,
            pr_author="Dx2H",
            head_sha="sha-2",
            head_commit_at="2026-12-25T12:00:00Z",
            reviews=[],
            comments=[
                {"user": {"login": "Dx2H"}, "body": "/approve-as-owner", "created_at": "2026-12-25T11:00:00Z"}
            ],
        )
        self.assertFalse(ok_stale)

        # Random user tries to approve -> FAIL
        ok_other, _, _ = owner_matrix_check.evaluate_owner_matrix(
            self.config,
            files,
            pr_author="Dx2H",
            head_sha="sha-2",
            head_commit_at="2026-12-25T12:00:00Z",
            reviews=[],
            comments=[
                {"user": {"login": "not-owner"}, "body": "/approve-as-owner", "created_at": "2026-12-25T12:05:00Z"}
            ],
        )
        self.assertFalse(ok_other)

        # Dx2H fresh command after head commit -> PASS
        ok_fresh, errs_fresh, _ = owner_matrix_check.evaluate_owner_matrix(
            self.config,
            files,
            pr_author="Dx2H",
            head_sha="sha-2",
            head_commit_at="2026-12-25T12:00:00Z",
            reviews=[],
            comments=[
                {"user": {"login": "Dx2H"}, "body": "/approve-as-owner LGTM", "created_at": "2026-12-25T12:05:00Z"}
            ],
        )
        self.assertTrue(ok_fresh, errs_fresh)


if __name__ == "__main__":
    unittest.main()
