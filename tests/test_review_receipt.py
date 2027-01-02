from __future__ import annotations

import json
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from pathlib import Path
from threading import Event
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "template" / ".cowork-flow" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from services.review_receipt import (  # noqa: E402
    REVIEW_FILE,
    ReviewReceiptError,
    build_incremental_review,
    read_review_receipts,
    receipt_binding_issue,
    submit_review_receipt,
)
from services.lifecycle_checks import (  # noqa: E402
    capture_review_state,
    compute_change_fingerprint,
)
from services.workflow_runtime import RuntimeContextError, RuntimeContextService  # noqa: E402
from services import review_receipt  # noqa: E402
from runtime.session_state import claim_active_task  # noqa: E402


CONTEXT_ID = "rtx_review_receipt_test"


def _context(task_dir: Path, **overrides) -> dict:
    context = {
        "schema_version": 2,
        "runtime_context_id": CONTEXT_ID,
        "scope": "subagent",
        "host": "codex",
        "adapter": "codex",
        "agent_type": "cowork-check",
        "role": "cowork-check",
        "task_dir": str(task_dir),
        "status": "pending",
        "dispatch_kind": "formal",
    }
    context.update(overrides)
    return context


class ReviewReceiptTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name)
        (self.root / ".cowork-flow").mkdir()
        self.task_dir = self.root / ".cowork-flow" / "tasks" / "demo-task"
        self.task_dir.mkdir(parents=True)
        self.service = RuntimeContextService(self.root)

    def _bound_checker(self, **overrides) -> None:
        recorded = overrides.pop("task_dir", str(self.task_dir))
        self.service.initialize(CONTEXT_ID, _context(recorded, **overrides))
        self.service.bind(CONTEXT_ID, "codex_test_session")

    def _second_checker(self) -> str:
        context_id = "rtx_review_receipt_test_2"
        self.service.initialize(
            context_id, _context(self.task_dir, runtime_context_id=context_id)
        )
        self.service.bind(context_id, "codex_test_session_2")
        return context_id

    def _research_context(
        self,
        context_id: str,
        *,
        status: str = "closed",
        evidence: list[dict] | None = None,
    ) -> None:
        context = _context(
            self.task_dir,
            runtime_context_id=context_id,
            agent_type="cowork-research",
            role="cowork-research",
            evidence=evidence,
        )
        self.service.initialize(context_id, context)
        self.service.bind(context_id, f"research_{context_id}")
        if status == "closed":
            self.service.close(context_id)
        elif status != "bound":
            self.service.update(context_id, status=status)

    def _submit(self, **overrides) -> dict:
        kwargs = {
            "context_id": CONTEXT_ID,
            "result": "pass",
            "findings": [{"clause": "AC-002", "command": "pytest -q"}],
            "changed_fingerprint": self._fingerprint(),
        }
        kwargs.update(overrides)
        return submit_review_receipt(self.service, self.task_dir, **kwargs)

    def _fingerprint(self) -> str:
        return compute_change_fingerprint(self.root, self.task_dir)

    def _binding_refusal(self, **overrides) -> RuntimeContextError:
        with self.assertRaises(RuntimeContextError) as caught:
            self._bound_checker(**overrides)
        return caught.exception

    def _advance_version(self) -> None:
        (self.task_dir / "decision-anchor.md").write_text(
            "## 目标\n\n修复后的版本\n", encoding="utf-8"
        )

    def test_checker_cannot_bind_without_current_research_handoff(self) -> None:
        research_id = "rtx_research_handoff"
        self._research_context(
            research_id,
            evidence=[{"note": "verified", "changedFingerprint": self._fingerprint()}],
        )
        self.service.initialize(
            CONTEXT_ID,
            _context(self.task_dir, assignment={"expected_output": research_id, "allowed_context": []}),
        )
        with self.assertRaises(RuntimeContextError):
            self.service.bind(CONTEXT_ID, "codex_test_session")
        self.assertEqual("pending", self.service.load(CONTEXT_ID)["status"])
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_checker_cannot_take_over_a_main_session(self) -> None:
        self.service.initialize(CONTEXT_ID, _context(self.task_dir))
        host_path = self.service._session_path("codex_main")
        claim = self.service.state_store.replace(
            host_path, {"scope": "main", "active_task_path": str(self.task_dir)},
            expected_revision=0, operation_id="main-owner",
        )
        with self.assertRaises(RuntimeContextError):
            self.service.bind(CONTEXT_ID, "codex_main")
        self.assertEqual(claim, self.service.state_store.load(host_path))
        self.assertEqual("pending", self.service.load(CONTEXT_ID)["status"])
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_checker_cannot_take_over_another_subagent_session(self) -> None:
        self.service.initialize(CONTEXT_ID, _context(self.task_dir))
        host_path = self.service._session_path("codex_other")
        claim = self.service.state_store.replace(
            host_path, {"scope": "subagent", "runtime_context_id": "rtx_other"},
            expected_revision=0, operation_id="other-owner",
        )
        with self.assertRaises(RuntimeContextError):
            self.service.bind(CONTEXT_ID, "codex_other")
        self.assertEqual(claim, self.service.state_store.load(host_path))
        self.assertEqual("pending", self.service.load(CONTEXT_ID)["status"])

    def test_receipt_rejects_host_session_with_mutated_ownership_state(self) -> None:
        self._bound_checker()
        host_path = self.service._session_path("codex_test_session")
        original = self.service.state_store.load(host_path)

        for field, value in (("scope", "main"), ("status", "closed")):
            with self.subTest(field=field):
                mutated = dict(original.data)
                mutated[field] = value
                self.service.state_store.replace(
                    host_path,
                    mutated,
                    expected_revision=original.revision,
                    operation_id=f"mutate-host-{field}",
                )
                error = self._refusal()
                self.assertEqual("REVIEW-RECEIPT-012", error.code)
                self.assertFalse((self.task_dir / REVIEW_FILE).exists())
                self.service.state_store.replace(
                    host_path,
                    dict(original.data),
                    expected_revision=original.revision + 1,
                    operation_id=f"restore-host-{field}",
                )
                original = self.service.state_store.load(host_path)

    def test_unversioned_note_cannot_hide_current_research_from_handoff(self) -> None:
        research_id = "rtx_research_masked"
        self._research_context(
            research_id,
            evidence=[{"note": "verified", "changedFingerprint": self._fingerprint()}],
        )
        self.service.evidence(research_id, note="additional background")
        error = self._binding_refusal(assignment={"allowed_context": []})
        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn(research_id, error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_signed_version_cannot_bind_or_submit_another_checker(self) -> None:
        self._bound_checker()
        first = self._submit(result="fail")
        self.service.close(CONTEXT_ID)
        second_id = "rtx_review_replacement"
        self.service.initialize(second_id, _context(self.task_dir, runtime_context_id=second_id))
        with self.assertRaises(RuntimeContextError):
            self.service.bind(second_id, "codex_replacement")
        self.assertEqual([first], read_review_receipts(self.task_dir))

    def test_unsigned_closed_checker_can_be_replaced(self) -> None:
        self._bound_checker()
        self.service.close(CONTEXT_ID)
        second_id = self._second_checker()
        self.assertEqual(second_id, self._submit(context_id=second_id)["contextId"])

    def test_reopened_unsigned_checker_cannot_displace_replacement(self) -> None:
        self._bound_checker()
        self.service.close(CONTEXT_ID)
        second_id = self._second_checker()
        self.service.update(CONTEXT_ID, status="active")
        self.assertEqual("REVIEW-RECEIPT-012", self._refusal().code)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())
        self.service.close(CONTEXT_ID)
        self.assertEqual(second_id, self._submit(context_id=second_id)["contextId"])

    def test_reused_host_session_belongs_to_replacement_only(self) -> None:
        self._bound_checker()
        self.service.close(CONTEXT_ID)
        replacement = "rtx_reused_host"
        self.service.initialize(replacement, _context(self.task_dir, runtime_context_id=replacement))
        self.service.bind(replacement, "codex_test_session")
        self.service.update(CONTEXT_ID, status="bound")
        self.assertEqual("REVIEW-RECEIPT-012", self._refusal().code)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())
        self.service.close(CONTEXT_ID)
        self.assertEqual(replacement, self._submit(context_id=replacement)["contextId"])

    def test_research_closed_during_inventory_cannot_escape_handoff(self) -> None:
        self._bound_checker()
        research_id = "rtx_late_research"
        self._research_context(research_id, status="bound")
        inventory = self.service.list_contexts
        fingerprint = self._fingerprint()
        scanned = Event()
        release = Event()
        writing = Event()

        def pause_after_scan(**options):
            contexts = inventory(**options)
            scanned.set()
            if not release.wait(5):
                raise AssertionError("inventory was not released")
            return contexts

        def complete_research():
            writing.set()
            self.service.evidence(research_id, note="new finding", changed_fingerprint=fingerprint)
            self.service.close(research_id)

        with ThreadPoolExecutor(max_workers=2) as executor:
            with mock.patch.object(self.service, "list_contexts", side_effect=pause_after_scan):
                submission = executor.submit(self._refusal)
                try:
                    self.assertTrue(scanned.wait(5))
                    completion = executor.submit(complete_research)
                    self.assertTrue(writing.wait(5))
                    self.assertFalse(completion.done())
                finally:
                    release.set()
                self.assertEqual("REVIEW-RECEIPT-010", submission.result(timeout=5).code)
                completion.result(timeout=5)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())
        self.assertEqual("REVIEW-RECEIPT-010", self._refusal().code)

    def test_signed_version_rejects_late_research_evidence(self) -> None:
        self._bound_checker()
        research_id = "rtx_late_signed_research"
        self._research_context(research_id)
        receipt = self._submit()
        previous = self.service.load(research_id)

        with self.assertRaises(RuntimeContextError):
            self.service.evidence(
                research_id, note="late finding", changed_fingerprint=self._fingerprint()
            )

        self.assertEqual(previous, self.service.load(research_id))
        self.assertEqual([receipt], read_review_receipts(self.task_dir))
        signed_fingerprint = receipt["changedFingerprint"]
        self._advance_version()
        with self.assertRaises(RuntimeContextError):
            self.service.evidence(
                research_id, note="mislabelled old finding", changed_fingerprint=signed_fingerprint
            )
        self.service.evidence(research_id, note="new finding", changed_fingerprint=self._fingerprint())

    def test_host_rebinding_waits_for_receipt_transaction(self) -> None:
        self._bound_checker()
        other_task = self.root / ".cowork-flow" / "tasks" / "other-task"
        other_task.mkdir()
        other_id = "rtx_other_host_owner"
        self.service.initialize(
            other_id,
            _context(other_task, runtime_context_id=other_id, agent_type="cowork-research"),
        )
        inventory = self.service.list_contexts
        scanned = Event()
        release = Event()
        rebinding = Event()

        def pause_after_scan(**options):
            contexts = inventory(**options)
            scanned.set()
            if not release.wait(5):
                raise AssertionError("inventory was not released")
            return contexts

        def rebind():
            rebinding.set()
            return self.service.bind(other_id, "codex_test_session")

        with ThreadPoolExecutor(max_workers=2) as executor:
            with mock.patch.object(self.service, "list_contexts", side_effect=pause_after_scan):
                submission = executor.submit(self._submit)
                try:
                    self.assertTrue(scanned.wait(5))
                    binding = executor.submit(rebind)
                    self.assertTrue(rebinding.wait(5))
                    with self.assertRaises(TimeoutError):
                        binding.result(timeout=0.2)
                finally:
                    release.set()
                receipt = submission.result(timeout=5)
                with self.assertRaises(RuntimeContextError) as rejected:
                    binding.result(timeout=5)
                self.assertEqual("RUNTIME-BIND-001", rejected.exception.code)
        self.assertEqual(CONTEXT_ID, receipt["contextId"])
        self.assertEqual(CONTEXT_ID, self.service.load(CONTEXT_ID)["runtime_context_id"])
        self.assertTrue(self.service.owns_host_session(self.service.load(CONTEXT_ID)))
        self.assertEqual([receipt], read_review_receipts(self.task_dir))

    def test_direct_host_claim_waits_for_receipt_append(self) -> None:
        self._bound_checker()
        append = review_receipt._append_unique_receipt
        appending = Event()
        release = Event()
        claiming = Event()

        def pause_append(*args, **kwargs):
            appending.set()
            if not release.wait(5):
                raise AssertionError("append was not released")
            return append(*args, **kwargs)

        def claim():
            claiming.set()
            with mock.patch.dict(os.environ, {"COWORK_FLOW_CONTEXT_ID": "codex_test_session"}):
                return claim_active_task(self.root, ".cowork-flow/tasks/demo-task")

        with ThreadPoolExecutor(max_workers=2) as executor:
            with mock.patch.object(review_receipt, "_append_unique_receipt", side_effect=pause_append):
                submission = executor.submit(self._submit)
                try:
                    self.assertTrue(appending.wait(5))
                    claim_future = executor.submit(claim)
                    self.assertTrue(claiming.wait(5))
                    with self.assertRaises(TimeoutError):
                        claim_future.result(timeout=0.2)
                finally:
                    release.set()
                receipt = submission.result(timeout=5)
                self.assertIsNotNone(claim_future.result(timeout=5))
        self.assertEqual([receipt], read_review_receipts(self.task_dir))

    def test_closed_checker_bind_cannot_race_a_status_reopen(self) -> None:
        self._bound_checker()
        self.service.close(CONTEXT_ID)
        replacement = self._second_checker()
        load = self.service.load
        loaded = Event()
        release = Event()
        reopening = Event()

        def pause_after_load(context_id):
            context = load(context_id)
            loaded.set()
            if not release.wait(5):
                raise AssertionError("binding was not released")
            return context

        def reopen():
            reopening.set()
            return self.service.update(CONTEXT_ID, status="active")

        with ThreadPoolExecutor(max_workers=2) as executor:
            with mock.patch.object(self.service, "load", side_effect=pause_after_load):
                binding = executor.submit(self.service.bind, CONTEXT_ID, "codex_test_session")
                try:
                    self.assertTrue(loaded.wait(5))
                    update = executor.submit(reopen)
                    self.assertTrue(reopening.wait(5))
                    with self.assertRaises(TimeoutError):
                        update.result(timeout=0.2)
                finally:
                    release.set()
                self.assertIsNone(binding.result(timeout=5))
                update.result(timeout=5)
        self.assertEqual("REVIEW-RECEIPT-012", self._refusal().code)
        self.assertEqual(replacement, self._submit(context_id=replacement)["contextId"])

    def test_open_checker_blocks_replacement_without_binding(self) -> None:
        self._bound_checker()
        second_id = "rtx_review_blocked"
        self.service.initialize(second_id, _context(self.task_dir, runtime_context_id=second_id))
        with self.assertRaises(RuntimeContextError) as caught:
            self.service.bind(second_id, "codex_blocked")
        self.assertEqual("REVIEW-RECEIPT-012", caught.exception.code)
        pending = self.service.load(second_id)
        self.assertEqual("pending", pending["status"])
        self.assertFalse(pending.get("bound_context_key"))
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())
        self.service.close(CONTEXT_ID)
        self.service.bind(second_id, "codex_blocked")
        self.assertEqual(second_id, self._submit(context_id=second_id)["contextId"])

    def test_status_only_close_cannot_replace_checker(self) -> None:
        self._bound_checker()
        self.service.update(CONTEXT_ID, status="closed")
        second_id = "rtx_review_status_only"
        self.service.initialize(second_id, _context(self.task_dir, runtime_context_id=second_id))
        with self.assertRaises(RuntimeContextError) as caught:
            self.service.bind(second_id, "codex_status_only")
        self.assertEqual("REVIEW-RECEIPT-012", caught.exception.code)
        self.service.close(CONTEXT_ID)
        self.service.bind(second_id, "codex_status_only")
        self.assertEqual(second_id, self._submit(context_id=second_id)["contextId"])

    def test_declared_research_can_be_reclosed_before_retry(self) -> None:
        research_id = "rtx_research_retry"
        self._research_context(
            research_id,
            evidence=[{"note": "verified", "changedFingerprint": self._fingerprint()}],
        )
        self._bound_checker(assignment={"allowed_context": [research_id]})
        self.service.update(research_id, status="bound")
        self.assertEqual("REVIEW-RECEIPT-010", self._refusal().code)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())
        self.service.close(research_id)
        receipt = self._submit()
        self.assertEqual(CONTEXT_ID, receipt["contextId"])
        self.assertEqual([receipt], read_review_receipts(self.task_dir))

    def test_preexisting_checkers_cannot_sign_twice_for_one_version(self) -> None:
        self._bound_checker()
        second_id = "rtx_review_preexisting"
        self.service.initialize(second_id, _context(self.task_dir, runtime_context_id=second_id))
        first = self._submit()
        with self.assertRaises(RuntimeContextError):
            self.service.bind(second_id, "codex_preexisting")
        self.assertEqual([first], read_review_receipts(self.task_dir))

    def test_legacy_bound_checker_cannot_submit_a_second_receipt(self) -> None:
        self._bound_checker()
        second_id = "rtx_review_legacy_bound"
        self.service.initialize(
            second_id,
            _context(
                self.task_dir,
                runtime_context_id=second_id,
                status="bound",
                bound_at="2026-12-29T00:00:00Z",
                bound_context_key="codex_legacy",
            ),
        )
        first = self._submit(result="fail")
        error = self._refusal(context_id=second_id)
        self.assertEqual("REVIEW-RECEIPT-012", error.code)
        self.assertEqual([first], read_review_receipts(self.task_dir))

    def _refusal(self, **overrides) -> ReviewReceiptError:
        with self.assertRaises(ReviewReceiptError) as caught:
            self._submit(**overrides)
        return caught.exception

    def test_submit_passes_for_bound_cowork_check(self) -> None:
        self._bound_checker()

        receipt = self._submit()

        self.assertEqual("pass", receipt["result"])
        self.assertEqual(CONTEXT_ID, receipt["contextId"])
        self.assertEqual("cowork-check", receipt["agentType"])
        self.assertEqual(self._fingerprint(), receipt["changedFingerprint"])

    def test_receipt_recorded_in_review_jsonl(self) -> None:
        self._bound_checker()
        self._submit(result="fail")
        self.service.close(CONTEXT_ID)
        self._advance_version()
        second_context_id = self._second_checker()
        self._submit(context_id=second_context_id, result="pass")

        lines = [
            line
            for line in (self.task_dir / REVIEW_FILE).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        records = [json.loads(line) for line in lines]
        self.assertEqual(["fail", "pass"], [record["result"] for record in records])
        self.assertEqual(1, records[0]["schemaVersion"])
        self.assertTrue(records[0]["id"].startswith("rr-"))
        self.assertNotEqual(records[0]["id"], records[1]["id"])

    def test_append_after_unterminated_receipt_preserves_both_signatures(self) -> None:
        self._bound_checker()
        ledger = self.task_dir / REVIEW_FILE
        first = self._submit(findings=[{"note": "first\u2028second"}])
        original = ledger.read_bytes().removesuffix(b"\n")
        ledger.write_bytes(original)

        self.assertEqual("REVIEW-RECEIPT-008", self._refusal().code)
        self.assertEqual(original, ledger.read_bytes())
        self.service.close(CONTEXT_ID)
        self._advance_version()
        second_id = self._second_checker()
        second = self._submit(context_id=second_id, result="fail")

        with self.subTest("separate physical records"):
            self.assertEqual([first, second], read_review_receipts(self.task_dir))
            self.assertTrue(ledger.read_bytes().startswith(original + b"\n"))
        error = self._refusal(context_id=second_id, result="pass")
        self.assertEqual("REVIEW-RECEIPT-008", error.code)
        self.assertEqual([first, second], read_review_receipts(self.task_dir))

    def test_submit_rejects_second_receipt_for_same_context(self) -> None:
        self._bound_checker()

        self._submit(result="fail")
        with self.assertRaises(ReviewReceiptError) as caught:
            self._submit(result="pass")

        self.assertEqual("REVIEW-RECEIPT-008", caught.exception.code)
        self.assertIn("already submitted", caught.exception.detail)
        records = [
            json.loads(line)
            for line in (self.task_dir / REVIEW_FILE).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.assertEqual(1, len(records))
        self.assertEqual("fail", records[0]["result"])

    def test_submit_rejects_a_stale_changed_fingerprint(self) -> None:
        self._bound_checker()

        with self.assertRaises(ReviewReceiptError) as caught:
            self._submit(changed_fingerprint="stale-fingerprint")

        self.assertEqual("REVIEW-RECEIPT-009", caught.exception.code)
        self.assertIn("fingerprint", caught.exception.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_submit_rejects_research_context_reclosed_by_status_only(self) -> None:
        research_id = "rtx_research_reopened"
        self._research_context(
            research_id,
            evidence=[
                {"note": "observation", "changedFingerprint": self._fingerprint()}
            ],
        )
        self.service.update(research_id, status="bound")
        self.service.update(research_id, status="closed")
        error = self._binding_refusal(
            assignment={"allowed_context": [{"file": research_id}]}
        )

        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn("closed", error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_submit_rejects_an_open_declared_research_context(self) -> None:
        research_id = "rtx_research_open"
        self._research_context(
            research_id,
            status="bound",
            evidence=[
                {"note": "observation", "changedFingerprint": self._fingerprint()}
            ],
        )
        error = self._binding_refusal(assignment={"allowed_context": [{"file": research_id}]})
        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn("closed", error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_submit_rejects_research_context_closed_without_closed_at(self) -> None:
        research_id = "rtx_research_status_only"
        self._research_context(
            research_id,
            status="bound",
            evidence=[
                {"note": "observation", "changedFingerprint": self._fingerprint()}
            ],
        )
        self.service.update(research_id, status="closed")
        error = self._binding_refusal(assignment={"allowed_context": [{"file": research_id}]})
        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn("closed", error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_undeclared_research_blocks_fail_until_really_closed(self) -> None:
        self._bound_checker()
        research_id = "rtx_planning"
        self._research_context(research_id, status="bound")

        error = self._refusal(result="fail")

        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn(research_id, error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())
        self.service.close(research_id)
        receipt = self._submit(result="fail")
        self.assertEqual([receipt], read_review_receipts(self.task_dir))

    def test_implementation_blocks_pass_until_really_closed(self) -> None:
        self._bound_checker()
        implement_id = "rtx_implement"
        self.service.initialize(
            implement_id,
            _context(
                self.task_dir.relative_to(self.root),
                runtime_context_id=implement_id,
                agent_type="cowork-implement",
                role="cowork-implement",
            ),
        )
        self.service.bind(implement_id, "codex_implement")

        error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn(implement_id, error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())
        self.service.close(implement_id)
        receipt = self._submit()
        self.assertEqual([receipt], read_review_receipts(self.task_dir))

    def test_undeclared_status_only_closure_does_not_allow_submission(self) -> None:
        self._bound_checker()
        research_id = "rtx_status_only"
        self._research_context(research_id, status="bound")
        self.service.update(research_id, status="closed")

        error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn(research_id, error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_open_work_for_other_tasks_does_not_block_submission(self) -> None:
        self._bound_checker()
        other_task = self.task_dir.with_name("other-task")
        other_task.mkdir()
        for role in ("cowork-research", "cowork-implement"):
            context_id = f"rtx_other_{role}"
            self.service.initialize(
                context_id,
                _context(other_task, runtime_context_id=context_id, agent_type=role, role=role),
            )
            self.service.bind(context_id, f"codex_{role}")

        receipt = self._submit()

        self.assertEqual([receipt], read_review_receipts(self.task_dir))

    def test_submit_rejects_missing_declared_research_context(self) -> None:
        research_id = "rtx_research_missing"
        error = self._binding_refusal(
            assignment={"allowed_context": [{"file": research_id}]}
        )

        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn("does not exist", error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_submit_rejects_declared_research_for_another_task(self) -> None:
        research_id = "rtx_research_other_task"
        other_task = self.root / ".cowork-flow" / "tasks" / "other-task"
        other_task.mkdir(parents=True)
        self.service.initialize(
            research_id,
            _context(
                other_task,
                runtime_context_id=research_id,
                agent_type="cowork-research",
                role="cowork-research",
                evidence=[
                    {"note": "other task", "changedFingerprint": self._fingerprint()}
                ],
            ),
        )
        self.service.bind(research_id, "research_other_task")
        self.service.close(research_id)
        error = self._binding_refusal(
            assignment={"allowed_context": [{"file": research_id}]}
        )

        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn("not bound to this task", error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_submit_rejects_declared_context_with_wrong_role(self) -> None:
        research_id = "rtx_research_wrong_role"
        self.service.initialize(
            research_id,
            _context(
                self.task_dir,
                runtime_context_id=research_id,
                agent_type="cowork-implement",
                role="cowork-implement",
                evidence=[
                    {"note": "wrong role", "changedFingerprint": self._fingerprint()}
                ],
            ),
        )
        self.service.bind(research_id, "research_wrong_role")
        self.service.close(research_id)
        error = self._binding_refusal(
            assignment={"allowed_context": [{"file": research_id}]}
        )

        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn("cowork-research", error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_submit_rejects_unbound_declared_research_context(self) -> None:
        research_id = "rtx_research_unbound"
        self.service.initialize(
            research_id,
            _context(
                self.task_dir,
                runtime_context_id=research_id,
                agent_type="cowork-research",
                role="cowork-research",
                status="active",
                evidence=[
                    {"note": "unbound", "changedFingerprint": self._fingerprint()}
                ],
            ),
        )
        error = self._binding_refusal(
            assignment={"allowed_context": [{"file": research_id}]}
        )

        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn("never bound", error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_submit_rejects_declared_research_without_evidence(self) -> None:
        research_id = "rtx_research_empty"
        self._research_context(research_id, evidence=[])
        error = self._binding_refusal(
            assignment={"allowed_context": [{"file": research_id}]}
        )

        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn("no evidence", error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_submit_rejects_declared_research_with_stale_only_evidence(self) -> None:
        research_id = "rtx_research_stale_only"
        self._research_context(
            research_id,
            evidence=[{"note": "stale", "changedFingerprint": "old"}],
        )
        error = self._binding_refusal(
            assignment={"allowed_context": [{"file": research_id}]}
        )

        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn("fingerprint", error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_submit_rejects_non_utf8_or_nonstandard_findings_without_writing(self) -> None:
        self._bound_checker()
        ledger = self.task_dir / REVIEW_FILE
        invalid = (
            [{"clause": "AC-001", "command": float("nan")}],
            [{"clause": "AC-001", "command": float("inf")}],
            [{"clause": "AC-001", "command": float("-inf")}],
            [{"clause": "AC-001", "command": "\ud800"}],
        )

        for findings in invalid:
            with self.subTest(findings=repr(findings)):
                error = self._refusal(findings=findings)
                self.assertEqual("REVIEW-RECEIPT-006", error.code)
                self.assertFalse(ledger.exists())
                self.assertEqual([], list((self.root / ".cowork-flow").rglob("*.tmp")))

    def test_submit_rejects_research_evidence_without_matching_fingerprint(self) -> None:
        research_id = "rtx_research_old"
        self._research_context(
            research_id,
            evidence=[{"note": "old observation", "changedFingerprint": "old"}],
        )
        error = self._binding_refusal(
            assignment={"allowed_context": [{"file": research_id}]}
        )
        self.assertEqual("REVIEW-RECEIPT-010", error.code)
        self.assertIn("fingerprint", error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_submit_accepts_closed_research_with_current_evidence(self) -> None:
        research_id = "rtx_research_ready"
        fingerprint = self._fingerprint()
        self._research_context(
            research_id,
            evidence=[{"note": "ready observation", "changedFingerprint": fingerprint}],
        )
        self._bound_checker(
            assignment={"allowed_context": [{"file": research_id}]}
        )

        receipt = self._submit()

        self.assertEqual("pass", receipt["result"])

    def test_submit_rejects_unreadable_review_ledger(self) -> None:
        self._bound_checker()
        path = self.task_dir / REVIEW_FILE
        real_read_text = Path.read_text

        def read_text(target: Path, *args: object, **kwargs: object) -> str:
            if target == path:
                raise OSError("denied")
            return real_read_text(target, *args, **kwargs)

        with mock.patch.object(Path, "read_text", new=read_text):
            with self.assertRaises(ReviewReceiptError) as caught:
                self._submit()

        self.assertEqual("REVIEW-RECEIPT-011", caught.exception.code)
        self.assertIn("ledger", caught.exception.detail)

    def test_unreadable_ledger_fails_closed_without_receipt(self) -> None:
        self._bound_checker()
        ledger = self.task_dir / REVIEW_FILE
        broken = (
            b'\xff\xfe{"contextId":"rtx_raw_bytes","result":"pass",'
            b'"changedFingerprint":"abc"}\n'
        )
        ledger.write_bytes(broken)

        self.assertEqual([], read_review_receipts(self.task_dir))

        error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-011", error.code)
        self.assertIn("ledger", error.detail)
        self.assertEqual(broken, ledger.read_bytes())

    def test_unwritable_review_ledger_returns_stable_error_without_receipt(
        self,
    ) -> None:
        self._bound_checker()
        ledger = self.task_dir / REVIEW_FILE
        real_open = Path.open

        def open_path(target: Path, *args: object, **kwargs: object):
            mode = args[0] if args else kwargs.get("mode")
            if target == ledger and mode == "ab":
                raise OSError("disk full")
            return real_open(target, *args, **kwargs)

        with mock.patch.object(Path, "open", new=open_path):
            error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-011", error.code)
        self.assertIn("could not be written", error.detail)
        self.assertFalse(ledger.exists())

    def test_submit_returns_lock_error_without_consuming_receipt(self) -> None:
        self._bound_checker()
        path = self.task_dir / REVIEW_FILE
        store = self.service.state_store
        blocked_store = type(store)(lock_timeout_seconds=0.01, lock_poll_seconds=0.001)
        blocked_service = RuntimeContextService(self.root, state_store=blocked_store)

        with store.lock(path):
            with self.assertRaises(ReviewReceiptError) as caught:
                submit_review_receipt(
                    blocked_service,
                    self.task_dir,
                    context_id=CONTEXT_ID,
                    result="pass",
                    findings=[],
                    changed_fingerprint=self._fingerprint(),
                )

        self.assertEqual("REVIEW-RECEIPT-011", caught.exception.code)
        self.assertIn("STATE-LOCK-001", caught.exception.detail)
        self.assertFalse(path.exists())

    def test_submit_succeeds_on_retry_after_lock_rejection(self) -> None:
        self._bound_checker()
        path = self.task_dir / REVIEW_FILE
        store = self.service.state_store
        blocked_store = type(store)(lock_timeout_seconds=0.01, lock_poll_seconds=0.001)
        blocked_service = RuntimeContextService(self.root, state_store=blocked_store)

        with store.lock(path):
            with self.assertRaises(ReviewReceiptError) as caught:
                submit_review_receipt(
                    blocked_service,
                    self.task_dir,
                    context_id=CONTEXT_ID,
                    result="pass",
                    findings=[],
                    changed_fingerprint=self._fingerprint(),
                )
        self.assertEqual("REVIEW-RECEIPT-011", caught.exception.code)

        receipt = self._submit()

        self.assertEqual("pass", receipt["result"])
        self.assertEqual(1, len(read_review_receipts(self.task_dir)))

    def test_submit_succeeds_on_retry_after_stale_fingerprint_rejection(self) -> None:
        self._bound_checker()

        with self.assertRaises(ReviewReceiptError) as caught:
            self._submit(changed_fingerprint="stale-fingerprint")
        self.assertEqual("REVIEW-RECEIPT-009", caught.exception.code)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

        receipt = self._submit()

        self.assertEqual("pass", receipt["result"])
        self.assertEqual(1, len(read_review_receipts(self.task_dir)))

    def test_read_receipts_keeps_u2028_inside_one_physical_jsonl_record(self) -> None:
        record = {
            "schemaVersion": 1,
            "id": "rr-u2028",
            "result": "pass",
            "findings": [{"note": "first\u2028second"}],
            "changedFingerprint": "fingerprint",
        }
        (self.task_dir / REVIEW_FILE).write_text(
            json.dumps(record, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        receipts = read_review_receipts(self.task_dir)

        self.assertEqual(1, len(receipts))
        self.assertEqual("first\u2028second", receipts[0]["findings"][0]["note"])

    def test_read_receipts_skips_ambiguous_or_non_utf8_ledger_lines(self) -> None:
        valid = {"id": "rr-valid", "result": "pass", "changedFingerprint": "abc"}
        malformed = (
            '{"id":"rr-dup","result":"fail","result":"pass","changedFingerprint":"abc"}',
            '{"id":"rr-surrogate","result":"pass","changedFingerprint":"abc","findings":[{"note":"\\ud800"}]}',
            '{"id":"rr-nan","result":"pass","changedFingerprint":"abc","findings":NaN}',
            '{"id":"rr-infinite","result":"pass","changedFingerprint":"abc","findings":1e999}',
            "\x0b" + json.dumps(valid),
            "[" * 3000 + "]" * 3000,
        )
        (self.task_dir / REVIEW_FILE).write_text(
            json.dumps(valid) + "\n" + "\n".join(malformed) + "\n",
            encoding="utf-8",
        )

        self.assertEqual([valid], read_review_receipts(self.task_dir))

    def test_read_receipts_still_accepts_json_whitespace_padding(self) -> None:
        valid = {"id": "rr-valid", "result": "pass", "changedFingerprint": "abc"}
        (self.task_dir / REVIEW_FILE).write_text(
            "\t " + json.dumps(valid) + " \t\r\n",
            encoding="utf-8",
        )

        self.assertEqual([valid], read_review_receipts(self.task_dir))

    def test_malformed_ledger_records_do_not_consume_signing_right(self) -> None:
        self._bound_checker()
        ledger = self.task_dir / REVIEW_FILE
        malformed = (
            '{"contextId":"%s","result":"fail","result":"pass","changedFingerprint":"abc"}'
            % CONTEXT_ID,
            '{"contextId":"%s","result":"pass","changedFingerprint":"abc","findings":[{"note":"\\ud800"}]}'
            % CONTEXT_ID,
            '{"contextId":"%s","result":"pass","changedFingerprint":"abc","findings":Infinity}'
            % CONTEXT_ID,
            '{"contextId":"%s","result":"pass","changedFingerprint":"abc","findings":1e999}'
            % CONTEXT_ID,
            "\x0b" + json.dumps(
                {
                    "contextId": CONTEXT_ID,
                    "result": "pass",
                    "changedFingerprint": "abc",
                }
            ),
        )
        ledger.write_text("\n".join(malformed) + "\n", encoding="utf-8")

        self.assertEqual([], read_review_receipts(self.task_dir))
        receipt = self._submit()
        self.assertEqual([receipt], read_review_receipts(self.task_dir))
        self.assertEqual("REVIEW-RECEIPT-008", self._refusal().code)

    def test_duplicate_check_uses_normalized_context_id(self) -> None:
        self._bound_checker()
        ledger = self.task_dir / REVIEW_FILE
        ledger.write_text(
            json.dumps(
                {
                    "contextId": f"  {CONTEXT_ID}  ",
                    "result": "fail",
                    "changedFingerprint": "abc",
                }
            )
            + "\n",
            encoding="utf-8",
        )

        error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-008", error.code)
        self.assertEqual(1, len(read_review_receipts(self.task_dir)))

    def test_fingerprint_change_during_validation_blocks_submission(self) -> None:
        self._bound_checker()
        anchor = self.task_dir / "decision-anchor.md"
        real_list_contexts = RuntimeContextService.list_contexts

        def list_contexts_then_drift(service, *args, **kwargs):
            contexts = real_list_contexts(service, *args, **kwargs)
            anchor.write_text("## Goal\nDrifted while validating\n", encoding="utf-8")
            return contexts

        with mock.patch.object(
            RuntimeContextService,
            "list_contexts",
            new=list_contexts_then_drift,
        ):
            error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-009", error.code)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_fingerprint_change_while_reading_ledger_blocks_submission(self) -> None:
        self._bound_checker()
        anchor = self.task_dir / "decision-anchor.md"
        ledger = self.task_dir / REVIEW_FILE
        ledger.write_text(
            json.dumps(
                {
                    "contextId": "rtx_someone_else",
                    "result": "fail",
                    "changedFingerprint": "abc",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        before = ledger.read_bytes()
        real_read_text = Path.read_text

        def read_text_then_drift(target: Path, *args: object, **kwargs: object) -> str:
            text = real_read_text(target, *args, **kwargs)
            if target == ledger:
                anchor.write_text("## Goal\nDrifted after ledger read\n", encoding="utf-8")
            return text

        with mock.patch.object(Path, "read_text", new=read_text_then_drift):
            error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-009", error.code)
        self.assertEqual(before, ledger.read_bytes())

    def test_whole_record_replace_cannot_carry_or_mint_close_marker(self) -> None:
        self._bound_checker()
        self.service.close(CONTEXT_ID)
        closed = self.service.load(CONTEXT_ID)
        marker = closed["closed_at"]
        self.assertTrue(marker.strip())

        reopened = dict(closed, status="bound")
        after_reopen = self.service.replace(CONTEXT_ID, reopened)
        self.assertEqual("bound", after_reopen["status"])
        self.assertIsNone(after_reopen["closed_at"])

        self.assertTrue(self.service.close(CONTEXT_ID))
        forged = dict(closed, status="closed", closed_at="2099-01-01T00:00:00Z")
        after_forge = self.service.replace(CONTEXT_ID, forged)
        self.assertEqual("closed", after_forge["status"])
        self.assertIsNone(after_forge["closed_at"])
        self.assertEqual("REVIEW-RECEIPT-005", self._refusal().code)

        reclosed = self.service.replace(CONTEXT_ID, dict(closed))
        self.assertEqual("closed", reclosed["status"])
        self.assertIsNone(reclosed["closed_at"])

    def test_whole_record_replace_keeps_only_a_genuine_same_close_marker(self) -> None:
        self._bound_checker()
        self.service.close(CONTEXT_ID)
        closed = self.service.load(CONTEXT_ID)
        marker = closed["closed_at"]
        self.assertTrue(marker.strip())

        idempotent = self.service.replace(CONTEXT_ID, dict(closed))
        self.assertEqual("closed", idempotent["status"])
        self.assertEqual(marker, idempotent["closed_at"])
        self.assertEqual(marker, self.service.load(CONTEXT_ID)["closed_at"])

        reopened = self.service.replace(CONTEXT_ID, dict(closed, status="bound"))
        self.assertEqual("bound", reopened["status"])
        self.assertIsNone(reopened["closed_at"])

        stale = self.service.replace(CONTEXT_ID, dict(closed))
        self.assertEqual("closed", stale["status"])
        self.assertIsNone(stale["closed_at"])

    def test_two_processes_competing_for_one_context_write_one_receipt(self) -> None:
        self._bound_checker()
        receipt = self._compete_for_receipt([CONTEXT_ID, CONTEXT_ID], "REVIEW-RECEIPT-008")
        self.assertEqual(CONTEXT_ID, receipt["contextId"])

    def test_legacy_checkers_compete_for_one_version(self) -> None:
        self._bound_checker()
        second_id = "rtx_review_legacy_competitor"
        self.service.initialize(
            second_id,
            _context(
                self.task_dir,
                runtime_context_id=second_id,
                status="bound",
                bound_at="2026-12-29T00:00:00Z",
                bound_context_key="codex_legacy_competitor",
            ),
        )
        self.service.state_store.replace(
            self.service._session_path("codex_legacy_competitor"),
            {"runtime_context_id": second_id, "status": "bound"},
            expected_revision=0,
            operation_id="seed-legacy-host",
        )
        self.assertTrue(self.service.owns_host_session(self.service.load(CONTEXT_ID)))
        self.assertTrue(self.service.owns_host_session(self.service.load(second_id)))
        receipt = self._compete_for_receipt([CONTEXT_ID, second_id], "REVIEW-RECEIPT-012")
        self.assertIn(receipt["contextId"], (CONTEXT_ID, second_id))
        self.assertEqual("pass", receipt["result"])

    def _compete_for_receipt(self, context_ids: list[str], refusal_code: str) -> dict:
        fingerprint = self._fingerprint()
        script = """
import json
import sys
from pathlib import Path
from services.review_receipt import ReviewReceiptError, submit_review_receipt
from services.workflow_runtime import RuntimeContextService

root = Path(sys.argv[1])
task_dir = Path(sys.argv[2])
try:
    receipt = submit_review_receipt(
        RuntimeContextService(root),
        task_dir,
        context_id=sys.argv[3],
        result="pass",
        findings=[],
        changed_fingerprint=sys.argv[4],
    )
except ReviewReceiptError as error:
    print(json.dumps({"code": error.code, "detail": error.detail}))
    raise SystemExit(1)
print(json.dumps(receipt, ensure_ascii=False))
"""
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(SCRIPTS)
        commands = [
            subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    "-c",
                    script,
                    str(self.root),
                    str(self.task_dir),
                    context_id,
                    fingerprint,
                ],
                cwd=self.root,
                env=environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
            )
            for context_id in context_ids
        ]
        results = [process.communicate(timeout=10) for process in commands]

        self.assertEqual([0, 1], sorted(process.returncode for process in commands))
        self.assertTrue(all(not stderr for _, stderr in results))
        loser = next(
            output for process, (output, _stderr) in zip(commands, results)
            if process.returncode == 1
        )
        refusal = json.loads(loser)
        self.assertEqual(refusal_code, refusal["code"])
        records = read_review_receipts(self.task_dir)
        self.assertEqual(1, len(records))
        self.assertIn(records[0]["contextId"], context_ids)
        winner = next(
            output for process, (output, _stderr) in zip(commands, results)
            if process.returncode == 0
        )
        self.assertEqual(json.loads(winner), records[0])
        physical = [
            line
            for line in (self.task_dir / REVIEW_FILE).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.assertEqual(1, len(physical))
        self.assertEqual(json.loads(physical[0]), records[0])
        return records[0]

    def test_submit_rejects_unknown_context(self) -> None:
        error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-001", error.code)

    def test_submit_rejects_main_session(self) -> None:
        self._bound_checker(scope="session")

        error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-002", error.code)

    def test_submit_rejects_implement_agent(self) -> None:
        self._bound_checker(agent_type="cowork-implement")

        error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-003", error.code)

    def test_submit_rejects_research_agent_without_writing_receipt(self) -> None:
        self._bound_checker(
            agent_type="cowork-research",
            role="cowork-research",
        )

        error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-003", error.code)
        self.assertIn("cowork-check", error.detail)
        self.assertIn("cowork-research", error.detail)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    def test_submit_rejects_wrong_task(self) -> None:
        other = self.root / ".cowork-flow" / "tasks" / "other-task"
        other.mkdir(parents=True)
        self._bound_checker(task_dir=str(other))

        error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-004", error.code)

    def test_submit_rejects_unbound_context(self) -> None:
        self.service.initialize(CONTEXT_ID, _context(self.task_dir))

        error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-005", error.code)

    def test_checker_status_update_cannot_replace_binding(self) -> None:
        self.service.initialize(CONTEXT_ID, _context(self.task_dir))
        for status in ("active", "bound"):
            self.service.update(CONTEXT_ID, status=status)
            error = self._refusal()
            self.assertEqual("REVIEW-RECEIPT-005", error.code, status)
            self.assertFalse((self.task_dir / REVIEW_FILE).exists())

        self.service.bind(CONTEXT_ID, "codex_test_session")
        self.service.update(CONTEXT_ID, status="active")
        receipt = self._submit()
        self.assertEqual([receipt], read_review_receipts(self.task_dir))

    def test_submit_rejects_closed_context(self) -> None:
        self._bound_checker()
        self.service.close(CONTEXT_ID)

        error = self._refusal()

        self.assertEqual("REVIEW-RECEIPT-005", error.code)

    def test_submit_accepts_repo_relative_task_dir(self) -> None:
        relative = self.task_dir.relative_to(self.root).as_posix()
        self._bound_checker(task_dir=relative)

        receipt = self._submit()

        self.assertEqual("pass", receipt["result"])

    def test_submit_rejects_invalid_payload(self) -> None:
        self._bound_checker()

        self.assertEqual("REVIEW-RECEIPT-006", self._refusal(result="maybe").code)
        self.assertEqual(
            "REVIEW-RECEIPT-006",
            self._refusal(changed_fingerprint="   ").code,
        )
        self.assertEqual(
            "REVIEW-RECEIPT-006",
            self._refusal(findings="not-a-list").code,
        )

    def test_non_object_finding_does_not_consume_signature(self) -> None:
        self._bound_checker()

        error = self._refusal(findings=[{"clause": "AC-002"}, "not an object"])

        self.assertEqual("REVIEW-RECEIPT-006", error.code)
        self.assertFalse((self.task_dir / REVIEW_FILE).exists())
        receipt = self._submit()
        self.assertEqual([receipt], read_review_receipts(self.task_dir))

    def test_nothing_is_written_when_a_receipt_is_refused(self) -> None:
        self._bound_checker(agent_type="cowork-implement")

        self._refusal()

        self.assertFalse((self.task_dir / REVIEW_FILE).exists())

    # -- submitter binding (AC-102) -------------------------------------

    def test_submit_records_declared_when_the_host_offers_no_session_key(
        self,
    ) -> None:
        self._bound_checker()

        receipt = self._submit()

        self.assertEqual("declared", receipt["bindingEvidence"])

    def test_submit_records_session_key_when_it_matches_the_bound_key(
        self,
    ) -> None:
        self._bound_checker()

        receipt = self._submit(session_context_key="codex_test_session")

        self.assertEqual("session-key", receipt["bindingEvidence"])

    def test_submit_rejects_a_session_other_than_the_bound_one(self) -> None:
        self._bound_checker()

        error = self._refusal(session_context_key="codex_other_session")

        self.assertEqual("REVIEW-RECEIPT-007", error.code)
        self.assertIn("codex_other_session", error.detail)
        self.assertIn("codex_test_session", error.detail)

    # -- runtime binding facts (AC-101) ---------------------------------

    def test_binding_issue_flags_a_context_that_does_not_exist(self) -> None:
        self._bound_checker()

        reason = receipt_binding_issue(
            self.root, self.task_dir, {"contextId": "rtx_never_dispatched"}
        )

        self.assertIsNotNone(reason)
        self.assertIn("does not exist", reason)
        self.assertEqual(
            "runtime context 'rtx_never_dispatched' does not exist",
            reason,
        )

    def test_binding_issue_flags_a_context_never_bound_to_a_session(self) -> None:
        self.service.initialize(
            CONTEXT_ID, _context(self.task_dir, status="active")
        )

        reason = receipt_binding_issue(
            self.root, self.task_dir, {"contextId": CONTEXT_ID}
        )

        self.assertIsNotNone(reason)
        self.assertIn("never bound", reason)
        self.assertEqual(
            f"runtime context {CONTEXT_ID!r} was never bound to a host session, "
            "so no checker is known to have run",
            reason,
        )

    def test_binding_issue_flags_a_context_bound_to_another_task(self) -> None:
        other = self.root / ".cowork-flow" / "tasks" / "other-task"
        other.mkdir(parents=True)
        self._bound_checker(task_dir=str(other))

        reason = receipt_binding_issue(
            self.root, self.task_dir, {"contextId": CONTEXT_ID}
        )

        self.assertIsNotNone(reason)
        self.assertIn("not bound to this task", reason)
        self.assertEqual(
            f"runtime context {CONTEXT_ID!r} is not bound to this task",
            reason,
        )

    def test_binding_issue_accepts_a_checker_closed_after_the_review(self) -> None:
        self._bound_checker()
        self.service.close(CONTEXT_ID)

        reason = receipt_binding_issue(
            self.root, self.task_dir, {"contextId": CONTEXT_ID}
        )

        self.assertIsNone(reason)

    def test_binding_issue_flags_a_non_checker_context(self) -> None:
        self._bound_checker(agent_type="cowork-implement")

        reason = receipt_binding_issue(
            self.root, self.task_dir, {"contextId": CONTEXT_ID}
        )

        self.assertIsNotNone(reason)
        self.assertIn("cowork-check", reason)
        self.assertEqual(
            f"runtime context {CONTEXT_ID!r} is not a cowork-check context",
            reason,
        )


class ReviewIncrementalHandoffTest(unittest.TestCase):
    """Reviewed-file snapshots and prior-fail handoff stay current and bounded."""

    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name)
        self.task_dir = (
            self.root / ".cowork-flow" / "tasks" / "01-02-incremental"
        )
        self.task_dir.mkdir(parents=True)
        (self.root / ".gitignore").write_text(
            ".cowork-flow/\n", encoding="utf-8"
        )
        for relative, text in (
            ("src/app.py", "amount = 1\n"),
            ("src/same.py", "label = 'same'\n"),
            ("src/removed.py", "obsolete = True\n"),
        ):
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self._git("init")
        self._git("config", "user.name", "Review Test")
        self._git("config", "user.email", "review@example.com")
        self._git("add", "-A")
        self._git("commit", "-m", "baseline")
        self.baseline = self._git("rev-parse", "HEAD").strip()
        self._write_task_meta(self.baseline)
        (self.task_dir / "decision-anchor.md").write_text(
            "## 目标\n\nKeep review provenance.\n\n"
            "## 验收标准\n\n- [ ] AC-001: first behavior\n",
            encoding="utf-8",
        )
        (self.task_dir / "implement.jsonl").write_text(
            '{"type":"file","file":"src/app.py","reason":"behavior"}\n',
            encoding="utf-8",
        )
        self._mutate_round_one()
        self.service = RuntimeContextService(self.root)

    def _git(self, *args: str) -> str:
        environment = os.environ.copy()
        for key in list(environment):
            if key.startswith("GIT_CONFIG_"):
                environment.pop(key)
        result = subprocess.run(
            ["git", *args],
            cwd=self.root,
            env=environment,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(
            0,
            result.returncode,
            msg=f"git {' '.join(args)} failed:\n{result.stdout}\n{result.stderr}",
        )
        return result.stdout

    def _write_task_meta(self, baseline: str) -> None:
        (self.task_dir / "task.json").write_text(
            json.dumps(
                {
                    "name": "01-02-incremental",
                    "status": "in_progress",
                    "dev_type": "backend",
                    "meta": {
                        "baselineCommit": baseline,
                        "gateProfile": "strict",
                    },
                }
            ),
            encoding="utf-8",
        )

    def _mutate_round_one(self) -> None:
        (self.root / "src" / "app.py").write_text(
            "amount = 2\n", encoding="utf-8"
        )
        (self.root / "src" / "same.py").write_text(
            "label = 'changed'\n", encoding="utf-8"
        )
        (self.root / "src" / "removed.py").unlink()

    def _digest(self, relative: str) -> str:
        target = self.root / relative
        if not target.exists():
            return "absent"
        return hashlib.sha256(target.read_bytes()).hexdigest()[:16]

    def _checker_context(self, context_id: str, host_key: str) -> None:
        self.service.initialize(
            context_id,
            _context(
                self.task_dir,
                runtime_context_id=context_id,
                assignment={"allowed_context": []},
            ),
        )
        self.service.bind(context_id, host_key)

    def _sign_current(
        self,
        *,
        result: str,
        findings: list[dict] | None = None,
        context_id: str = CONTEXT_ID,
        host_key: str = "codex_test_session",
    ) -> dict:
        self._checker_context(context_id, host_key)
        receipt = submit_review_receipt(
            self.service,
            self.task_dir,
            context_id=context_id,
            result=result,
            findings=findings
            if findings is not None
            else [{"clause": "AC-001", "resolution": "open defect"}],
            changed_fingerprint=compute_change_fingerprint(
                self.root, self.task_dir
            ),
        )
        self.service.close(context_id)
        return receipt

    def _append_legacy_receipt(
        self, context_id: str, fingerprint: str, reviewed_files=None
    ) -> dict:
        """Append a complete legacy-shaped row to exercise degraded handoff.

        The plain ledger cannot authenticate which process appended a fully
        structured row; the documented ceiling still requires the named
        checker context to have been genuinely bound for this task.
        """
        record = {
            "schemaVersion": 1,
            "id": "rr-legacy123456",
            "result": "fail",
            "findings": [{"clause": "AC-001", "resolution": "legacy failure"}],
            "changedFingerprint": fingerprint,
            "submittedAt": "2027-01-02T00:00:00Z",
            "contextId": context_id,
            "agentType": "cowork-check",
            "bindingEvidence": "declared",
        }
        if reviewed_files is not None:
            record["reviewedFiles"] = reviewed_files
        with (self.task_dir / REVIEW_FILE).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def test_formal_receipt_records_reviewed_files_snapshot(self) -> None:
        before = compute_change_fingerprint(self.root, self.task_dir)
        receipt = self._sign_current(result="fail")

        expected = {
            "src/app.py": self._digest("src/app.py"),
            "src/same.py": self._digest("src/same.py"),
            "src/removed.py": "absent",
        }
        self.assertEqual(expected, receipt["reviewedFiles"])
        self.assertEqual([receipt], read_review_receipts(self.task_dir))
        self.assertEqual(before, compute_change_fingerprint(self.root, self.task_dir))
        self.assertEqual(before, receipt["changedFingerprint"])

    def test_capture_review_state_returns_matching_fingerprint_and_files(self) -> None:
        fingerprint, files, degraded = capture_review_state(
            self.root, self.task_dir
        )

        self.assertFalse(degraded)
        self.assertEqual(
            compute_change_fingerprint(self.root, self.task_dir), fingerprint
        )
        self.assertEqual(self._digest("src/app.py"), files["src/app.py"])
        self.assertEqual("absent", files["src/removed.py"])

    def test_write_validation_rejects_snapshot_mismatch_for_same_fingerprint(self) -> None:
        fingerprint = compute_change_fingerprint(self.root, self.task_dir)
        _, files, _ = capture_review_state(self.root, self.task_dir)
        stale = dict(files)
        stale["src/app.py"] = "0" * 16

        review_receipt._validate_current_review_state(
            self.root, self.task_dir, fingerprint, files
        )
        with self.assertRaises(ReviewReceiptError) as caught:
            review_receipt._validate_current_review_state(
                self.root, self.task_dir, fingerprint, stale
            )
        self.assertEqual("REVIEW-RECEIPT-009", caught.exception.code)

    def test_build_incremental_review_reports_prior_fail_and_repair_delta(self) -> None:
        first = self._sign_current(result="fail")
        (self.root / "src" / "app.py").write_text(
            "amount = 3\n", encoding="utf-8"
        )
        (self.root / "src" / "extra.py").write_text(
            "new = True\n", encoding="utf-8"
        )
        (self.root / "src" / "removed.py").write_text(
            "obsolete = True\n", encoding="utf-8"
        )
        current = compute_change_fingerprint(self.root, self.task_dir)

        previous = build_incremental_review(self.root, self.task_dir)

        self.assertIsNotNone(previous)
        self.assertEqual(first["id"], previous["receiptId"])
        self.assertEqual(first["changedFingerprint"], previous["changedFingerprint"])
        self.assertEqual(current, previous["currentFingerprint"])
        self.assertEqual(first["findings"], previous["findings"])
        self.assertEqual(first["reviewedFiles"], previous["reviewedFiles"])
        self.assertTrue(previous["snapshotAvailable"])
        self.assertFalse(previous["fullReviewRequired"])
        self.assertEqual(["src/app.py"], previous["changedPaths"])
        self.assertEqual(["src/same.py"], previous["unchangedPaths"])
        self.assertEqual(["src/extra.py"], previous["addedPaths"])
        self.assertEqual(["src/removed.py"], previous["removedPaths"])

    def test_build_incremental_review_degrades_legacy_receipt_without_inventing_delta(self) -> None:
        context_id = "rtx_legacy_checker"
        self._checker_context(context_id, "codex_legacy_checker")
        old_fingerprint = compute_change_fingerprint(self.root, self.task_dir)
        self._append_legacy_receipt(context_id, old_fingerprint)
        self.service.close(context_id)
        (self.root / "src" / "app.py").write_text(
            "amount = 4\n", encoding="utf-8"
        )

        previous = build_incremental_review(self.root, self.task_dir)

        self.assertIsNotNone(previous)
        self.assertEqual("rr-legacy123456", previous["receiptId"])
        self.assertEqual(old_fingerprint, previous["changedFingerprint"])
        self.assertFalse(previous["snapshotAvailable"])
        self.assertTrue(previous["fullReviewRequired"])
        self.assertIsNone(previous["reviewedFiles"])
        for key in (
            "changedPaths",
            "unchangedPaths",
            "addedPaths",
            "removedPaths",
        ):
            self.assertNotIn(key, previous)

    def test_build_incremental_review_rejects_invalid_or_foreign_receipts(self) -> None:
        fingerprint = compute_change_fingerprint(self.root, self.task_dir)
        self._append_legacy_receipt("rtx_missing", fingerprint)
        self.assertIsNone(build_incremental_review(self.root, self.task_dir))

        other_task = self.root / ".cowork-flow" / "tasks" / "other"
        other_task.mkdir(parents=True)
        other_id = "rtx_other_checker"
        self.service.initialize(
            other_id,
            _context(
                other_task,
                runtime_context_id=other_id,
                assignment={"allowed_context": []},
            ),
        )
        self.service.bind(other_id, "codex_other")
        self._append_legacy_receipt(other_id, fingerprint)
        (self.root / "src" / "app.py").write_text(
            "amount = 5\n", encoding="utf-8"
        )
        self.assertIsNone(build_incremental_review(self.root, self.task_dir))

    def test_build_incremental_review_degrades_malformed_snapshot(self) -> None:
        context_id = "rtx_malformed_snapshot"
        self._checker_context(context_id, "codex_malformed")
        old_fingerprint = compute_change_fingerprint(self.root, self.task_dir)
        self._append_legacy_receipt(
            context_id,
            old_fingerprint,
            reviewed_files={"../escape": "0" * 16},
        )
        self.service.close(context_id)
        (self.root / "src" / "app.py").write_text(
            "amount = 9\n", encoding="utf-8"
        )

        previous = build_incremental_review(self.root, self.task_dir)

        self.assertIsNotNone(previous)
        self.assertFalse(previous["snapshotAvailable"])
        self.assertTrue(previous["fullReviewRequired"])
        self.assertIsNone(previous["reviewedFiles"])
        self.assertNotIn("changedPaths", previous)

    def test_snapshot_paths_reject_windows_drive_forms(self) -> None:
        digest = "0" * 16
        for path in (
            "C:/outside/file.py",
            "C:outside/file.py",
            "C:/",
        ):
            with self.subTest(path=path):
                self.assertFalse(
                    review_receipt._valid_reviewed_files({path: digest})
                )
        self.assertTrue(
            review_receipt._valid_reviewed_files(
                {"src/app.py": digest, "deleted.py": "absent"}
            )
        )
        self.assertTrue(review_receipt._valid_reviewed_files({}))

    def test_build_incremental_review_ignores_handwritten_minimal_fail_line(
        self,
    ) -> None:
        context_id = "rtx_handwritten_minimal"
        self._checker_context(context_id, "codex_handwritten")
        old_fingerprint = compute_change_fingerprint(self.root, self.task_dir)
        self.service.close(context_id)
        with (self.task_dir / REVIEW_FILE).open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "id": "rr-handwritten-minimal",
                        "result": "fail",
                        "changedFingerprint": old_fingerprint,
                        "contextId": context_id,
                    }
                )
                + "\n"
            )
        (self.root / "src" / "app.py").write_text(
            "amount = 9\n", encoding="utf-8"
        )

        self.assertIsNone(build_incremental_review(self.root, self.task_dir))

    def test_build_incremental_review_ignores_each_missing_envelope_field(
        self,
    ) -> None:
        context_id = "rtx_incomplete_rows"
        self._checker_context(context_id, "codex_incomplete_rows")
        old_fingerprint = compute_change_fingerprint(self.root, self.task_dir)
        self.service.close(context_id)
        complete = {
            "schemaVersion": 1,
            "id": "rr-incomplete-proof",
            "result": "fail",
            "findings": [{"clause": "AC-001", "resolution": "open defect"}],
            "changedFingerprint": old_fingerprint,
            "submittedAt": "2027-01-02T00:00:00Z",
            "contextId": context_id,
            "agentType": "cowork-check",
            "bindingEvidence": "declared",
        }
        with (self.task_dir / REVIEW_FILE).open("a", encoding="utf-8") as handle:
            for field in (
                "schemaVersion",
                "id",
                "findings",
                "submittedAt",
                "contextId",
                "agentType",
                "bindingEvidence",
            ):
                incomplete = dict(complete)
                del incomplete[field]
                handle.write(json.dumps(incomplete) + "\n")
        (self.root / "src" / "app.py").write_text(
            "amount = 10\n", encoding="utf-8"
        )

        self.assertIsNone(build_incremental_review(self.root, self.task_dir))

    def test_build_incremental_review_ignores_handwritten_line_after_formal(
        self,
    ) -> None:
        context_id = "rtx_handwritten_later"
        self._checker_context(context_id, "codex_handwritten_later")
        self.service.close(context_id)
        formal = self._sign_current(result="fail")
        with (self.task_dir / REVIEW_FILE).open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "id": "rr-handwritten-later",
                        "result": "fail",
                        "findings": [
                            {"clause": "FAKE", "resolution": "forged handoff"}
                        ],
                        "changedFingerprint": formal["changedFingerprint"],
                        "contextId": context_id,
                    }
                )
                + "\n"
            )
        (self.root / "src" / "app.py").write_text(
            "amount = 9\n", encoding="utf-8"
        )

        previous = build_incremental_review(self.root, self.task_dir)

        self.assertIsNotNone(previous)
        self.assertEqual(formal["id"], previous["receiptId"])
        self.assertEqual(formal["findings"], previous["findings"])

    def test_build_incremental_review_treats_empty_snapshot_as_valid(self) -> None:
        (self.root / "src" / "app.py").write_text(
            "amount = 1\n", encoding="utf-8"
        )
        (self.root / "src" / "same.py").write_text(
            "label = 'same'\n", encoding="utf-8"
        )
        (self.root / "src" / "removed.py").write_text(
            "obsolete = True\n", encoding="utf-8"
        )
        first = self._sign_current(result="fail")
        self.assertEqual({}, first["reviewedFiles"])
        (self.root / "src" / "app.py").write_text(
            "amount = 2\n", encoding="utf-8"
        )
        (self.root / "src" / "extra.py").write_text(
            "new = True\n", encoding="utf-8"
        )

        previous = build_incremental_review(self.root, self.task_dir)

        self.assertIsNotNone(previous)
        self.assertTrue(previous["snapshotAvailable"])
        self.assertFalse(previous["fullReviewRequired"])
        self.assertEqual({}, previous["reviewedFiles"])
        self.assertEqual([], previous["changedPaths"])
        self.assertEqual(["src/app.py", "src/extra.py"], previous["addedPaths"])
        self.assertEqual([], previous["removedPaths"])
        self.assertEqual([], previous["unchangedPaths"])

    def test_build_incremental_review_handles_non_file_fingerprint_change(self) -> None:
        first = self._sign_current(result="fail")
        anchor = self.task_dir / "decision-anchor.md"
        anchor.write_text(
            anchor.read_text(encoding="utf-8").replace(
                "first behavior", "changed behavior"
            ),
            encoding="utf-8",
        )

        previous = build_incremental_review(self.root, self.task_dir)

        self.assertIsNotNone(previous)
        self.assertNotEqual(
            first["changedFingerprint"], previous["currentFingerprint"]
        )
        self.assertTrue(previous["snapshotAvailable"])
        self.assertEqual([], previous["changedPaths"])
        self.assertEqual([], previous["addedPaths"])
        self.assertEqual([], previous["removedPaths"])
        self.assertEqual(
            sorted(first["reviewedFiles"]), previous["unchangedPaths"]
        )

    def test_build_incremental_review_skips_later_foreign_fail_receipt(self) -> None:
        first = self._sign_current(result="fail")
        other_task = self.root / ".cowork-flow" / "tasks" / "other"
        other_task.mkdir(parents=True)
        other_id = "rtx_other_checker"
        self.service.initialize(
            other_id,
            _context(
                other_task,
                runtime_context_id=other_id,
                assignment={"allowed_context": []},
            ),
        )
        self.service.bind(other_id, "codex_other")
        self._append_legacy_receipt(other_id, first["changedFingerprint"])
        (self.root / "src" / "app.py").write_text(
            "amount = 5\n", encoding="utf-8"
        )

        previous = build_incremental_review(self.root, self.task_dir)

        self.assertIsNotNone(previous)
        self.assertEqual(first["id"], previous["receiptId"])
        self.assertEqual(["src/app.py"], previous["changedPaths"])

    def test_build_incremental_review_ignores_pass_and_same_fingerprint_fail(self) -> None:
        self._sign_current(result="pass")
        self.assertIsNone(build_incremental_review(self.root, self.task_dir))
        (self.root / "src" / "app.py").write_text(
            "amount = 6\n", encoding="utf-8"
        )
        self._sign_current(
            result="fail",
            context_id="rtx_second_checker",
            host_key="codex_second_checker",
        )
        self.assertIsNone(build_incremental_review(self.root, self.task_dir))

    def test_degraded_git_snapshot_omits_snapshot_and_requires_full_review(self) -> None:
        first = self._sign_current(result="fail")
        self._write_task_meta("not-a-real-baseline")
        (self.root / "src" / "app.py").write_text(
            "amount = 7\n", encoding="utf-8"
        )

        previous = build_incremental_review(self.root, self.task_dir)

        self.assertIsNotNone(previous)
        self.assertEqual(first["id"], previous["receiptId"])
        self.assertFalse(previous["snapshotAvailable"])
        self.assertTrue(previous["fullReviewRequired"])
        self.assertNotIn("changedPaths", previous)

        # A receipt signed while the git snapshot is degraded carries no
        # reviewedFiles field, so the next round cannot mistake it for a
        # complete file snapshot.
        next_fingerprint = compute_change_fingerprint(self.root, self.task_dir)
        _, _, degraded = capture_review_state(self.root, self.task_dir)
        self.assertTrue(degraded)
        (self.root / "src" / "app.py").write_text(
            "amount = 8\n", encoding="utf-8"
        )
        self._sign_current(
            result="fail",
            context_id="rtx_degraded_checker",
            host_key="codex_degraded",
        )
        latest = read_review_receipts(self.task_dir)[-1]
        self.assertNotIn("reviewedFiles", latest)
        self.assertNotEqual(next_fingerprint, latest["changedFingerprint"])


if __name__ == "__main__":
    unittest.main()
