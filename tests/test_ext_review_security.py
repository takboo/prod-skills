from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_REVIEW = REPO_ROOT / "skills" / "delivery-gate" / "scripts" / "ext-review"


def init_git_repo(repo_dir: Path) -> tuple[str, str]:
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, env=env, check=True, capture_output=True)
    (repo_dir / "app.txt").write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.txt"], cwd=repo_dir, env=env, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo_dir, env=env, check=True, capture_output=True)
    base = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo_dir, env=env, check=True, capture_output=True, text=True
    ).stdout.strip()
    (repo_dir / "app.txt").write_text("v2\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.txt"], cwd=repo_dir, env=env, check=True, capture_output=True)
    tree = subprocess.run(
        ["git", "write-tree"], cwd=repo_dir, env=env, check=True, capture_output=True, text=True
    ).stdout.strip()
    return base, tree


def make_fake_codex(bin_path: Path, body: str) -> Path:
    bin_path.write_text(f"#!/usr/bin/python3\n{body}\n", encoding="utf-8")
    bin_path.chmod(0o755)
    return bin_path


class ExtReviewSecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.base, self.tree = init_git_repo(self.repo)
        self.req = self.root / "req.md"
        self.req.write_text("Please review this change.\n", encoding="utf-8")
        self.marker = self.root / "codex_called.marker"
        self.fake_codex = make_fake_codex(
            self.root / "fake-codex",
            f"""
import json, os, sys
from pathlib import Path
Path({str(self.marker)!r}).write_text("called", encoding="utf-8")
args = sys.argv[1:]
out_idx = args.index("-o") + 1
out_path = Path(args[out_idx])
mode = "resume" if "resume" in args else "start"
tid = args[args.index("resume") + 1] if mode == "resume" else "thread-12345678"
verdict = os.environ.get("FAKE_VERDICT", "Verdict: LGTM\\n\\nAll checks passed.\\n")
# Note: clean env strips FAKE_VERDICT, so default to LGTM unless overridden in argv test
out_path.write_text(verdict, encoding="utf-8")
print(json.dumps({{"type": "thread.started", "thread_id": tid}}))
print(json.dumps({{"type": "turn.completed"}}))
""",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def base_env(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(self.root / "home"),
            "XDG_CACHE_HOME": str(self.root / "xdg-cache"),
            "EXT_REVIEW_CODEX_BIN": str(self.fake_codex),
            "GIT_CONFIG_GLOBAL": "/dev/null",
        }
        Path(env["HOME"]).mkdir(exist_ok=True)
        if extra:
            env.update(extra)
        return env

    def run_cli(self, args: list[str], extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-I", str(EXT_REVIEW), *args],
            env=self.base_env(extra_env),
            capture_output=True,
            text=True,
            timeout=15,
        )

    def test_unverified_backends_fail_closed_with_zero_invocation(self) -> None:
        for bad_backend in ("claude", "gemini", "unknown"):
            res = self.run_cli(
                [
                    "run",
                    "--session", "s1",
                    "--cwd", str(self.repo),
                    "--req", str(self.req),
                    "--backend", bad_backend,
                ]
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("not admitted", res.stderr)
            self.assertFalse(self.marker.exists())

    def test_invalid_min_isolation_fails_closed(self) -> None:
        res = self.run_cli(
            [
                "run",
                "--session", "s1",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--min-isolation", "none",
            ]
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("Unsupported --min-isolation", res.stderr)
        self.assertFalse(self.marker.exists())

    def test_dry_run_side_effect_free_and_hardening_flags(self) -> None:
        codex_dir = self.repo / ".codex"
        codex_dir.mkdir()
        (codex_dir / "config.toml").write_text(
            'mcp_servers.dotted_srv.command = "y"\n'
            'mcp_servers."quoted.srv" = { command = "z" }\n\n'
            '[mcp_servers.local_db]\ncommand = "x"\n',
            encoding="utf-8",
        )

        res = self.run_cli(
            [
                "run",
                "--session", "s-dry",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--review-base", self.base,
                "--review-tree", self.tree,
                "--require-verdict",
                "--dry-run",
            ]
        )
        if sys.version_info >= (3, 11):
            self.assertEqual(res.returncode, 0, res.stderr)
            data = json.loads(res.stdout)
            self.assertEqual(data["status"], "dry_run")
            self.assertEqual(data["backend"], "codex")
            self.assertEqual(data["isolation_level"], "os_readonly_sandbox")
            self.assertIn("/.git/ext-review/uid-", data["binding_dir"])
            self.assertFalse(Path(data["binding_dir"]).exists())
            argv = data["argv"]
            self.assertIn("--strict-config", argv)
            self.assertIn("-s", argv)
            self.assertIn("read-only", argv)
            self.assertIn("--ignore-user-config", argv)
            self.assertIn("--ignore-rules", argv)
            self.assertIn("skill_mcp_dependency_install", argv)
            self.assertIn('approval_policy="never"', argv)
            self.assertIn("mcp_servers.local_db.enabled=false", argv)
            self.assertIn("mcp_servers.dotted_srv.enabled=false", argv)
            self.assertIn('mcp_servers."quoted.srv".enabled=false', argv)
            self.assertFalse(self.marker.exists())
        else:
            # Python < 3.11 has no stdlib tomllib: fail closed on any project .codex/config.toml
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("tomllib", res.stderr)
            self.assertFalse(self.marker.exists())

        # Corrupt or unverifiable project .codex/config.toml must fail closed (both Py 3.11+ and Py <3.11)
        (codex_dir / "config.toml").write_text("mcp_servers = [unclosed\n", encoding="utf-8")
        res_bad_toml = self.run_cli(
            [
                "run",
                "--session", "s-dry",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--dry-run",
            ]
        )
        self.assertNotEqual(res_bad_toml.returncode, 0)
        self.assertIn("project Codex config", res_bad_toml.stderr)

    def test_non_git_dir_uses_xdg_cache_state_root(self) -> None:
        non_git = self.root / "plain-dir"
        non_git.mkdir()
        res = self.run_cli(
            [
                "run",
                "--session", "s-nongit",
                "--cwd", str(non_git),
                "--req", str(self.req),
                "--dry-run",
            ]
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertTrue(data["binding_dir"].startswith(str(self.root / "xdg-cache" / "ext-review")))
        self.assertTrue(data["skip_git_repo_check"])

    def test_rejects_symlinks_and_wide_permissions(self) -> None:
        sym_req = self.root / "sym-req.md"
        sym_req.symlink_to(self.req)
        res = self.run_cli(
            ["run", "--session", "s1", "--cwd", str(self.repo), "--req", str(sym_req)]
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("symlink", res.stderr.lower())

        wide_dir = self.root / "wide-state"
        wide_dir.mkdir(mode=0o755)
        wide_dir.chmod(0o755)
        res2 = self.run_cli(
            ["run", "--session", "s1", "--cwd", str(self.repo), "--req", str(self.req)],
            extra_env={"EXT_REVIEW_STATE_DIR": str(wide_dir)},
        )
        self.assertNotEqual(res2.returncode, 0)
        self.assertIn("permissions too wide", res2.stderr)

        sym_state = self.root / "sym-state"
        sym_state.symlink_to(wide_dir)
        res3 = self.run_cli(
            ["run", "--session", "s1", "--cwd", str(self.repo), "--req", str(self.req)],
            extra_env={"EXT_REVIEW_STATE_DIR": str(sym_state)},
        )
        self.assertNotEqual(res3.returncode, 0)
        self.assertIn("symlink", res3.stderr.lower())

    def test_rejects_missing_git_objects_and_half_pair(self) -> None:
        res_half = self.run_cli(
            [
                "run",
                "--session", "s1",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--review-base", self.base,
            ]
        )
        self.assertNotEqual(res_half.returncode, 0)
        self.assertIn("together", res_half.stderr)

        fake_oid = "a" * 40
        res_missing = self.run_cli(
            [
                "run",
                "--session", "s1",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--review-base", self.base,
                "--review-tree", fake_oid,
            ]
        )
        self.assertNotEqual(res_missing.returncode, 0)
        self.assertIn("existing full tree ID", res_missing.stderr)

    def test_run_dedup_resume_and_mutable_doc_no_reuse(self) -> None:
        out_mirror = self.root / "mirror.md"
        res1 = self.run_cli(
            [
                "run",
                "--session", "s-live",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--review-base", self.base,
                "--review-tree", self.tree,
                "--turn-key", "t1",
                "--require-verdict",
                "--out", str(out_mirror),
            ]
        )
        self.assertEqual(res1.returncode, 0, res1.stderr)
        d1 = json.loads(res1.stdout)
        self.assertEqual(d1["status"], "ok")
        self.assertEqual(d1["verdict"], "LGTM")
        self.assertEqual(d1["isolation_level"], "os_readonly_sandbox")
        self.assertEqual(d1["gate_failures"], [])
        self.assertTrue(out_mirror.is_file())

        # Same Git pair + turn-key deduplicates cleanly
        res_dup = self.run_cli(
            [
                "run",
                "--session", "s-live",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--review-base", self.base,
                "--review-tree", self.tree,
                "--turn-key", "t1",
                "--require-verdict",
            ]
        )
        self.assertEqual(res_dup.returncode, 0, res_dup.stderr)
        self.assertEqual(json.loads(res_dup.stdout)["status"], "deduplicated")

        # Tampering with cached out.md must fail output_sha256 verification on reuse
        Path(d1["output_file"]).write_text("Verdict: Changes Requested\n\nTampered!\n", encoding="utf-8")
        res_tampered = self.run_cli(
            [
                "run",
                "--session", "s-live",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--review-base", self.base,
                "--review-tree", self.tree,
                "--turn-key", "t1",
                "--require-verdict",
            ]
        )
        self.assertNotEqual(res_tampered.returncode, 0)
        self.assertIn("digest mismatch", res_tampered.stderr)

        # Next round resumes thread with -s read-only BEFORE resume
        res_dry_r2 = self.run_cli(
            [
                "run",
                "--session", "s-live",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--review-base", self.base,
                "--review-tree", self.tree,
                "--require-verdict",
                "--dry-run",
            ]
        )
        self.assertEqual(res_dry_r2.returncode, 0, res_dry_r2.stderr)
        d2 = json.loads(res_dry_r2.stdout)
        self.assertEqual(d2["mode"], "resume")
        self.assertLess(d2["argv"].index("read-only"), d2["argv"].index("resume"))

        # Mutable document (--require-verdict without --review-tree) refuses verdict reuse
        res_doc1 = self.run_cli(
            [
                "run",
                "--session", "s-doc",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--turn-key", "doc1",
                "--require-verdict",
            ]
        )
        self.assertEqual(res_doc1.returncode, 0, res_doc1.stderr)
        res_doc2 = self.run_cli(
            [
                "run",
                "--session", "s-doc",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--turn-key", "doc1",
                "--require-verdict",
            ]
        )
        self.assertNotEqual(res_doc2.returncode, 0)
        self.assertIn("Unbound verdicts cannot be reused", res_doc2.stderr)

    def test_flock_status_cancel_and_process_group_cleanup(self) -> None:
        child_pid_file = self.root / "child.pid"
        # Deterministic ps shim so lstart verification works even inside restricted sandboxes
        fake_ps = make_fake_codex(
            self.root / "fake-ps",
            """
import os, sys
pid = int(sys.argv[-1])
try:
    os.kill(pid, 0)
except OSError:
    sys.exit(1)
print(f"Thu Dec  3 22:00:00 2026 pid-{pid}")
""",
        )
        slow_codex = make_fake_codex(
            self.root / "slow-codex",
            f"""
import subprocess, time
from pathlib import Path
p = subprocess.Popen(["/bin/sleep", "30"])
Path({str(child_pid_file)!r}).write_text(str(p.pid), encoding="utf-8")
time.sleep(30)
""",
        )
        ps_env = {"EXT_REVIEW_PS_BIN": str(fake_ps)}
        proc = subprocess.Popen(
            [
                sys.executable, "-I", str(EXT_REVIEW),
                "run",
                "--session", "s-slow",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--timeout", "20",
            ],
            env=self.base_env({"EXT_REVIEW_CODEX_BIN": str(slow_codex), **ps_env}),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            deadline = time.monotonic() + 5.0
            while not child_pid_file.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(child_pid_file.exists(), "slow codex did not spawn child")
            child_pid = int(child_pid_file.read_text(encoding="utf-8").strip())

            # Status reports running while lock held
            st = self.run_cli(["status", "--session", "s-slow", "--cwd", str(self.repo)], ps_env)
            self.assertEqual(st.returncode, 0, st.stderr)
            st_data = json.loads(st.stdout)
            self.assertEqual(st_data["status"], "running")
            self.assertTrue(st_data["writer_lock_active"])

            # Concurrent writer times out on flock
            blocked = self.run_cli(
                [
                    "run",
                    "--session", "s-slow",
                    "--cwd", str(self.repo),
                    "--req", str(self.req),
                    "--timeout", "1",
                ],
                ps_env,
            )
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("writer lock", blocked.stderr)

            # Wrong run_id refuses cancel
            wrong_cancel = self.run_cli(
                [
                    "cancel",
                    "--session", "s-slow",
                    "--cwd", str(self.repo),
                    "--run-id", "wrong-id",
                ],
                ps_env,
            )
            self.assertNotEqual(wrong_cancel.returncode, 0)

            # Missing ps_lstart in running.json must fail closed and refuse signaling
            running_file = Path(st_data["binding_dir"]) / "running.json"
            orig_running = running_file.read_text(encoding="utf-8")
            bad_running = json.loads(orig_running)
            bad_running["ps_lstart"] = None
            running_file.write_text(json.dumps(bad_running), encoding="utf-8")
            missing_lstart = self.run_cli(["cancel", "--session", "s-slow", "--cwd", str(self.repo)], ps_env)
            self.assertNotEqual(missing_lstart.returncode, 0)
            self.assertIn("missing recorded ps_lstart", missing_lstart.stderr)
            running_file.write_text(orig_running, encoding="utf-8")

            # Valid cancel terminates entire process group including child sleep
            ok_cancel = self.run_cli(["cancel", "--session", "s-slow", "--cwd", str(self.repo)], ps_env)
            self.assertEqual(ok_cancel.returncode, 0, ok_cancel.stderr)
            self.assertEqual(json.loads(ok_cancel.stdout)["status"], "cancelled")
            proc.wait(timeout=10)

            time.sleep(0.2)
            with self.assertRaises(ProcessLookupError):
                os.kill(child_pid, 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()


if __name__ == "__main__":
    unittest.main()
