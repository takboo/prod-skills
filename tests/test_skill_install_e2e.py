import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"
CORE_SKILLS = (
    "repo-bootstrap",
    "grill-to-plan",
    "repro-first-bugfix",
    "blast-radius-audit",
    "egm-settle",
    "verify-by-matrix",
    "delivery-gate",
)
FORBIDDEN_BUSINESS_TERMS = (
    r"\bvm-platform\b",
    r"\bnode-loom\b",
    r"\bpve\b",
    r"\bvmid\b",
    r"\b3310\b",
    r"\b3301\b",
)
FORBIDDEN_HARNESS_TERMS_IN_CORE = (
    r"\bswarm_wait\b",
    r"\bpost_message\b",
    r"\bArtifactDirectory\b",
    r"\bBypassSandbox\b",
)


class SkillInstallAndHygieneE2ETests(unittest.TestCase):
    def test_clean_single_skill_installs_are_self_contained(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            install_root = Path(td)

            # 1. Standalone delivery-gate install -> ext-review --dry-run + delivery-policy
            dg_dst = install_root / ".agents" / "skills" / "delivery-gate"
            shutil.copytree(SKILLS_DIR / "delivery-gate", dg_dst)

            fake_codex = install_root / "fake-codex"
            fake_codex.write_text("#!/usr/bin/python3\n", encoding="utf-8")
            fake_codex.chmod(0o755)

            req = install_root / "req.md"
            req.write_text("Review request.\n", encoding="utf-8")
            work_dir = install_root / "plain-work"
            work_dir.mkdir()

            env = {
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "HOME": str(install_root / "home"),
                "XDG_CACHE_HOME": str(install_root / "xdg"),
                "EXT_REVIEW_CODEX_BIN": str(fake_codex),
            }
            Path(env["HOME"]).mkdir()

            res_dry = subprocess.run(
                [
                    sys.executable, "-I", str(dg_dst / "scripts" / "ext-review"),
                    "run", "--session", "s1", "--cwd", str(work_dir), "--req", str(req), "--dry-run",
                ],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(res_dry.returncode, 0, res_dry.stderr)
            self.assertEqual(json.loads(res_dry.stdout)["status"], "dry_run")

            # 2. Standalone grill-to-plan install -> owns assets/plan-L2.md.tmpl without repo-bootstrap
            gtp_dst = install_root / ".agents" / "skills" / "grill-to-plan"
            shutil.copytree(SKILLS_DIR / "grill-to-plan", gtp_dst)
            l2_tmpl = gtp_dst / "assets" / "plan-L2.md.tmpl"
            self.assertTrue(l2_tmpl.is_file())
            l2_text = l2_tmpl.read_text(encoding="utf-8")
            for heading in ("## 1.", "## 2.", "## 3.", "## 4.", "## 5."):
                self.assertIn(heading, l2_text)

            # 3. Standalone repo-bootstrap install -> instantiate assets and run check-docs.mjs
            rb_dst = install_root / ".agents" / "skills" / "repo-bootstrap"
            shutil.copytree(SKILLS_DIR / "repo-bootstrap", rb_dst)
            target_repo = install_root / "bootstrapped-repo"
            (target_repo / "src" / "app").mkdir(parents=True)
            (target_repo / "docs").mkdir(parents=True)
            (target_repo / "scripts").mkdir(parents=True)
            (target_repo / "README.md").write_text("# App\n", encoding="utf-8")
            (target_repo / "src" / "app" / "README.md").write_text("# App Module\n", encoding="utf-8")
            shutil.copyfile(rb_dst / "assets" / "docs" / "AGENTS.md.tmpl", target_repo / "AGENTS.md")
            shutil.copyfile(rb_dst / "assets" / "docs" / "docs-workflow.md.tmpl", target_repo / "docs" / "workflow.md")
            shutil.copyfile(rb_dst / "assets" / "docs" / "docs-backlog.md.tmpl", target_repo / "docs" / "backlog.md")
            (target_repo / "docs" / "README.md").write_text(
                "# Index\n\n- [README](../README.md)\n- [Workflow](workflow.md)\n- [Backlog](backlog.md)\n",
                encoding="utf-8",
            )
            shutil.copyfile(
                rb_dst / "assets" / "gates" / "egm-docs.config.json.tmpl",
                target_repo / "egm-docs.config.json",
            )
            shutil.copyfile(
                rb_dst / "assets" / "gates" / "check-docs.mjs",
                target_repo / "scripts" / "check-docs.mjs",
            )
            res_docs = subprocess.run(
                ["node", str(target_repo / "scripts" / "check-docs.mjs"), str(target_repo)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(res_docs.returncode, 0, res_docs.stderr)
            self.assertIn("PASS:", res_docs.stdout)

    def test_non_node_non_mise_repo_runs_registered_native_doc_check_and_ext_review(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            py_repo = Path(td) / "py-service"
            (py_repo / "docs").mkdir(parents=True)
            (py_repo / "scripts").mkdir(parents=True)
            (py_repo / "README.md").write_text("# Py Service\n", encoding="utf-8")
            (py_repo / "docs" / "workflow.md").write_text(
                "# Workflow\n\n| Surface | Command |\n|---|---|\n| Docs | `python3 scripts/check_docs.py` |\n",
                encoding="utf-8",
            )
            native_check = py_repo / "scripts" / "check_docs.py"
            native_check.write_text(
                "from pathlib import Path\n"
                "assert (Path(__file__).resolve().parent.parent / 'README.md').read_text().strip()\n"
                "print('PASS: native python doc check')\n",
                encoding="utf-8",
            )
            res_native = subprocess.run(
                [sys.executable, str(native_check)],
                cwd=py_repo,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(res_native.returncode, 0, res_native.stderr)
            self.assertIn("PASS:", res_native.stdout)

            fake_codex = Path(td) / "fake-codex"
            fake_codex.write_text("#!/usr/bin/python3\n", encoding="utf-8")
            fake_codex.chmod(0o755)
            req = Path(td) / "req.md"
            req.write_text("Review py-service.\n", encoding="utf-8")
            res_dry = subprocess.run(
                [
                    sys.executable, "-I",
                    str(SKILLS_DIR / "delivery-gate" / "scripts" / "ext-review"),
                    "run", "--session", "py1", "--cwd", str(py_repo), "--req", str(req), "--dry-run",
                ],
                env={
                    "PATH": "/usr/bin:/bin",
                    "HOME": str(Path(td) / "home"),
                    "XDG_CACHE_HOME": str(Path(td) / "xdg"),
                    "EXT_REVIEW_CODEX_BIN": str(fake_codex),
                },
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(res_dry.returncode, 0, res_dry.stderr)
            self.assertEqual(json.loads(res_dry.stdout)["status"], "dry_run")

    def test_zero_business_hardcoding_and_core_skills_harness_agnostic(self) -> None:
        self_path = Path(__file__).resolve()
        for path in REPO_ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or path.resolve() == self_path:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for pattern in FORBIDDEN_BUSINESS_TERMS:
                self.assertIsNone(
                    re.search(pattern, text, re.IGNORECASE),
                    f"Forbidden business term {pattern!r} leaked into {path.relative_to(REPO_ROOT)}",
                )

        for skill_name in CORE_SKILLS:
            skill_md = SKILLS_DIR / skill_name / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"Missing {skill_md}")
            text = skill_md.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\nname: " + skill_name + "\n"))
            self.assertIn("Reply in the user's language", text)
            for pattern in FORBIDDEN_HARNESS_TERMS_IN_CORE:
                self.assertIsNone(
                    re.search(pattern, text),
                    f"Harness-specific term {pattern!r} leaked into core skill {skill_name}",
                )


if __name__ == "__main__":
    unittest.main()
