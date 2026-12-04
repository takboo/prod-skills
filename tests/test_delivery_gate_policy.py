import hashlib
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
POLICY_PATH = REPO_ROOT / "skills" / "prod-gate" / "scripts" / "delivery-policy"


def load_policy_module():
    loader = importlib.machinery.SourceFileLoader("delivery_policy", str(POLICY_PATH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


POLICY = load_policy_module()

BASE_OID = "1" * 40
TREE_OID = "2" * 40
STALE_TREE_OID = "3" * 40
REQ_HASH = "a" * 64


def make_clean_inputs():
    record = {
        "final_base": BASE_OID,
        "final_tree": TREE_OID,
        "expected_request_sha256": REQ_HASH,
        "max_fix_rounds": 2,
        "fix_attempts_used": 0,
        "consecutive_regressions": 0,
        "r1_diff_loc": 40,
        "gross_fix_churn_loc": 0,
        "scope_churn_threshold": 150,
        "triage_items": [],
    }
    receipt = {
        "status": "ok",
        "verdict": "LGTM",
        "review_base": BASE_OID,
        "review_tree": TREE_OID,
        "request_sha256": REQ_HASH,
        "isolation_level": "os_readonly_sandbox",
        "gate_failures": [],
        "round": 1,
        "review_text": "Verdict: LGTM\n\nLooks clean.\n",
    }
    gates = {
        "passed": True,
        "tree": TREE_OID,
        "execution_input_verified": True,
    }
    return record, receipt, gates


class DeliveryGatePolicyTests(unittest.TestCase):
    def test_clean_lgtm_and_same_tree_gates_approved(self) -> None:
        record, receipt, gates = make_clean_inputs()
        res = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res["outcome"], "APPROVED")
        self.assertEqual(res["branch"], "priority_2_approved")
        self.assertEqual(res["blocking_reasons"], [])

    def test_lgtm_with_open_proven_bug_must_escalate(self) -> None:
        record, receipt, gates = make_clean_inputs()
        record["triage_items"] = [
            {
                "finding_id": "R1-F1",
                "original_severity": "P1",
                "triage": "PROVEN_BUG",
                "status": "open",
            }
        ]
        res = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("OPEN_PROVEN_BUG" in r for r in res["blocking_reasons"]))

    def test_original_p1_reclassified_as_nit_without_review_or_signoff_blocks(self) -> None:
        record, receipt, gates = make_clean_inputs()
        receipt["verdict"] = "Changes Requested"
        receipt["review_text"] = "Verdict: Changes Requested\n\n- [F1] [P1 Major] Auth bypass.\n"
        record["triage_items"] = [
            {
                "finding_id": "F1",
                "original_severity": "P1",
                "triage": "NIT_OR_STYLE",
                "status": "open",
                "evidence": "claiming it is just style",
            }
        ]
        res = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("UNSIGNED_HIGH_SEVERITY" in r for r in res["blocking_reasons"]))

    def test_dry_run_and_null_verdict_receipts_block(self) -> None:
        record, receipt, gates = make_clean_inputs()
        receipt["status"] = "dry_run"
        res1 = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res1["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("REVIEWER_GAP" in r for r in res1["blocking_reasons"]))

        record2, receipt2, gates2 = make_clean_inputs()
        receipt2["verdict"] = None
        res2 = POLICY.evaluate_delivery(record2, receipt2, gates2)
        self.assertEqual(res2["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("REVIEWER_GAP" in r for r in res2["blocking_reasons"]))

    def test_changes_requested_without_body_or_with_omitted_finding_blocks(self) -> None:
        # Single-line Changes Requested with no body findings
        record, receipt, gates = make_clean_inputs()
        receipt["verdict"] = "Changes Requested"
        receipt["review_text"] = "Verdict: Changes Requested\n"
        res1 = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res1["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("zero identifiable findings" in r for r in res1["blocking_reasons"]))

        # Valid receipt with finding F2 omitted from delivery-record.json
        record2, receipt2, gates2 = make_clean_inputs()
        receipt2["verdict"] = "Changes Requested"
        receipt2["review_text"] = (
            "Verdict: Changes Requested\n\n"
            "- [F1] [P2 Minor] Naming nit.\n"
            "- [F2] [P2 Minor] Extra comment.\n"
        )
        record2["triage_items"] = [
            {
                "finding_id": "F1",
                "original_severity": "P2",
                "triage": "NIT_OR_STYLE",
                "status": "open",
                "evidence": "out of scope naming preference",
            }
        ]
        res2 = POLICY.evaluate_delivery(record2, receipt2, gates2)
        self.assertEqual(res2["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("omitted from delivery-record.json" in r for r in res2["blocking_reasons"]))

    def test_lgtm_with_evidenced_p2_still_open_enters_logged_waivers_and_fallback(self) -> None:
        # R5 counterexample: valid LGTM + historical P2 Still Open with evidence -> Priority 3
        record, receipt, gates = make_clean_inputs()
        record["triage_items"] = [
            {
                "finding_id": "R1-F2",
                "original_severity": "P2",
                "triage": "NIT_OR_STYLE",
                "status": "open",
                "evidence": "Non-goal cosmetic formatting outside changed hunk",
            }
        ]
        res = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res["outcome"], "APPROVED_WITH_LOGGED_WAIVERS")
        self.assertEqual(res["branch"], "priority_3_approved_with_waivers")
        self.assertEqual(len(res["waivers"]), 1)

        # Same P2 without evidence blocks
        record["triage_items"][0]["evidence"] = ""
        res_no_ev = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res_no_ev["outcome"], "ESCALATED_TO_HUMAN")

        # Changes Requested re-reporting F1 overrides stale status="closed" and blocks when un-evidenced
        record_fb, receipt_fb, gates_fb = make_clean_inputs()
        receipt_fb["verdict"] = "Changes Requested"
        receipt_fb["review_text"] = "Verdict: Changes Requested\n\n- [F1] [P2 Minor] Cosmetic.\n"
        record_fb["triage_items"] = [
            {
                "finding_id": "F1",
                "original_severity": "P2",
                "triage": "NIT_OR_STYLE",
                "status": "closed",
            }
        ]
        res_fb = POLICY.evaluate_delivery(record_fb, receipt_fb, gates_fb)
        self.assertEqual(res_fb["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("MISSING_WAIVER_EVIDENCE" in r for r in res_fb["blocking_reasons"]))

    def test_r2_regression_carried_to_r3_alongside_prior_open_item(self) -> None:
        # During R2: R1-F1 still open + R2-REG1 regression -> escalates after 2nd fix
        record, receipt, gates = make_clean_inputs()
        record["fix_attempts_used"] = 2
        record["triage_items"] = [
            {
                "finding_id": "R1-F1",
                "original_severity": "P1",
                "triage": "PROVEN_BUG",
                "status": "closed",
                "reviewer_confirmed_closed": True,
                "closed_in_tree": TREE_OID,
            },
            {
                "finding_id": "R2-REG1",
                "original_severity": "P0",
                "triage": "PROVEN_BUG",
                "status": "open",
            },
        ]
        res_open = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res_open["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("MAX_FIX_ROUNDS_EXHAUSTED" in r for r in res_open["blocking_reasons"]))

        # Once R3 explicitly confirms both R1-F1 and R2-REG1 closed on final_tree within budget -> APPROVED
        record["triage_items"][1]["status"] = "closed"
        record["triage_items"][1]["reviewer_confirmed_closed"] = True
        record["triage_items"][1]["closed_in_tree"] = TREE_OID
        res_closed = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res_closed["outcome"], "APPROVED")

    def test_small_diff_churn_zero_net_rewrite_and_revert_budget_preservation(self) -> None:
        # Small diff (10 + 8 = 80%) must NOT trip breaker; advisory only
        record, receipt, gates = make_clean_inputs()
        record["r1_diff_loc"] = 10
        record["gross_fix_churn_loc"] = 8
        record["fix_attempts_used"] = 1
        res_small = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res_small["outcome"], "APPROVED")
        self.assertTrue(any("80.0%" in a for a in res_small["advisories"]))

        # Zero-net-LOC rewrite with gross > 150 trips SCOPE_CHURN_TRIGGER
        record["gross_fix_churn_loc"] = 180
        res_big = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res_big["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("SCOPE_CHURN_TRIGGER" in r for r in res_big["blocking_reasons"]))

        # Revert-then-retry preserving count: 2 consecutive regressions trips REVERT_ON_REGRESSION
        record_reg, receipt_reg, gates_reg = make_clean_inputs()
        record_reg["fix_attempts_used"] = 2
        record_reg["consecutive_regressions"] = 2
        res_reg = POLICY.evaluate_delivery(record_reg, receipt_reg, gates_reg)
        self.assertEqual(res_reg["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("REVERT_ON_REGRESSION" in r for r in res_reg["blocking_reasons"]))

        # Exceeding max_fix_rounds after base-drift rerun still trips MAX_FIX_ROUNDS
        record_drift, receipt_drift, gates_drift = make_clean_inputs()
        record_drift["fix_attempts_used"] = 3
        res_drift = POLICY.evaluate_delivery(record_drift, receipt_drift, gates_drift)
        self.assertEqual(res_drift["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("MAX_FIX_ROUNDS" in r for r in res_drift["blocking_reasons"]))

    def test_human_signoff_must_bind_finding_and_final_tree(self) -> None:
        record, receipt, gates = make_clean_inputs()
        receipt["verdict"] = "Changes Requested"
        receipt["review_text"] = "Verdict: Changes Requested\n\n- [F1] [P1 Major] Edge behavior.\n"
        record["triage_items"] = [
            {
                "finding_id": "F1",
                "original_severity": "P1",
                "triage": "DISPROVEN_OR_OUT_OF_SCOPE",
                "status": "open",
                "evidence": "L2 Non-Goals section 2",
                "human_signoff": {
                    "finding_id": "F1",
                    "tree": STALE_TREE_OID,
                    "signer": "alice",
                    "timestamp": "2026-12-03T12:00:00Z",
                    "rationale": "Accepted risk for v1",
                },
            }
        ]
        # Stale tree sign-off must NOT pass
        res_stale = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res_stale["outcome"], "ESCALATED_TO_HUMAN")

        # Bound to exact final_tree -> APPROVED_WITH_LOGGED_WAIVERS
        record["triage_items"][0]["human_signoff"]["tree"] = TREE_OID
        res_ok = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res_ok["outcome"], "APPROVED_WITH_LOGGED_WAIVERS")
        self.assertEqual(res_ok["waivers"][0]["basis"], "human_signoff")

    def test_same_tree_gate_mismatch_and_cli_exit_code(self) -> None:
        record, receipt, gates = make_clean_inputs()
        gates["execution_input_verified"] = False
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            r_p = td_path / "record.json"
            rc_p = td_path / "receipt.json"
            g_p = td_path / "gates.json"
            r_p.write_text(json.dumps(record), encoding="utf-8")
            rc_p.write_text(json.dumps(receipt), encoding="utf-8")
            g_p.write_text(json.dumps(gates), encoding="utf-8")

            proc = subprocess.run(
                [
                    sys.executable, "-I", str(POLICY_PATH),
                    "evaluate", "--record", str(r_p), "--receipt", str(rc_p), "--gates", str(g_p),
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(proc.returncode, 1)
            out = json.loads(proc.stdout)
            self.assertEqual(out["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("GATES_INPUT_UNVERIFIED" in r for r in out["blocking_reasons"]))


    def test_unparsed_severity_marker_stale_closure_hard_limits_and_null_triage(self) -> None:
        # 1. Bold paragraph [P1 Major] + bulleted [P2] must NOT silently skip the P1
        record, receipt, gates = make_clean_inputs()
        receipt["verdict"] = "Changes Requested"
        receipt["review_text"] = (
            "Verdict: Changes Requested\n\n"
            "**[P1 Major]** Real auth flaw in paragraph.\n\n"
            "- [F1] [P2 Minor] Cosmetic nit.\n"
        )
        record["triage_items"] = [
            {
                "finding_id": "F1",
                "original_severity": "P2",
                "triage": "NIT_OR_STYLE",
                "status": "open",
                "evidence": "cosmetic",
            }
        ]
        res_unparsed = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res_unparsed["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("unparsed severity marker" in r for r in res_unparsed["blocking_reasons"]))

        # 2. Stale reviewer_confirmed_closed must NOT clear a P1 re-reported in final receipt
        record2, receipt2, gates2 = make_clean_inputs()
        receipt2["verdict"] = "Changes Requested"
        receipt2["review_text"] = (
            "Verdict: Changes Requested\n\n"
            "- [F1] [P1 Major] Still broken on final_tree.\n"
            "- [F2] [P2 Minor] Naming nit.\n"
        )
        record2["triage_items"] = [
            {
                "finding_id": "F1",
                "original_severity": "P1",
                "triage": "DISPROVEN_OR_OUT_OF_SCOPE",
                "status": "closed",
                "reviewer_confirmed_closed": True,
                "closed_in_tree": STALE_TREE_OID,
            },
            {
                "finding_id": "F2",
                "original_severity": "P2",
                "triage": "NIT_OR_STYLE",
                "status": "open",
                "evidence": "cosmetic",
            },
        ]
        res_stale = POLICY.evaluate_delivery(record2, receipt2, gates2)
        self.assertEqual(res_stale["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("UNSIGNED_HIGH_SEVERITY" in r for r in res_stale["blocking_reasons"]))

        # 3. Record cannot raise hard limits (max_fix_rounds > 2 or scope_churn_threshold > 150)
        record3, receipt3, gates3 = make_clean_inputs()
        record3["max_fix_rounds"] = 5
        record3["fix_attempts_used"] = 3
        record3["scope_churn_threshold"] = 500
        record3["gross_fix_churn_loc"] = 151
        res_override = POLICY.evaluate_delivery(record3, receipt3, gates3)
        self.assertEqual(res_override["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("POLICY_OVERRIDE_FORBIDDEN" in r for r in res_override["blocking_reasons"]))
        self.assertTrue(any("MAX_FIX_ROUNDS" in r for r in res_override["blocking_reasons"]))
        self.assertTrue(any("SCOPE_CHURN_TRIGGER" in r for r in res_override["blocking_reasons"]))

        # 4. Malformed triage_items: null returns structured ESCALATED_TO_HUMAN instead of TypeError
        record4, receipt4, gates4 = make_clean_inputs()
        receipt4["verdict"] = "Changes Requested"
        receipt4["review_text"] = "Verdict: Changes Requested\n\n- [F1] [P2 Minor] Nit.\n"
        record4["triage_items"] = None
        res_null = POLICY.evaluate_delivery(record4, receipt4, gates4)
        self.assertEqual(res_null["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("INVALID_RECORD" in r for r in res_null["blocking_reasons"]))

    def test_indented_fence_closure_binding_resolved_entry_and_file_backed_digest(self) -> None:
        # 1. Indented fence-like line (4 spaces) must NOT hide a subsequent visible P1
        record, receipt, gates = make_clean_inputs()
        receipt["verdict"] = "Changes Requested"
        receipt["review_text"] = (
            "Verdict: Changes Requested\n\n"
            "- [F1] [P2 Minor] Naming nit.\n"
            "    ```sh\n"
            "- [F2] [P1 Major] Visible P1 after indented code line.\n"
        )
        record["triage_items"] = [
            {
                "finding_id": "F1",
                "original_severity": "P2",
                "triage": "NIT_OR_STYLE",
                "status": "open",
                "evidence": "cosmetic",
            }
        ]
        res_fence = POLICY.evaluate_delivery(record, receipt, gates)
        self.assertEqual(res_fence["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("omitted from delivery-record.json" in r for r in res_fence["blocking_reasons"]))

        # 2. Carried-forward P1 with reviewer_confirmed_closed=True but missing closed_in_tree blocks
        record_unbound, receipt_unbound, gates_unbound = make_clean_inputs()
        record_unbound["triage_items"] = [
            {
                "finding_id": "F1",
                "original_severity": "P1",
                "triage": "PROVEN_BUG",
                "status": "closed",
                "reviewer_confirmed_closed": True,
            }
        ]
        res_unbound = POLICY.evaluate_delivery(record_unbound, receipt_unbound, gates_unbound)
        self.assertEqual(res_unbound["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("UNCONFIRMED_CLOSURE" in r for r in res_unbound["blocking_reasons"]))

        # 3. Follow-up Changes Requested marking F1 explicitly Resolved while F2 (P2) stays open -> APPROVED_WITH_LOGGED_WAIVERS
        record_res, receipt_res, gates_res = make_clean_inputs()
        receipt_res["verdict"] = "Changes Requested"
        receipt_res["review_text"] = (
            "Verdict: Changes Requested\n\n"
            "- [F1] [P1 Major] — Resolved on final tree.\n"
            "- [F2] [P2 Minor] Optional polish.\n"
        )
        record_res["triage_items"] = [
            {
                "finding_id": "F1",
                "original_severity": "P1",
                "triage": "PROVEN_BUG",
                "status": "closed",
                "reviewer_confirmed_closed": True,
                "closed_in_tree": TREE_OID,
            },
            {
                "finding_id": "F2",
                "original_severity": "P2",
                "triage": "NIT_OR_STYLE",
                "status": "open",
                "evidence": "cosmetic out of scope",
            },
        ]
        res_resolved = POLICY.evaluate_delivery(record_res, receipt_res, gates_res)
        self.assertEqual(res_resolved["outcome"], "APPROVED_WITH_LOGGED_WAIVERS")

        # 3b. Still Open line mentioning "resolved" in prose must NOT be treated as Resolved
        record_so, receipt_so, gates_so = make_clean_inputs()
        receipt_so["verdict"] = "Changes Requested"
        receipt_so["review_text"] = (
            "Verdict: Changes Requested\n\n"
            "- [F1] [P1 Major] **Still Open** — earlier resolved issue regressed.\n"
        )
        record_so["triage_items"] = [
            {
                "finding_id": "F1",
                "original_severity": "P1",
                "triage": "PROVEN_BUG",
                "status": "closed",
                "reviewer_confirmed_closed": True,
            }
        ]
        res_so = POLICY.evaluate_delivery(record_so, receipt_so, gates_so)
        self.assertEqual(res_so["outcome"], "ESCALATED_TO_HUMAN")

        # 3c. Unclosed fence inside a list item must end at list boundary so next P1 is NOT hidden
        record_lf, receipt_lf, gates_lf = make_clean_inputs()
        receipt_lf["verdict"] = "Changes Requested"
        receipt_lf["review_text"] = (
            "Verdict: Changes Requested\n\n"
            "- [F1] [P2 Minor] Example:\n"
            "  ```sh\n"
            "  echo hi\n"
            "- [F2] [P1 Major] Visible P1 in next list item.\n"
        )
        record_lf["triage_items"] = [
            {
                "finding_id": "F1",
                "original_severity": "P2",
                "triage": "NIT_OR_STYLE",
                "status": "open",
                "evidence": "cosmetic",
            }
        ]
        res_lf = POLICY.evaluate_delivery(record_lf, receipt_lf, gates_lf)
        self.assertEqual(res_lf["outcome"], "ESCALATED_TO_HUMAN")
        self.assertTrue(any("omitted from delivery-record.json" in r for r in res_lf["blocking_reasons"]))

        # 4. File-backed receipt (with or without explicit findings array) MUST verify output_sha256
        with tempfile.TemporaryDirectory() as td:
            out_file = Path(td) / "out.md"
            content = "Verdict: Changes Requested\n\n- [F1] [P2 Minor] Nit.\n"
            out_file.write_text(content, encoding="utf-8")
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()

            record_fb, receipt_fb, gates_fb = make_clean_inputs()
            receipt_fb["verdict"] = "Changes Requested"
            receipt_fb.pop("review_text")
            receipt_fb["output_file"] = str(out_file)
            receipt_fb["output_sha256"] = digest
            record_fb["triage_items"] = [
                {
                    "finding_id": "F1",
                    "original_severity": "P2",
                    "triage": "NIT_OR_STYLE",
                    "status": "open",
                    "evidence": "cosmetic",
                }
            ]
            res_ok = POLICY.evaluate_delivery(record_fb, receipt_fb, gates_fb)
            self.assertEqual(res_ok["outcome"], "APPROVED_WITH_LOGGED_WAIVERS")

            # Tamper file after receipt -> REVIEWER_GAP (even if explicit findings array is present!)
            out_file.write_text("Verdict: Changes Requested\n\n- [F1] [P0 Blocker] Tampered.\n", encoding="utf-8")
            res_bad = POLICY.evaluate_delivery(record_fb, receipt_fb, gates_fb)
            self.assertEqual(res_bad["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("output_sha256" in r for r in res_bad["blocking_reasons"]))

            # File-backed LGTM with empty findings array + tampered file MUST still fail digest check
            record_lgtm, receipt_lgtm, gates_lgtm = make_clean_inputs()
            receipt_lgtm.pop("review_text")
            receipt_lgtm["output_file"] = str(out_file)
            receipt_lgtm["output_sha256"] = digest
            receipt_lgtm["findings"] = []
            res_lgtm_bad = POLICY.evaluate_delivery(record_lgtm, receipt_lgtm, gates_lgtm)
            self.assertEqual(res_lgtm_bad["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("output_sha256" in r for r in res_lgtm_bad["blocking_reasons"]))

    def _make_delegate_inputs(self, td_path: Path, review_text: str = "Verdict: LGTM\n\nInspected diff and tests; no defects found.\n"):
        out_file = td_path / "delegate-review.md"
        out_file.write_text(review_text, encoding="utf-8")
        digest = hashlib.sha256(review_text.encode("utf-8")).hexdigest()

        record, _, gates = make_clean_inputs()
        receipt = {
            "review_channel": "orchestrator_delegate",
            "isolation_level": "orchestrator_delegate_readonly",
            "status": "ok",
            "verdict": "LGTM",
            "review_base": BASE_OID,
            "review_tree": TREE_OID,
            "request_sha256": REQ_HASH,
            "delegate_ref": "t3-thread-rev-001",
            "reviewer_provider": "openai-codex",
            "reviewer_model": "gpt-6.2-sol",
            "output_file": str(out_file),
            "output_sha256": digest,
            "working_tree_unchanged": True,
            "inspection_evidence": {
                "files_inspected": ["skills/prod-gate/scripts/delivery-policy"],
                "commands_run": ["git diff --no-renames"],
            },
            "gate_failures": [],
            "round": 1,
        }
        return record, receipt, gates, out_file

    def test_orchestrator_delegate_valid_passes_with_flag_and_fails_default_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            record, receipt, gates, _ = self._make_delegate_inputs(td_path)

            # 1. Default --min-isolation os_readonly_sandbox MUST fail closed
            res_default = POLICY.evaluate_delivery(record, receipt, gates)
            self.assertEqual(res_default["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("isolation_level" in r for r in res_default["blocking_reasons"]))

            # 2. Explicit min_isolation='orchestrator_delegate_readonly' passes and emits transparency advisory
            res_ok = POLICY.evaluate_delivery(
                record, receipt, gates, min_isolation="orchestrator_delegate_readonly"
            )
            self.assertEqual(res_ok["outcome"], "APPROVED")
            self.assertEqual(res_ok["branch"], "priority_2_approved")
            self.assertEqual(res_ok["blocking_reasons"], [])
            self.assertTrue(
                any(
                    "orchestrator_delegate" in a
                    and "orchestrator_delegate_readonly" in a
                    and "os_readonly_sandbox" in a
                    for a in res_ok["advisories"]
                ),
                f"Missing transparency advisory in {res_ok['advisories']!r}",
            )

            # 3. Inline-only review_text without output_file MUST fail closed (F1)
            inline_receipt = dict(receipt)
            inline_receipt.pop("output_file")
            inline_text = "Verdict: LGTM\n\nVerified all diff hunks inline.\n"
            inline_receipt["review_text"] = inline_text
            inline_receipt["output_sha256"] = hashlib.sha256(inline_text.encode("utf-8")).hexdigest()
            res_inline = POLICY.evaluate_delivery(
                record, inline_receipt, gates, min_isolation="orchestrator_delegate_readonly"
            )
            self.assertEqual(res_inline["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(
                any("output_file" in r and "REVIEWER_GAP" in r for r in res_inline["blocking_reasons"])
            )

            # 4. CLI invocation with --min-isolation orchestrator_delegate_readonly exits 0; default exits 1
            r_p = td_path / "record.json"
            rc_p = td_path / "receipt.json"
            g_p = td_path / "gates.json"
            r_p.write_text(json.dumps(record), encoding="utf-8")
            rc_p.write_text(json.dumps(receipt), encoding="utf-8")
            g_p.write_text(json.dumps(gates), encoding="utf-8")

            proc_default = subprocess.run(
                [
                    sys.executable, "-I", str(POLICY_PATH),
                    "evaluate", "--record", str(r_p), "--receipt", str(rc_p), "--gates", str(g_p),
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(proc_default.returncode, 1)

            proc_delegate = subprocess.run(
                [
                    sys.executable, "-I", str(POLICY_PATH),
                    "evaluate", "--record", str(r_p), "--receipt", str(rc_p), "--gates", str(g_p),
                    "--min-isolation", "orchestrator_delegate_readonly",
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(proc_delegate.returncode, 0, proc_delegate.stderr)
            out_delegate = json.loads(proc_delegate.stdout)
            self.assertEqual(out_delegate["outcome"], "APPROVED")

    def test_orchestrator_delegate_insufficient_evidence_and_integrity_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)

            # 1. Bare one-line Verdict: LGTM, repeated verdicts, or formatting-only bodies fail closed (F2)
            for non_substantive in (
                "Verdict: LGTM\n",
                "Verdict: LGTM\n\nVerdict: LGTM\n",
                "Verdict: LGTM\n\n**Verdict: LGTM**\n",
                "Verdict: LGTM\n\n**Verdict**: Changes Requested\n",
                "Verdict: LGTM\n\n---\n***\n...\n",
                "Verdict: LGTM\n\n# \n- \n1. \n> \n",
                "Verdict: LGTM\n\n- - -\n- * -\n- + -\n- 1. -\n",
                "Verdict: LGTM\n\n>Verdict: Changes Requested\n",
                "Verdict: LGTM\n\n- > >**Verdict**: Changes Requested\n",
                "Verdict: LGTM\n\n>1. >2. >3.\n",
                "Verdict: LGTM\n\nChanges Requested\n",
                "Verdict: LGTM\n\nLGTM\n",
            ):
                rec, rc, g, _ = self._make_delegate_inputs(td_path, review_text=non_substantive)
                res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
                self.assertEqual(
                    res["outcome"], "ESCALATED_TO_HUMAN", f"Should fail for {non_substantive!r}"
                )
                self.assertTrue(
                    any("substantive" in r for r in res["blocking_reasons"]),
                    f"Missing substantive error for {non_substantive!r}: {res['blocking_reasons']}",
                )

            # 2. Missing / empty / malformed inspection_evidence fails closed
            for bad_ev in (
                None,
                {},
                {"files_inspected": [], "commands_run": []},
                {"files_inspected": ["  "]},
                {"files_inspected": ["a.py"], "commands_run": [""]},
                {"files_inspected": "a.py"},
            ):
                rec, rc, g, _ = self._make_delegate_inputs(td_path)
                rc["inspection_evidence"] = bad_ev
                res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
                self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN", f"Should fail for {bad_ev!r}")
                self.assertTrue(
                    any("inspection_evidence" in r for r in res["blocking_reasons"]),
                    f"Missing inspection_evidence error for {bad_ev!r}: {res['blocking_reasons']}",
                )

            # 3. Missing delegate_ref / reviewer_provider / reviewer_model fails closed
            for field in ("delegate_ref", "reviewer_provider", "reviewer_model"):
                rec, rc, g, _ = self._make_delegate_inputs(td_path)
                rc[field] = "   "
                res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
                self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
                self.assertTrue(any(field in r for r in res["blocking_reasons"]))

            # 4. Missing or mismatched request_sha256 / expected_request_sha256 fails closed
            rec, rc, g, _ = self._make_delegate_inputs(td_path)
            rc.pop("request_sha256")
            res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("request_sha256" in r for r in res["blocking_reasons"]))

            rec, rc, g, _ = self._make_delegate_inputs(td_path)
            rec.pop("expected_request_sha256")
            res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("expected_request_sha256" in r for r in res["blocking_reasons"]))

            rec, rc, g, _ = self._make_delegate_inputs(td_path)
            rc["request_sha256"] = "b" * 64
            res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("request_sha256 mismatch" in r for r in res["blocking_reasons"]))

            # 4b. Matching non-SHA256 dummy strings fail closed (F4)
            rec, rc, g, _ = self._make_delegate_inputs(td_path)
            rec["expected_request_sha256"] = "abc"
            rc["request_sha256"] = "abc"
            res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("64-hex SHA-256" in r for r in res["blocking_reasons"]))

            rec, rc, g, _ = self._make_delegate_inputs(td_path)
            rc["output_sha256"] = "not-a-sha256"
            res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("64-hex SHA-256" in r for r in res["blocking_reasons"]))

            # 4c. Trailing newline in 64-hex SHA-256 must fail closed (re.fullmatch, F4)
            rec, rc, g, _ = self._make_delegate_inputs(td_path)
            rec["expected_request_sha256"] = ("a" * 64) + "\n"
            rc["request_sha256"] = ("a" * 64) + "\n"
            res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("64-hex SHA-256" in r for r in res["blocking_reasons"]))

            rec, rc, g, _ = self._make_delegate_inputs(td_path)
            rc["output_sha256"] = rc["output_sha256"] + "\n"
            res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("64-hex SHA-256" in r for r in res["blocking_reasons"]))

            # 5. working_tree_unchanged=False or omitted fails closed
            for bad_wt in (False, "true", None):
                rec, rc, g, _ = self._make_delegate_inputs(td_path)
                rc["working_tree_unchanged"] = bad_wt
                res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
                self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
                self.assertTrue(any("working_tree_unchanged" in r for r in res["blocking_reasons"]))

            # 6. Verdict / review text mismatch fails closed (both delegate and standard receipts)
            rec, rc, g, _ = self._make_delegate_inputs(
                td_path, review_text="Verdict: Changes Requested\n\n- [F1] [P1 Major] Real bug.\n"
            )
            rc["verdict"] = "LGTM"
            res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("verdict header" in r for r in res["blocking_reasons"]))

            std_rec, std_rc, std_g = make_clean_inputs()
            std_rc["review_text"] = "Verdict: Changes Requested\n\n- [F1] [P1 Major] Real bug.\n"
            std_rc["verdict"] = "LGTM"
            res_std = POLICY.evaluate_delivery(std_rec, std_rc, std_g)
            self.assertEqual(res_std["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("verdict header" in r for r in res_std["blocking_reasons"]))

            # 7. Tampered output_sha256 or missing output_sha256 on inline delegate fails closed
            rec, rc, g, out_file = self._make_delegate_inputs(td_path)
            out_file.write_text("Verdict: LGTM\n\nTampered after hashing.\n", encoding="utf-8")
            res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("output_sha256" in r for r in res["blocking_reasons"]))

            rec, rc, g, _ = self._make_delegate_inputs(td_path)
            rc.pop("output_file")
            rc.pop("output_sha256")
            rc["review_text"] = "Verdict: LGTM\n\nInline without sha.\n"
            res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("output_sha256" in r for r in res["blocking_reasons"]))

            # 8. Mismatched gates.tree fails closed
            rec, rc, g, _ = self._make_delegate_inputs(td_path)
            g["tree"] = STALE_TREE_OID
            res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("GATES_TREE_MISMATCH" in r for r in res["blocking_reasons"]))

            # 9. Channel / isolation mismatch and unknown review_channel fail closed
            rec, rc, g, _ = self._make_delegate_inputs(td_path)
            rc["review_channel"] = "custom_unverified"
            res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("review_channel" in r for r in res["blocking_reasons"]))

            rec, rc, g, _ = self._make_delegate_inputs(td_path)
            rc.pop("review_channel")  # defaults to ext_review_cli while isolation is orchestrator_delegate_readonly
            res = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("requires review_channel 'orchestrator_delegate'" in r for r in res["blocking_reasons"]))

            rec, rc, g, _ = self._make_delegate_inputs(td_path)
            rc["isolation_level"] = "os_readonly_sandbox"  # cannot inflate isolation on orchestrator_delegate
            res = POLICY.evaluate_delivery(rec, rc, g)
            self.assertEqual(res["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("orchestrator_delegate_readonly" in r for r in res["blocking_reasons"]))

    def test_orchestrator_delegate_changes_requested_parses_output_file_and_checks_findings_agreement(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            review_body = (
                "Verdict: Changes Requested\n\n"
                "- [F1] [P1 Major] Auth bypass on admin endpoint.\n"
                "- [F2] [P2 Minor] Naming nit.\n"
            )

            # 1. receipt.findings omits [P1] F1 from verified output_file -> REVIEWER_GAP (F3)
            rec, rc, g, _ = self._make_delegate_inputs(td_path, review_text=review_body)
            rc["verdict"] = "Changes Requested"
            rc["findings"] = [
                {"finding_id": "F2", "original_severity": "P2", "status": "open"},
            ]
            rec["triage_items"] = [
                {
                    "finding_id": "F2",
                    "original_severity": "P2",
                    "triage": "NIT_OR_STYLE",
                    "status": "open",
                    "evidence": "cosmetic naming preference",
                }
            ]
            res_omit = POLICY.evaluate_delivery(rec, rc, g, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res_omit["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(
                any("receipt.findings disagrees" in r for r in res_omit["blocking_reasons"])
            )

            # 2. receipt.findings downgrades F1 from P1 to P2 -> REVIEWER_GAP (F3)
            rec2, rc2, g2, _ = self._make_delegate_inputs(td_path, review_text=review_body)
            rc2["verdict"] = "Changes Requested"
            rc2["findings"] = [
                {"finding_id": "F1", "original_severity": "P2", "status": "open"},
                {"finding_id": "F2", "original_severity": "P2", "status": "open"},
            ]
            rec2["triage_items"] = [
                {
                    "finding_id": "F1",
                    "original_severity": "P2",
                    "triage": "NIT_OR_STYLE",
                    "status": "open",
                    "evidence": "downgraded",
                },
                {
                    "finding_id": "F2",
                    "original_severity": "P2",
                    "triage": "NIT_OR_STYLE",
                    "status": "open",
                    "evidence": "cosmetic",
                },
            ]
            res_down = POLICY.evaluate_delivery(rec2, rc2, g2, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res_down["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(
                any("receipt.findings disagrees" in r for r in res_down["blocking_reasons"])
            )

            # 3. Matching receipt.findings (even reordered) with signed-off P1 + evidenced P2 -> APPROVED_WITH_LOGGED_WAIVERS
            rec3, rc3, g3, _ = self._make_delegate_inputs(td_path, review_text=review_body)
            rc3["verdict"] = "Changes Requested"
            rc3["findings"] = [
                {"finding_id": "F2", "original_severity": "P2", "status": "open"},
                {"finding_id": "F1", "original_severity": "P1", "status": "open"},
            ]
            rec3["triage_items"] = [
                {
                    "finding_id": "F1",
                    "original_severity": "P1",
                    "triage": "DISPROVEN_OR_OUT_OF_SCOPE",
                    "status": "open",
                    "evidence": "Blocked by guard in middleware",
                    "human_signoff": {
                        "finding_id": "F1",
                        "tree": TREE_OID,
                        "signer": "alice",
                        "timestamp": "2026-12-04T12:00:00Z",
                        "rationale": "Confirmed guard coverage",
                    },
                },
                {
                    "finding_id": "F2",
                    "original_severity": "P2",
                    "triage": "NIT_OR_STYLE",
                    "status": "open",
                    "evidence": "cosmetic",
                },
            ]
            res_match = POLICY.evaluate_delivery(rec3, rc3, g3, min_isolation="orchestrator_delegate_readonly")
            self.assertEqual(res_match["outcome"], "APPROVED_WITH_LOGGED_WAIVERS")

    def test_orchestrator_delegate_crlf_raw_bytes_hash_and_lgtm_open_finding_block(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)

            # 1. CRLF output_file hashes raw file bytes (true CRLF digest passes; LF-normalized digest fails, F1)
            crlf_bytes = b"Verdict: LGTM\r\n\r\nInspected diff and tests; no defects found.\r\n"
            lf_bytes = crlf_bytes.replace(b"\r\n", b"\n")
            crlf_file = td_path / "crlf-review.md"
            crlf_file.write_bytes(crlf_bytes)

            rec, rc, g, _ = self._make_delegate_inputs(td_path)
            rc["output_file"] = str(crlf_file)
            rc["output_sha256"] = hashlib.sha256(crlf_bytes).hexdigest()
            res_crlf_ok = POLICY.evaluate_delivery(
                rec, rc, g, min_isolation="orchestrator_delegate_readonly"
            )
            self.assertEqual(res_crlf_ok["outcome"], "APPROVED")

            rc_lf = dict(rc)
            rc_lf["output_sha256"] = hashlib.sha256(lf_bytes).hexdigest()
            res_lf_bad = POLICY.evaluate_delivery(
                rec, rc_lf, g, min_isolation="orchestrator_delegate_readonly"
            )
            self.assertEqual(res_lf_bad["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(any("output_sha256" in r for r in res_lf_bad["blocking_reasons"]))

            # 2. Delegated LGTM whose output_file contains an open [P1] finding MUST escalate (F5)
            lgtm_with_open_p1 = (
                "Verdict: LGTM\n\n"
                "- [F1] [P1 Major] **Still Open**: Unresolved auth bypass.\n"
            )
            rec2, rc2, g2, _ = self._make_delegate_inputs(td_path, review_text=lgtm_with_open_p1)
            rc2["verdict"] = "LGTM"
            rec2["triage_items"] = []
            res_lgtm_omit = POLICY.evaluate_delivery(
                rec2, rc2, g2, min_isolation="orchestrator_delegate_readonly"
            )
            self.assertEqual(res_lgtm_omit["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(
                any("omitted from delivery-record.json" in r for r in res_lgtm_omit["blocking_reasons"])
            )

            # Even if triage_items records F1 as closed, Still Open in LGTM output_file still blocks
            rec2["triage_items"] = [
                {
                    "finding_id": "F1",
                    "original_severity": "P1",
                    "triage": "PROVEN_BUG",
                    "status": "closed",
                    "reviewer_confirmed_closed": True,
                    "closed_in_tree": TREE_OID,
                }
            ]
            res_lgtm_still_open = POLICY.evaluate_delivery(
                rec2, rc2, g2, min_isolation="orchestrator_delegate_readonly"
            )
            self.assertEqual(res_lgtm_still_open["outcome"], "ESCALATED_TO_HUMAN")
            self.assertTrue(
                any("OPEN_PROVEN_BUG" in r for r in res_lgtm_still_open["blocking_reasons"])
            )


if __name__ == "__main__":
    unittest.main()
