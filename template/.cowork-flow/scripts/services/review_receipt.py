#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent review receipts for task completion.

A receipt is accepted only from a runtime context that was dispatched as a
cowork-check agent *and* bound to the task under review: whether an
independent check actually ran is a runtime binding fact, not a `by` field
anyone can type. Judgment about whether the review is any good stays with
review; the machine only decides provenance facts.
"""

from __future__ import annotations

import json
import math
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from infra.storage.state_store import StateStoreError
from services.workflow_runtime import RuntimeContextService

REVIEW_FILE = "review.jsonl"
SCHEMA_VERSION = 1
RESULTS = ("pass", "fail")
REQUIRED_SCOPE = "subagent"
REQUIRED_AGENT_TYPE = "cowork-check"
# A context that was never bound to a host session carries no evidence that a
# checker ran, so `pending` is refused along with every terminal status.
SUBMITTABLE_STATUSES = ("bound", "active")
# How the submitter proved it held the bound host context key. `session-key`
# means the submitting environment resolved the same key the context was bound
# with; `declared` means the host offered no such evidence and the receipt
# records that fact instead of pretending otherwise.
BINDING_EVIDENCE_SESSION_KEY = "session-key"
BINDING_EVIDENCE_DECLARED = "declared"


class ReviewReceiptError(Exception):
    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")


def _validated_fingerprint(
    result: str,
    findings: list[dict[str, Any]],
    changed_fingerprint: str,
) -> str:
    """REVIEW-RECEIPT-006: reject a payload that cannot name a review."""
    if result not in RESULTS:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-006",
            f"result must be one of {', '.join(RESULTS)}; got {result!r}",
        )
    fingerprint = changed_fingerprint.strip() if isinstance(changed_fingerprint, str) else ""
    if not fingerprint:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-006",
            "changed fingerprint is required: the receipt must name the "
            "change set it reviewed",
        )
    if not isinstance(findings, list) or not all(
        isinstance(finding, dict) for finding in findings
    ):
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-006",
            "findings must be a list of objects",
        )
    try:
        json.dumps(
            findings,
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as error:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-006",
            "findings must contain only UTF-8 JSON values",
        ) from error
    return fingerprint


def _valid_reviewed_files(value: Any) -> bool:
    """Whether a receipt carries a complete, well-shaped file snapshot."""
    if not isinstance(value, dict):
        return False
    for path, digest in value.items():
        if not isinstance(path, str) or not path or path != path.strip():
            return False
        if path.startswith("/") or "\\" in path or ":" in path:
            return False
        if any(part in ("", ".", "..") for part in path.split("/")):
            return False
        if not isinstance(digest, str):
            return False
        if digest != "absent" and not (
            len(digest) == 16
            and all(character in "0123456789abcdef" for character in digest)
        ):
            return False
    return True


def _reject_nonstandard_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON constant {value!r}")


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _strict_json_record(line: str) -> Any:
    """Decode one ledger line without silently accepting ambiguous JSON.

    Duplicate keys could otherwise let a stored `result` be read differently
    by different decoders, and a lone surrogate cannot be re-encoded as UTF-8.
    Both stay visible so malformed history is skipped rather than trusted.
    """
    record = json.loads(
        line,
        parse_constant=_reject_nonstandard_constant,
        object_pairs_hook=_reject_duplicate_keys,
    )
    _ensure_json_values(record, "record")
    return record


def _ensure_json_values(value: Any, path: str) -> None:
    if isinstance(value, str):
        value.encode("utf-8")
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"non-finite number at {path}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _ensure_json_values(item, f"{path}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            key.encode("utf-8")
            _ensure_json_values(item, f"{path}.{key}")


def _was_bound(context: dict[str, Any]) -> bool:
    return any(
        isinstance(value, str) and value.strip()
        for value in (
            context.get("bound_at"),
            context.get("bound_context_key"),
        )
    )


def _load_submittable_context(
    runtime_service: RuntimeContextService,
    context_id: str,
    task_dir: Path,
) -> dict[str, Any]:
    """REVIEW-RECEIPT-001..005: the context exists and may submit."""
    context = runtime_service.load(context_id)
    if not context:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-001",
            f"no runtime context: {context_id}",
        )
    if context.get("scope") != REQUIRED_SCOPE:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-002",
            "only subagent runtime contexts can submit a review receipt",
        )
    if context.get("agent_type") != REQUIRED_AGENT_TYPE:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-003",
            f"only a {REQUIRED_AGENT_TYPE} context can submit a review "
            f"receipt; got {context.get('agent_type')!r}",
        )
    if not _bound_to_task(runtime_service.repo_root, context, task_dir):
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-004",
            "runtime context is not bound to this task: "
            f"{context.get('task_dir')!r} != {_display(task_dir)}",
        )
    status = context.get("status")
    if status not in SUBMITTABLE_STATUSES or not _was_bound(context):
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-005",
            f"runtime context status {status!r} cannot submit a review "
            f"receipt; expected {'/'.join(SUBMITTABLE_STATUSES)} with a "
            "host binding",
        )
    if not runtime_service.owns_host_session(context):
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-012",
            "checker no longer owns its host session; a status update cannot restore signing rights",
        )
    return context


def _binding_evidence(
    context: dict[str, Any],
    context_id: str,
    session_context_key: str | None,
) -> str:
    """REVIEW-RECEIPT-007 and the session-key/declared evidence decision.

    `session_context_key` is the host context key the submitting environment
    resolved, or None when the host offered no session evidence. It is only
    comparable to a context that was actually bound: a context bound to one
    key cannot be reported on from another.
    """
    bound_key = context.get("bound_context_key")
    bound_key = bound_key.strip() if isinstance(bound_key, str) else ""
    submitted_key = (
        session_context_key.strip()
        if isinstance(session_context_key, str)
        else ""
    )
    if submitted_key and bound_key and submitted_key != bound_key:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-007",
            f"this session ({submitted_key}) is not the session bound to "
            f"{context_id} ({bound_key}); only the bound session can record "
            "the receipt",
        )
    return (
        BINDING_EVIDENCE_SESSION_KEY
        if submitted_key and bound_key and submitted_key == bound_key
        else BINDING_EVIDENCE_DECLARED
    )


def submit_review_receipt(
    runtime_service: RuntimeContextService,
    task_dir: Path,
    *,
    context_id: str,
    result: str,
    findings: list[dict[str, Any]],
    changed_fingerprint: str,
    session_context_key: str | None = None,
) -> dict[str, Any]:
    """Append one review receipt for `task_dir`, or refuse with a reason."""
    fingerprint = _validated_fingerprint(result, findings, changed_fingerprint)
    path = Path(task_dir) / REVIEW_FILE
    try:
        with runtime_service.transaction(), runtime_service.state_store.lock(path):
            context = _load_submittable_context(
                runtime_service,
                context_id,
                task_dir,
            )
            binding_evidence = _binding_evidence(
                context,
                context_id,
                session_context_key,
            )
            _validate_current_fingerprint(
                runtime_service.repo_root,
                task_dir,
                fingerprint,
            )
            contexts = runtime_service.list_contexts(task_dir=str(task_dir))
            _validate_declared_research(contexts, context, fingerprint)
            _validate_task_work_closed(contexts)
            captured_fingerprint, reviewed_files, degraded = (
                _capture_review_state(runtime_service.repo_root, task_dir)
            )
            if captured_fingerprint != fingerprint:
                raise ReviewReceiptError(
                    "REVIEW-RECEIPT-009",
                    "changed fingerprint does not match the current task change set",
                )
            receipt = {
                "schemaVersion": SCHEMA_VERSION,
                "id": f"rr-{uuid.uuid4().hex[:12]}",
                "result": result,
                "findings": findings,
                "changedFingerprint": fingerprint,
                "submittedAt": _now(),
                "contextId": context.get("runtime_context_id") or context_id,
                "agentType": context.get("agent_type"),
                "bindingEvidence": binding_evidence,
            }
            if not degraded:
                receipt["reviewedFiles"] = reviewed_files
            host_path = runtime_service._session_path(context["bound_context_key"])
            with runtime_service.state_store.lock(host_path):
                if not runtime_service.owns_host_session(context):
                    raise ReviewReceiptError(
                        "REVIEW-RECEIPT-012", "checker no longer owns its host session"
                    )
                _append_unique_receipt(
                    path,
                    receipt,
                    before_write=lambda: _validate_current_review_state(
                        runtime_service.repo_root,
                        task_dir,
                        fingerprint,
                        reviewed_files if not degraded else None,
                    ),
                )
            return receipt
    except StateStoreError as error:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-011",
            f"review ledger lock failed ({error.code}): {error.detail}",
        ) from error


def _append_unique_receipt(
    path: Path,
    receipt: dict[str, Any],
    *,
    before_write: Callable[[], None] | None = None,
) -> None:
    """Check, serialize, recheck, then append under the caller's lock.

    The fingerprint recheck runs after the ledger read and serialization so
    the last observation before the bytes hit the file is the current change
    set. The ledger lock protects the ledger only; it cannot freeze worktree
    files, so anything mutated after this recheck still yields a receipt whose
    fingerprint no longer matches and is rejected by later gates.
    """
    try:
        text = _read_ledger(path)
    except (OSError, UnicodeDecodeError) as error:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-011",
            f"review ledger could not be read: {error}",
        ) from error
    context_id = str(receipt["contextId"]).strip()
    records = _parse_receipts(text)
    duplicate = any(
        isinstance(record.get("contextId"), str)
        and record["contextId"].strip() == context_id
        for record in records
    )
    if duplicate:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-008",
            f"runtime context {context_id!r} already submitted a review "
            "receipt for this task",
        )
    _require_unsigned_version(records, str(receipt["changedFingerprint"]))
    try:
        serialized = json.dumps(
            receipt,
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as error:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-006",
            "review receipt must contain only UTF-8 JSON values",
        ) from error
    separator = b"\n" if text and not text.endswith("\n") else b""
    if before_write is not None:
        before_write()
    try:
        with path.open("ab") as handle:
            handle.write(separator + serialized + b"\n")
    except OSError as error:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-011",
            f"review ledger could not be written: {error}",
        ) from error


def read_review_receipts(task_dir: Path) -> list[dict[str, Any]]:
    """Valid receipts recorded for a task, oldest first.

    Bad lines and malformed records are skipped, never fatal: the gate
    blocks on missing or stale review, not on file noise."""
    try:
        text = _read_ledger(Path(task_dir) / REVIEW_FILE)
    except (OSError, UnicodeDecodeError):
        return []
    return _parse_receipts(text)


def _read_ledger(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def _parse_receipts(text: str) -> list[dict[str, Any]]:
    receipts: list[dict[str, Any]] = []
    for line in text.split("\n"):
        line = line.strip(" \t\r")
        if not line:
            continue
        try:
            record = _strict_json_record(line)
        except (json.JSONDecodeError, ValueError, UnicodeEncodeError, RecursionError):
            continue
        if isinstance(record, dict) and _valid_receipt(record):
            receipts.append(record)
    return receipts


def _validate_current_fingerprint(
    repo_root: Path,
    task_dir: Path,
    fingerprint: str,
) -> None:
    from services.lifecycle_checks import compute_change_fingerprint

    current = compute_change_fingerprint(repo_root, task_dir)
    if fingerprint != current:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-009",
            "changed fingerprint does not match the current task change set",
        )


def _capture_review_state(
    repo_root: Path, task_dir: Path
) -> tuple[str, dict[str, str], bool]:
    from services.lifecycle_checks import capture_review_state

    return capture_review_state(repo_root, task_dir)


def _validate_current_review_state(
    repo_root: Path,
    task_dir: Path,
    fingerprint: str,
    reviewed_files: dict[str, str] | None,
) -> None:
    """Refuse when either the fingerprint or its file snapshot moved."""
    current_fingerprint, current_files, degraded = _capture_review_state(
        repo_root, task_dir
    )
    if current_fingerprint != fingerprint:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-009",
            "changed fingerprint does not match the current task change set",
        )
    if reviewed_files is not None and (
        degraded or current_files != reviewed_files
    ):
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-009",
            "reviewed file snapshot changed before the receipt was written",
        )


def build_incremental_review(
    repo_root: Path, task_dir: Path
) -> dict[str, Any] | None:
    """Describe the latest bound fail receipt's delta to the current version.

    Read-only. A pass, no prior bound fail, an unchanged fingerprint, a missing
    or malformed snapshot, or a degraded Git capture yields either ``None`` or
    an explicit ``fullReviewRequired`` fallback with no fabricated delta.
    """
    repo_root = Path(repo_root).resolve()
    task_dir = Path(task_dir).resolve()
    service = RuntimeContextService(repo_root)
    ledger = task_dir / REVIEW_FILE
    try:
        with service.state_store.lock(ledger):
            records = _parse_receipts(_read_ledger(ledger))
            latest = None
            for record in reversed(records):
                if not _structured_receipt(record):
                    continue
                if receipt_binding_issue(repo_root, task_dir, record) is not None:
                    continue
                latest = record
                break
            if latest is None or latest.get("result") != "fail":
                return None
            previous_fingerprint = str(latest.get("changedFingerprint") or "").strip()
            current_fingerprint, current_files, degraded = _capture_review_state(
                repo_root, task_dir
            )
            if not previous_fingerprint or previous_fingerprint == current_fingerprint:
                return None
            second_fingerprint, second_files, second_degraded = (
                _capture_review_state(repo_root, task_dir)
            )
            if (
                second_fingerprint != current_fingerprint
                or second_files != current_files
                or second_degraded != degraded
            ):
                return None
    except (OSError, UnicodeDecodeError, StateStoreError):
        return None

    findings = latest.get("findings")
    findings = findings if isinstance(findings, list) else []
    raw_snapshot = latest.get("reviewedFiles")
    snapshot = raw_snapshot if _valid_reviewed_files(raw_snapshot) else None
    snapshot_available = snapshot is not None and not degraded
    previous: dict[str, Any] = {
        "receiptId": latest["id"],
        "changedFingerprint": previous_fingerprint,
        "currentFingerprint": current_fingerprint,
        "findings": findings,
        "reviewedFiles": snapshot,
        "snapshotAvailable": snapshot_available,
        "fullReviewRequired": not snapshot_available,
    }
    if snapshot_available:
        previous["changedPaths"] = sorted(
            path
            for path in set(current_files) & set(snapshot)
            if current_files[path] != snapshot[path]
        )
        previous["unchangedPaths"] = sorted(
            path
            for path in set(current_files) & set(snapshot)
            if current_files[path] == snapshot[path]
        )
        previous["addedPaths"] = sorted(set(current_files) - set(snapshot))
        previous["removedPaths"] = sorted(set(snapshot) - set(current_files))
    return previous


def _require_closed(context: dict[str, Any], description: str) -> None:
    closed_at = context.get("closed_at")
    if (
        context.get("status") != "closed"
        or not isinstance(closed_at, str)
        or not closed_at.strip()
    ):
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-010",
            f"{description} must be closed before review receipt submission",
        )


def _validate_task_work_closed(contexts: list[dict]) -> None:
    for context in contexts:
        agent_type = context.get("agent_type")
        if agent_type in ("cowork-research", "cowork-implement"):
            context_id = context.get("runtime_context_id")
            _require_closed(context, f"{agent_type} context {context_id!r}")


def _validate_declared_research(
    contexts: list[dict],
    checker_context: dict[str, Any],
    fingerprint: str,
) -> None:
    declared = _declared_research_context_ids(checker_context)
    by_id = {item.get("runtime_context_id"): item for item in contexts}
    for research in contexts:
        if research.get("agent_type") != "cowork-research" or not _was_bound(research):
            continue
        evidence = research.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            continue
        if not any(
            isinstance(entry, dict) and entry.get("changedFingerprint") == fingerprint
            for entry in evidence
        ):
            continue
        research_id = research.get("runtime_context_id")
        if research_id not in declared:
            raise ReviewReceiptError(
                "REVIEW-RECEIPT-010",
                f"current research context {research_id!r} is missing from structured allowed_context",
            )
    for research_id in declared:
        research = by_id.get(research_id)
        if not research:
            raise ReviewReceiptError(
                "REVIEW-RECEIPT-010",
                f"declared research context {research_id!r} does not exist or is not bound to this task",
            )
        if research.get("scope") != REQUIRED_SCOPE:
            raise ReviewReceiptError(
                "REVIEW-RECEIPT-010",
                f"declared research context {research_id!r} is not a "
                "subagent context",
            )
        if research.get("agent_type") != "cowork-research":
            raise ReviewReceiptError(
                "REVIEW-RECEIPT-010",
                f"declared research context {research_id!r} is not a "
                "cowork-research context",
            )
        if not _was_bound(research):
            raise ReviewReceiptError(
                "REVIEW-RECEIPT-010",
                f"declared research context {research_id!r} was never bound "
                "to a host session",
            )
        _require_closed(research, f"declared research context {research_id!r}")
        _validate_research_evidence(
            research_id,
            research.get("evidence"),
            fingerprint,
        )


def _require_unsigned_version(records: list[dict[str, Any]], fingerprint: str) -> None:
    """A pass or fail consumes the final review for this task version."""
    if any(record.get("changedFingerprint") == fingerprint for record in records):
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-012",
            "this task version already has a final review receipt; repair and freeze a new version",
        )


def validate_checker_binding(
    runtime_service: RuntimeContextService, context_id: str, context: dict[str, Any]
) -> None:
    """Called under the task ledger lock before a new checker binding."""
    from services.lifecycle_checks import compute_change_fingerprint

    task_value = context.get("task_dir")
    if not isinstance(task_value, str) or not task_value.strip():
        raise ReviewReceiptError("REVIEW-RECEIPT-004", "checker has no task directory")
    task_dir = Path(task_value)
    if not task_dir.is_absolute():
        task_dir = runtime_service.repo_root / task_dir
    try:
        records = _parse_receipts(_read_ledger(task_dir / REVIEW_FILE))
    except (OSError, UnicodeDecodeError) as error:
        raise ReviewReceiptError("REVIEW-RECEIPT-011", f"review ledger could not be read: {error}") from error
    fingerprint = compute_change_fingerprint(runtime_service.repo_root, task_dir)
    _require_unsigned_version(records, fingerprint)
    contexts = runtime_service.list_contexts(task_dir=str(task_dir))
    _validate_declared_research(contexts, context, fingerprint)
    for other in contexts:
        if (
            other.get("runtime_context_id") != context_id
            and other.get("agent_type") == REQUIRED_AGENT_TYPE
            and _was_bound(other)
            and not runtime_service._close_marker(other)
        ):
            raise ReviewReceiptError(
                "REVIEW-RECEIPT-012",
                "another checker is bound to this task; close it before replacing an unsigned review",
            )


def _validate_research_evidence(
    research_id: str,
    evidence: Any,
    fingerprint: str,
) -> None:
    if not isinstance(evidence, list) or not evidence:
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-010",
            f"declared research context {research_id!r} has no evidence",
        )
    latest = evidence[-1]
    if (
        not isinstance(latest, dict)
        or not isinstance(latest.get("note"), str)
        or not latest["note"].strip()
        or latest.get("changedFingerprint") != fingerprint
    ):
        raise ReviewReceiptError(
            "REVIEW-RECEIPT-010",
            f"declared research context {research_id!r} has no evidence "
            "with the current changed fingerprint",
        )


def _declared_research_context_ids(context: dict[str, Any]) -> list[str]:
    assignment = context.get("assignment")
    if not isinstance(assignment, dict):
        return []
    allowed = assignment.get("allowed_context")
    if not isinstance(allowed, list):
        allowed = assignment.get("allowedContext")
    if not isinstance(allowed, list):
        return []
    context_ids: list[str] = []
    for item in allowed:
        if isinstance(item, str):
            candidate = item.strip()
        elif isinstance(item, dict):
            candidate = ""
            for key in ("contextId", "runtimeContextId", "id", "file"):
                value = item.get(key)
                if isinstance(value, str) and value.strip():
                    candidate = value.strip()
                    break
        else:
            continue
        if candidate.startswith("rtx_") and candidate not in context_ids:
            context_ids.append(candidate)
    return context_ids


def receipt_binding_issue(
    repo_root: Path,
    task_dir: Path,
    receipt: dict[str, Any],
) -> str | None:
    """Why a recorded receipt is not backed by a runtime binding, or None.

    Write-time validation only proves the receipt was submitted through the
    CLI. `review.jsonl` is a plain file anyone with file access can append to,
    so the completion gate re-reads the fact the receipt claims: the named
    context exists, is a cowork-check subagent context, was bound to *this*
    task, and was actually bound to a host session at least once. A context
    closed after the review still counts — closing is what a finished checker
    does (AC-004).

    Missing or unreadable runtime state is a blocking reason, not a pass:
    degrading here would reopen exactly the hole this closes, since deleting
    the store and hand-writing a receipt would then suffice.
    """
    context_id = receipt.get("contextId")
    if not isinstance(context_id, str) or not context_id.strip():
        return "the receipt names no runtime context"
    try:
        context = RuntimeContextService(Path(repo_root)).load(context_id.strip())
    except Exception as error:  # fail closed: an unreadable store is a reason
        return f"runtime context {context_id!r} is unreadable: {error}"
    if not context:
        return f"runtime context {context_id!r} does not exist"
    if context.get("scope") != REQUIRED_SCOPE:
        return f"runtime context {context_id!r} is not a subagent context"
    if context.get("agent_type") != REQUIRED_AGENT_TYPE:
        return (
            f"runtime context {context_id!r} is not a {REQUIRED_AGENT_TYPE} "
            "context"
        )
    if not _bound_to_task(Path(repo_root), context, task_dir):
        return f"runtime context {context_id!r} is not bound to this task"
    if not _was_bound(context):
        return (
            f"runtime context {context_id!r} was never bound to a host "
            "session, so no checker is known to have run"
        )
    return None


def _valid_receipt(record: dict[str, Any]) -> bool:
    return (
        record.get("result") in RESULTS
        and isinstance(record.get("changedFingerprint"), str)
        and bool(record["changedFingerprint"].strip())
    )


def _structured_receipt(record: dict[str, Any]) -> bool:
    """Whether the ledger row carries the complete structured receipt shape.

    Gate reads stay tolerant of legacy minimal lines. Incremental handoff only
    navigates from complete structured rows, so an ad-hoc minimal fail line
    cannot supply findings or a snapshot. The plain ledger cannot authenticate
    who appended a fully shaped row; `receipt_binding_issue` still requires the
    named checker context to exist and have been bound for this task.
    """
    findings = record.get("findings")
    return (
        _valid_receipt(record)
        and type(record.get("schemaVersion")) is int
        and record["schemaVersion"] == SCHEMA_VERSION
        and isinstance(record.get("id"), str)
        and bool(record["id"].strip())
        and isinstance(findings, list)
        and all(isinstance(item, dict) for item in findings)
        and isinstance(record.get("submittedAt"), str)
        and bool(record["submittedAt"].strip())
        and isinstance(record.get("contextId"), str)
        and bool(record["contextId"].strip())
        and record.get("agentType") == REQUIRED_AGENT_TYPE
        and record.get("bindingEvidence")
        in (BINDING_EVIDENCE_SESSION_KEY, BINDING_EVIDENCE_DECLARED)
    )


def _bound_to_task(repo_root: Path, context: dict[str, Any], task_dir: Path) -> bool:
    """Whether the context's recorded task path is the task under review.

    The runtime context stores the path as it was dispatched (repo-relative
    for a host session, absolute for a direct call), so both sides are
    resolved before comparing.
    """
    recorded = context.get("task_dir")
    if not isinstance(recorded, str) or not recorded.strip():
        return False
    candidate = Path(recorded.strip())
    if not candidate.is_absolute():
        candidate = Path(repo_root) / candidate
    try:
        return candidate.resolve() == Path(task_dir).resolve()
    except OSError:
        return False


def _display(task_dir: Path) -> str:
    return str(task_dir)


def _now() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
