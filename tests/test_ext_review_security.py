from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_REVIEW = REPO_ROOT / "skills" / "prod-gate" / "scripts" / "ext-review"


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

    def _resolve_real_git(self) -> str:
        real_git = shutil.which("git")
        if not real_git:
            for candidate in (
                "/opt/homebrew/bin/git",
                "/usr/local/bin/git",
                "/usr/bin/git",
                "/bin/git",
            ):
                if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                    real_git = candidate
                    break
        self.assertTrue(real_git, "Expected a real git executable on PATH or trusted paths")
        assert real_git is not None
        return os.path.abspath(real_git)

    def _make_legacy_git_shim(self, name: str, log_path: Path | None = None) -> Path:
        real_git = self._resolve_real_git()
        log_block = ""
        if log_path is not None:
            log_block = f"""
with Path({str(log_path)!r}).open("a", encoding="utf-8") as fh:
    fh.write(
        json.dumps(
            {{
                "git_no_lazy_fetch": os.environ.get("GIT_NO_LAZY_FETCH"),
                "git_allow_protocol": os.environ.get("GIT_ALLOW_PROTOCOL"),
                "argv": argv,
            }}
        )
        + "\\n"
    )
"""
        return make_fake_codex(
            self.root / name,
            f"""
import json, os, sys
from pathlib import Path

argv = sys.argv[1:]
{log_block}
if "--no-lazy-fetch" in argv:
    sys.stderr.write("unknown option: --no-lazy-fetch\\n")
    sys.exit(129)
env = dict(os.environ)
env.pop("GIT_NO_LAZY_FETCH", None)
os.execve({real_git!r}, [{real_git!r}, *argv], env)
""",
        )

    @staticmethod
    def _snapshot_git_objects(repo_dir: Path) -> tuple[list[tuple[str, int]], list[str]]:
        objects_dir = repo_dir / ".git" / "objects"
        pack_dir = objects_dir / "pack"
        packs = (
            sorted((p.name, p.stat().st_size) for p in pack_dir.iterdir() if p.is_file())
            if pack_dir.is_dir()
            else []
        )
        loose = sorted(
            f"{d.name}/{f.name}"
            for d in objects_dir.iterdir()
            if d.is_dir() and len(d.name) == 2 and d.name not in ("info", "pack")
            for f in d.iterdir()
            if f.is_file()
        )
        return packs, loose

    def test_git_pre_245_compatibility_and_no_lazy_fetch_env(self) -> None:
        git_log = self.root / "git-invocations.jsonl"
        fake_git = self._make_legacy_git_shim("fake-git-pre-245", log_path=git_log)

        codex_env_log = self.root / "codex-env.json"
        probe_codex = make_fake_codex(
            self.root / "fake-codex-env-probe",
            f"""
import json, os, sys
from pathlib import Path

Path({str(codex_env_log)!r}).write_text(
    json.dumps(
        {{
            "GIT_NO_LAZY_FETCH": os.environ.get("GIT_NO_LAZY_FETCH"),
            "GIT_ALLOW_PROTOCOL": os.environ.get("GIT_ALLOW_PROTOCOL"),
        }}
    ),
    encoding="utf-8",
)
args = sys.argv[1:]
out_path = Path(args[args.index("-o") + 1])
out_path.write_text("Verdict: LGTM\\n\\nAll checks passed.\\n", encoding="utf-8")
print(json.dumps({{"type": "thread.started", "thread_id": "thread-12345678"}}))
print(json.dumps({{"type": "turn.completed"}}))
""",
        )
        git_env = {
            "EXT_REVIEW_GIT_BIN": str(fake_git),
            "EXT_REVIEW_CODEX_BIN": str(probe_codex),
            "GIT_NO_LAZY_FETCH": "0",
            "GIT_ALLOW_PROTOCOL": "file:https",
        }

        res_dry = self.run_cli(
            [
                "run",
                "--session", "s-git243",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--review-base", self.base,
                "--review-tree", self.tree,
                "--require-verdict",
                "--dry-run",
            ],
            extra_env=git_env,
        )
        self.assertEqual(res_dry.returncode, 0, res_dry.stderr)
        self.assertEqual(json.loads(res_dry.stdout)["status"], "dry_run")

        dry_entries = [
            json.loads(line)
            for line in git_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        git_log.unlink()

        res_live = self.run_cli(
            [
                "run",
                "--session", "s-git243",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--review-base", self.base,
                "--review-tree", self.tree,
                "--require-verdict",
            ],
            extra_env=git_env,
        )
        self.assertEqual(res_live.returncode, 0, res_live.stderr)
        live_data = json.loads(res_live.stdout)
        self.assertEqual(live_data["status"], "ok")

        live_entries = [
            json.loads(line)
            for line in git_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

        for label, entries in (("dry-run", dry_entries), ("live", live_entries)):
            self.assertTrue(entries, f"Expected git invocations during {label}")
            for entry in entries:
                self.assertNotIn("--no-lazy-fetch", entry["argv"])
            cat_file_calls = [e for e in entries if "cat-file" in e["argv"]]
            diff_calls = [e for e in entries if "diff" in e["argv"]]
            self.assertEqual(
                len(cat_file_calls), 1, f"Expected 1 cat-file call in {label}: {entries}"
            )
            self.assertEqual(
                len(diff_calls), 1, f"Expected 1 diff call in {label}: {entries}"
            )
            self.assertEqual(cat_file_calls[0]["git_no_lazy_fetch"], "1")
            self.assertEqual(cat_file_calls[0]["git_allow_protocol"], "")
            self.assertEqual(diff_calls[0]["git_no_lazy_fetch"], "1")
            self.assertEqual(diff_calls[0]["git_allow_protocol"], "")

        req_snapshot = Path(live_data["output_file"]).parent / "req.md"
        self.assertTrue(req_snapshot.is_file(), f"Missing attempt req.md at {req_snapshot}")
        req_text = req_snapshot.read_text(encoding="utf-8")
        self.assertIn(
            "GIT_NO_LAZY_FETCH=1 GIT_ALLOW_PROTOCOL= git --no-replace-objects diff",
            req_text,
        )
        self.assertIn(
            f"GIT_NO_LAZY_FETCH=1 GIT_ALLOW_PROTOCOL= git --no-replace-objects show '{self.tree}:path/to/file'",
            req_text,
        )
        self.assertNotIn("--no-lazy-fetch", req_text)

        self.assertTrue(codex_env_log.is_file(), "Expected probe codex to record child env")
        codex_env = json.loads(codex_env_log.read_text(encoding="utf-8"))
        self.assertEqual(codex_env["GIT_NO_LAZY_FETCH"], "1")
        self.assertEqual(codex_env["GIT_ALLOW_PROTOCOL"], "")

    def test_partial_clone_with_reachable_promisor_fails_closed_on_legacy_git(self) -> None:
        setup_env = {
            **os.environ,
            "HOME": str(self.root / "home"),
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ALLOW_PROTOCOL": "file",
            "GIT_NO_LAZY_FETCH": "0",
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.com",
        }
        Path(setup_env["HOME"]).mkdir(exist_ok=True)
        real_git = self._resolve_real_git()
        legacy_git = self._make_legacy_git_shim("fake-git-legacy-partial")

        origin = self.root / "origin.git"
        subprocess.run(
            [real_git, "init", "--bare", "-b", "main", str(origin)],
            env=setup_env,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [real_git, "-C", str(origin), "config", "uploadpack.allowFilter", "true"],
            env=setup_env,
            check=True,
            capture_output=True,
        )

        seed = self.root / "seed"
        seed.mkdir()
        subprocess.run([real_git, "init", "-b", "main"], cwd=seed, env=setup_env, check=True, capture_output=True)
        (seed / "app.txt").write_text("v1\n", encoding="utf-8")
        subprocess.run([real_git, "add", "app.txt"], cwd=seed, env=setup_env, check=True, capture_output=True)
        subprocess.run([real_git, "commit", "-m", "c1"], cwd=seed, env=setup_env, check=True, capture_output=True)
        c1 = subprocess.run(
            [real_git, "rev-parse", "HEAD"], cwd=seed, env=setup_env, check=True, capture_output=True, text=True
        ).stdout.strip()
        t1 = subprocess.run(
            [real_git, "rev-parse", "HEAD^{tree}"], cwd=seed, env=setup_env, check=True, capture_output=True, text=True
        ).stdout.strip()
        c1_blob = subprocess.run(
            [real_git, "rev-parse", "HEAD:app.txt"], cwd=seed, env=setup_env, check=True, capture_output=True, text=True
        ).stdout.strip()

        (seed / "app.txt").write_text("v2\n", encoding="utf-8")
        subprocess.run([real_git, "add", "app.txt"], cwd=seed, env=setup_env, check=True, capture_output=True)
        subprocess.run([real_git, "commit", "-m", "c2"], cwd=seed, env=setup_env, check=True, capture_output=True)
        t2 = subprocess.run(
            [real_git, "rev-parse", "HEAD^{tree}"], cwd=seed, env=setup_env, check=True, capture_output=True, text=True
        ).stdout.strip()

        origin_uri = origin.as_uri()
        subprocess.run(
            [real_git, "remote", "add", "origin", origin_uri],
            cwd=seed,
            env=setup_env,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [real_git, "push", "-u", "origin", "main"],
            cwd=seed,
            env=setup_env,
            check=True,
            capture_output=True,
        )

        # 1. Blobless partial clone: c1 commit and c2^{tree} (t2) exist locally,
        #    while c1:app.txt blob is missing locally on the reachable file:// promisor remote.
        blobless = self.root / "blobless"
        subprocess.run(
            [real_git, "clone", "--filter=blob:none", origin_uri, str(blobless)],
            env=setup_env,
            check=True,
            capture_output=True,
        )
        local_only_env = {**setup_env, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""}
        self.assertNotEqual(
            subprocess.run(
                [real_git, "-C", str(blobless), "cat-file", "-e", c1_blob],
                env=local_only_env,
                capture_output=True,
            ).returncode,
            0,
            "Expected c1:app.txt blob to be missing locally in blobless partial clone",
        )
        blobless_before = self._snapshot_git_objects(blobless)
        res_blobless = self.run_cli(
            [
                "run",
                "--session", "s-partial-blobless",
                "--cwd", str(blobless),
                "--req", str(self.req),
                "--review-base", c1,
                "--review-tree", t2,
            ],
            extra_env={"EXT_REVIEW_GIT_BIN": str(legacy_git)},
        )
        blobless_after = self._snapshot_git_objects(blobless)
        self.assertNotEqual(res_blobless.returncode, 0)
        self.assertIn(
            "Full Git review diff unavailable with lazy fetch disabled",
            res_blobless.stderr,
        )
        self.assertIn("git exit 128", res_blobless.stderr)
        self.assertIn("fatal:", res_blobless.stderr)
        self.assertEqual(blobless_before, blobless_after)
        self.assertFalse(self.marker.exists())

        # 2. Treeless partial clone: c1 commit is local, c1^{tree} (t1) is missing
        #    locally on the reachable file:// promisor remote (hits cat-file --batch-check).
        treeless = self.root / "treeless"
        subprocess.run(
            [real_git, "clone", "--filter=tree:0", origin_uri, str(treeless)],
            env=setup_env,
            check=True,
            capture_output=True,
        )
        self.assertNotEqual(
            subprocess.run(
                [real_git, "-C", str(treeless), "cat-file", "-e", t1],
                env=local_only_env,
                capture_output=True,
            ).returncode,
            0,
            "Expected c1^{tree} to be missing locally in treeless partial clone",
        )
        treeless_before = self._snapshot_git_objects(treeless)
        res_treeless = self.run_cli(
            [
                "run",
                "--session", "s-partial-treeless",
                "--cwd", str(treeless),
                "--req", str(self.req),
                "--review-base", c1,
                "--review-tree", t1,
            ],
            extra_env={"EXT_REVIEW_GIT_BIN": str(legacy_git)},
        )
        treeless_after = self._snapshot_git_objects(treeless)
        self.assertNotEqual(res_treeless.returncode, 0)
        self.assertEqual(treeless_before, treeless_after)
        self.assertFalse(self.marker.exists())

    def test_diff_stderr_bounded_streaming_preserves_final_fatal_line(self) -> None:
        real_git = self._resolve_real_git()
        noisy_git = make_fake_codex(
            self.root / "fake-git-noisy-diff",
            f"""
import os, sys

argv = sys.argv[1:]
if "diff" in argv:
    chunk = (b"warning: noisy warning line " + b"x" * 90 + b"\\n") * 200
    for _ in range(100):
        sys.stderr.buffer.write(chunk)
    sys.stderr.buffer.write(b"fatal: invalid diff configuration\\n")
    sys.stderr.buffer.flush()
    sys.exit(128)
os.execv({real_git!r}, [{real_git!r}, *argv])
""",
        )
        res = self.run_cli(
            [
                "run",
                "--session", "s-noisy-diff",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--review-base", self.base,
                "--review-tree", self.tree,
            ],
            extra_env={"EXT_REVIEW_GIT_BIN": str(noisy_git)},
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn(
            "Full Git review diff unavailable with lazy fetch disabled", res.stderr
        )
        self.assertIn("git exit 128", res.stderr)
        self.assertIn("fatal: invalid diff configuration", res.stderr)
        self.assertLess(len(res.stderr), 600)
        self.assertFalse(self.marker.exists())

    def test_missing_blob_in_review_tree_fails_closed_with_diff_diagnostic(self) -> None:
        git_env = {
            **os.environ,
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        blob_oid = subprocess.run(
            ["git", "rev-parse", f"{self.tree}:app.txt"],
            cwd=self.repo,
            env=git_env,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        blob_path = self.repo / ".git" / "objects" / blob_oid[:2] / blob_oid[2:]
        self.assertTrue(blob_path.is_file(), f"Expected loose blob object at {blob_path}")
        blob_path.chmod(0o600)
        blob_path.unlink()

        res = self.run_cli(
            [
                "run",
                "--session", "s-missing-blob",
                "--cwd", str(self.repo),
                "--req", str(self.req),
                "--review-base", self.base,
                "--review-tree", self.tree,
            ]
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn(
            "Full Git review diff unavailable with lazy fetch disabled", res.stderr
        )
        self.assertIn("git exit", res.stderr)
        self.assertFalse(self.marker.exists())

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


class TerminateProcessGroupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        loader = importlib.machinery.SourceFileLoader("ext_review_module", str(EXT_REVIEW))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        assert spec is not None
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        cls.ext_review = module

    def test_unreaped_session_leader_terminates_cleanly(self) -> None:
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            start_new_session=True,
        )
        try:
            result = self.ext_review.terminate_process_group(proc.pid, grace_sec=1.0)
            self.assertTrue(result)
            rc = proc.wait(timeout=5)
            self.assertEqual(rc, -signal.SIGTERM)
        finally:
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass
                proc.wait(timeout=5)

    def test_escalates_to_sigkill_when_child_ignores_sigterm(self) -> None:
        def wait_ready(proc: subprocess.Popen[str], label: str) -> None:
            assert proc.stdout is not None
            sel = selectors.DefaultSelector()
            try:
                sel.register(proc.stdout, selectors.EVENT_READ)
                ready = sel.select(timeout=5.0)
            finally:
                sel.close()
            self.assertTrue(ready, f"Timed out waiting for {label} readiness line")
            line = proc.stdout.readline().strip()
            self.assertEqual(line, "READY", f"Expected {label} READY line, got {line!r}")

        leader: subprocess.Popen[str] | None = None
        child: subprocess.Popen[str] | None = None
        try:
            leader = subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    "import os, time; os.setpgid(0, 0); print('READY', flush=True); time.sleep(30)",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            wait_ready(leader, "leader")

            child = subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    "import os, signal, sys, time; os.setpgid(0, int(sys.argv[1])); signal.signal(signal.SIGTERM, signal.SIG_IGN); print('READY', flush=True); time.sleep(30)",
                    str(leader.pid),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            wait_ready(child, "child")

            self.assertEqual(os.getpgid(leader.pid), leader.pid)
            self.assertEqual(os.getpgid(child.pid), leader.pid)

            result = self.ext_review.terminate_process_group(leader.pid, grace_sec=0.3)
            self.assertTrue(result)

            leader_rc = leader.wait(timeout=5)
            self.assertEqual(leader_rc, -signal.SIGTERM)
            child_rc = child.wait(timeout=5)
            self.assertEqual(child_rc, -signal.SIGKILL)
        finally:
            for p in (child, leader):
                if p is None:
                    continue
                if p.poll() is None:
                    p.kill()
                    p.wait(timeout=5)
                if p.stdout is not None:
                    p.stdout.close()
                if p.stderr is not None:
                    p.stderr.close()

    def test_poll_permission_error_returns_true_without_sigkill(self) -> None:
        calls: list[tuple[int, int]] = []

        def fake_killpg(pgid: int, sig: int) -> None:
            calls.append((pgid, sig))
            if sig == 0:
                raise PermissionError(1, "Operation not permitted")

        with mock.patch("os.killpg", side_effect=fake_killpg):
            result = self.ext_review.terminate_process_group(42424, grace_sec=1.0)

        self.assertTrue(result)
        self.assertEqual(calls, [(42424, signal.SIGTERM), (42424, 0)])
        self.assertNotIn((42424, signal.SIGKILL), calls)


if __name__ == "__main__":
    unittest.main()
