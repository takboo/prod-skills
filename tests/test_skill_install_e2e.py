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
    "prod-bootstrap",
    "prod-grill",
    "prod-repro",
    "prod-audit",
    "prod-settle",
    "prod-verify",
    "prod-gate",
    "prod-ship",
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
    r"\bprod-t3\b",
    r"\bprod-orca\b",
    r"\bprod-swarm\b",
    r"\bdelegate_task\b",
    r"\borchestrator_capabilities\b",
    r"\bt3_thread_configure\b",
    r"\bORCA_STRUCTURED_SESSION\b",
    r"\bT3CODE_THREAD_ID\b",
    r"\bORCA_CLI_COMMAND\b",
)


class SkillInstallAndHygieneE2ETests(unittest.TestCase):
    def test_clean_single_skill_installs_are_self_contained(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            install_root = Path(td)

            # 1. Standalone prod-gate install -> ext-review --dry-run + delivery-policy
            dg_dst = install_root / ".agents" / "skills" / "prod-gate"
            shutil.copytree(SKILLS_DIR / "prod-gate", dg_dst)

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

            # 2. Standalone prod-grill install -> owns assets/plan-L2.md.tmpl without prod-bootstrap
            gtp_dst = install_root / ".agents" / "skills" / "prod-grill"
            shutil.copytree(SKILLS_DIR / "prod-grill", gtp_dst)
            l2_tmpl = gtp_dst / "assets" / "plan-L2.md.tmpl"
            self.assertTrue(l2_tmpl.is_file())
            l2_text = l2_tmpl.read_text(encoding="utf-8")
            for heading in ("## 1.", "## 2.", "## 3.", "## 4.", "## 5."):
                self.assertIn(heading, l2_text)

            # 3. Standalone prod-bootstrap install -> instantiate assets and run check-docs.mjs
            rb_dst = install_root / ".agents" / "skills" / "prod-bootstrap"
            shutil.copytree(SKILLS_DIR / "prod-bootstrap", rb_dst)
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

    def test_prod_bootstrap_additive_idempotent_agents_md_upgrade(self) -> None:
        start_sentinel = "<!-- prod-skills:default-workflow:start -->"
        end_sentinel = "<!-- prod-skills:default-workflow:end -->"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rb_dst = root / ".agents" / "skills" / "prod-bootstrap"
            shutil.copytree(SKILLS_DIR / "prod-bootstrap", rb_dst)

            tmpl_text = (rb_dst / "assets" / "docs" / "AGENTS.md.tmpl").read_text(encoding="utf-8")
            self.assertEqual(tmpl_text.count(start_sentinel), 1)
            self.assertEqual(tmpl_text.count(end_sentinel), 1)
            start_idx = tmpl_text.index(start_sentinel)
            end_raw_idx = tmpl_text.index(end_sentinel)
            self.assertLess(start_idx, end_raw_idx)
            canonical_block = tmpl_text[start_idx : end_raw_idx + len(end_sentinel)]
            self.assertIn("## Default Autopilot Delivery Routing (`prod-ship`)", canonical_block)
            self.assertIn("natural-language request", canonical_block)
            self.assertIn("default to `prod-ship` (when installed)", canonical_block)
            self.assertIn("diagnosis/localization only", canonical_block)

            downstream = root / "existing-repo"
            (downstream / "src" / "billing").mkdir(parents=True)
            (downstream / "docs").mkdir(parents=True)
            (downstream / "scripts").mkdir(parents=True)
            (downstream / "README.md").write_text("# Billing Service\n", encoding="utf-8")
            (downstream / "src" / "billing" / "README.md").write_text("# Billing Module\n", encoding="utf-8")
            shutil.copyfile(rb_dst / "assets" / "docs" / "docs-workflow.md.tmpl", downstream / "docs" / "workflow.md")
            shutil.copyfile(rb_dst / "assets" / "docs" / "docs-backlog.md.tmpl", downstream / "docs" / "backlog.md")
            (downstream / "docs" / "README.md").write_text(
                "# Index\n\n- [README](../README.md)\n- [Workflow](workflow.md)\n- [Backlog](backlog.md)\n",
                encoding="utf-8",
            )
            shutil.copyfile(rb_dst / "assets" / "gates" / "egm-docs.config.json.tmpl", downstream / "egm-docs.config.json")
            shutil.copyfile(rb_dst / "assets" / "gates" / "check-docs.mjs", downstream / "scripts" / "check-docs.mjs")

            custom_red_lines = (
                "# Agent Working Rules (billing-service)\n\n"
                "1. **Ledger Immutability**: NEVER truncate or rewrite `ledger_entries`.\n"
                "2. **Deploy Freeze**: Never deploy on Fridays without SRE sign-off.\n"
            )
            agents_path = downstream / "AGENTS.md"
            agents_path.write_text(custom_red_lines, encoding="utf-8")

            def apply_additive_upgrade(path: Path) -> None:
                current = path.read_text(encoding="utf-8")
                if start_sentinel in current and end_sentinel in current:
                    return
                path.write_text(current.rstrip("\n") + "\n\n" + canonical_block + "\n", encoding="utf-8")

            apply_additive_upgrade(agents_path)
            upgraded_bytes = agents_path.read_bytes()
            upgraded = upgraded_bytes.decode("utf-8")
            self.assertTrue(upgraded.startswith(custom_red_lines))
            self.assertEqual(upgraded.count(start_sentinel), 1)
            self.assertEqual(upgraded.count(end_sentinel), 1)
            self.assertIn(canonical_block, upgraded)

            apply_additive_upgrade(agents_path)
            self.assertEqual(agents_path.read_bytes(), upgraded_bytes)

            res_docs = subprocess.run(
                ["node", str(downstream / "scripts" / "check-docs.mjs"), str(downstream)],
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
                    str(SKILLS_DIR / "prod-gate" / "scripts" / "ext-review"),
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
        ignored_dirs = (".git", "node_modules", ".venv", "__pycache__")
        for dirpath, dirnames, filenames in os.walk(REPO_ROOT):
            dirnames[:] = [d for d in dirnames if d not in ignored_dirs]
            for filename in filenames:
                if filename == ".git":
                    continue
                path = Path(dirpath) / filename
                if not path.is_file() or path.resolve() == self_path:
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

    def test_optional_harness_adapters_standalone_install_and_hygiene(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            install_root = Path(td)

            # 1. Standalone prod-t3 install & contract hygiene
            t3_dst = install_root / ".agents" / "skills" / "prod-t3"
            shutil.copytree(SKILLS_DIR / "prod-t3", t3_dst)
            t3_skill = t3_dst / "SKILL.md"
            t3_receipt = t3_dst / "references" / "receipt.md"
            self.assertTrue(t3_skill.is_file())
            self.assertTrue(t3_receipt.is_file())

            t3_text = t3_skill.read_text(encoding="utf-8")
            self.assertTrue(t3_text.startswith("---\nname: prod-t3\n"))
            self.assertNotIn("disable-model-invocation: true", t3_text)
            self.assertIn("Reply in the user's language", t3_text)
            for required in (
                "t3_thread_configure({})",
                "T3CODE_THREAD_ID",
                "Missing shell variables MUST NOT",
                "orchestrator_capabilities",
                "features.appOwnedSubagents",
                "delegate_task",
                "ext-review",
                "os_readonly_sandbox",
                "orchestrator_delegate_readonly",
                "references/receipt.md",
            ):
                self.assertIn(required, t3_text)

            t3_receipt_text = t3_receipt.read_text(encoding="utf-8")
            for required in (
                '"review_channel": "orchestrator_delegate"',
                '"isolation_level": "orchestrator_delegate_readonly"',
                "executedModel",
                "user_message",
                "expected_request_sha256",
                "request_sha256",
                "output_sha256",
                "working_tree_unchanged",
                "inspection_evidence",
                "delivery-policy",
                "--min-isolation orchestrator_delegate_readonly",
            ):
                self.assertIn(required, t3_receipt_text)

            # 2. Standalone prod-orca install & contract hygiene
            orca_dst = install_root / ".agents" / "skills" / "prod-orca"
            shutil.copytree(SKILLS_DIR / "prod-orca", orca_dst)
            orca_skill = orca_dst / "SKILL.md"
            orca_receipt = orca_dst / "references" / "receipt.md"
            self.assertTrue(orca_skill.is_file())
            self.assertTrue(orca_receipt.is_file())
            self.assertFalse((orca_dst / "agents" / "openai.yaml").exists())
            self.assertFalse((orca_dst / "agents").exists())

            orca_text = orca_skill.read_text(encoding="utf-8")
            self.assertTrue(orca_text.startswith("---\nname: prod-orca\n"))
            self.assertNotIn("disable-model-invocation: true", orca_text)
            self.assertNotIn("Outside Orca, use only", orca_text)
            self.assertIn("Reply in the user's language", orca_text)
            for required in (
                "ORCA_STRUCTURED_SESSION=1",
                "ORCA_AGENT_SESSION_ID",
                "orcaSessionId",
                "ORCA_TERMINAL_HANDLE",
                "caller: null",
                "ORCA_CLI_COMMAND",
                "ext-review",
                "os_readonly_sandbox",
                "--spec-file",
                "expected_request_sha256",
                "request_sha256",
                "orchestrator_delegate_readonly",
                "references/receipt.md",
            ):
                self.assertIn(required, orca_text)

            orca_receipt_text = orca_receipt.read_text(encoding="utf-8")
            for required in (
                "--spec-file",
                "expected_request_sha256",
                "request_sha256",
                "stored Orca Task spec",
                "orchestrator_delegate_readonly",
                "--min-isolation orchestrator_delegate_readonly",
            ):
                self.assertIn(required, orca_receipt_text)

            # 3. Standalone prod-swarm install & contract hygiene
            swarm_dst = install_root / ".agents" / "skills" / "prod-swarm"
            shutil.copytree(SKILLS_DIR / "prod-swarm", swarm_dst)
            swarm_skill = swarm_dst / "SKILL.md"
            self.assertTrue(swarm_skill.is_file())

            swarm_text = swarm_skill.read_text(encoding="utf-8")
            self.assertTrue(swarm_text.startswith("---\nname: prod-swarm\n"))
            self.assertNotIn("disable-model-invocation: true", swarm_text)
            self.assertNotIn("Antigravity/T3 /swarm", swarm_text)
            self.assertIn("Reply in the user's language", swarm_text)
            for required in (
                "ORCA_STRUCTURED_SESSION=1",
                "T3-owned",
                "/swarm",
                'swarm(action="title"',
                'swarm(action="add"',
                'swarm(action="kill"',
                "swarm_pane",
                "open_board",
                "prod-gate",
                "ext-review",
            ):
                self.assertIn(required, swarm_text)

    def test_prod_gate_scripts_have_executable_bits(self) -> None:
        for script_name in ("ext-review", "delivery-policy"):
            script_path = SKILLS_DIR / "prod-gate" / "scripts" / script_name
            with self.subTest(script=script_name):
                self.assertFalse(script_path.is_symlink(), f"{script_path} must not be a symlink")
                self.assertTrue(script_path.is_file(), f"Missing regular file {script_path}")
                self.assertNotEqual(
                    script_path.stat().st_mode & 0o111,
                    0,
                    f"{script_path} must have executable permission bits",
                )
                self.assertTrue(
                    os.access(script_path, os.X_OK),
                    f"{script_path} must be executable",
                )


if __name__ == "__main__":
    unittest.main()
