#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Acceptance-criteria evidence facts for task completion.

Single read entry for the completion gate, the fact view, and injection:
which AC ids the decision anchor declares, which are checked, and which
have at least one evidence record in the task's evidence.jsonl. Judgment
about whether a record really proves an AC stays with review. File changes
are separate read-only diagnostics and do not participate in the gate.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import stat
from pathlib import Path, PureWindowsPath
from typing import Any

from services.decision_anchor_schema import parse_decision_anchor

EVIDENCE_FILE = "evidence.jsonl"
EVIDENCE_KINDS = ("test", "command", "manual")
_FILE_REF = re.compile(r"""[^\s\x00-\x1f\x7f\ud800-\udfff:*?"<>|\[\];,&$`'()]+""")
_CASE_SELECTOR = re.compile(r"(?:[\w.-]+::)*[\w.-]+(?:\[[^\[\]\x00-\x1f\x7f]*\])?")
_FILE_BASELINE = re.compile(r"[0-9a-fA-F]{64}")


def read_decision_anchor(task_dir: Path) -> str | None:
    path = Path(task_dir) / "decision-anchor.md"
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    return text or None


def load_acceptance_criteria(task_dir: Path) -> list[dict[str, Any]]:
    """AC rows (id / text / checked) declared by the task's decision anchor.

    Empty list when the anchor is missing or declares no AC rows — the
    compatibility path that keeps pre-existing tasks exempt from the gate."""
    text = read_decision_anchor(task_dir)
    if not text:
        return []
    return list(parse_decision_anchor(text)["acceptanceCriteria"])


def read_evidence(task_dir: Path) -> list[dict[str, Any]]:
    """Valid evidence records appended by the implementer.

    Bad lines and malformed records are skipped, never fatal: the gate
    blocks on missing coverage, not on file noise."""
    path = Path(task_dir) / EVIDENCE_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    records: list[dict[str, Any]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict) and _valid_record(record):
            records.append(record)
    return records


def _valid_record(record: dict[str, Any]) -> bool:
    ac = record.get("ac")
    ref = record.get("ref")
    kind = record.get("kind")
    return (
        isinstance(ac, str)
        and bool(ac.strip())
        and isinstance(ref, str)
        and bool(ref.strip())
        and kind in EVIDENCE_KINDS
    )


def evidence_coverage(
    acceptance: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
) -> dict[str, Any]:
    """Coverage facts over declared AC ids: total, covered, missing ids."""
    covered = {
        record["ac"].strip()
        for record in evidence
    }
    ids = [item["id"] for item in acceptance]
    missing = [ac_id for ac_id in ids if ac_id not in covered]
    return {
        "total": len(ids),
        "withEvidence": len(ids) - len(missing),
        "missing": missing,
    }


def coverage_summary(task_dir: Path) -> dict[str, Any] | None:
    """End-to-end coverage facts for one task.

    None when the task declares no acceptance criteria — consumers treat
    that as "gate not applicable" instead of a fake zero."""
    acceptance = load_acceptance_criteria(task_dir)
    if not acceptance:
        return None
    return evidence_coverage(acceptance, read_evidence(task_dir))


def _reference_parts(ref: str) -> list[str] | None:
    filename, separator, selector = ref.partition("::")
    if not _FILE_REF.fullmatch(filename) or (separator and not _CASE_SELECTOR.fullmatch(selector)):
        return None
    parts = filename.replace("\\", "/").split("/")
    if any(part in ("", "..") for part in parts):
        return None
    if os.name == "nt" and any(PureWindowsPath(part).is_reserved() for part in parts):
        return None
    return [part for part in parts if part != "."] or None


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _reference_file_mode(target: Path) -> int | None:
    """Distinguish a missing target from a non-directory Windows ancestor."""
    try:
        return target.stat().st_mode
    except FileNotFoundError:
        if os.name == "nt":
            for parent in target.parents:
                try:
                    mode = parent.stat().st_mode
                except FileNotFoundError:
                    continue
                if not stat.S_ISDIR(mode):
                    raise NotADirectoryError(parent)
                break
        return None


def _compare_file(
    target: Path, baseline: object, digests: dict[Path, str | None]
) -> tuple[str, str]:
    try:
        mode = _reference_file_mode(target)
    except NotADirectoryError:
        return "unresolvable", "not-regular-file"
    except OSError as error:
        if error.errno == errno.ELOOP:
            return "unresolvable", "invalid-link"
        return "undetermined", "file-unreadable"
    if mode is not None and not stat.S_ISREG(mode):
        return "unresolvable", "not-regular-file"
    if not isinstance(baseline, str) or not _FILE_BASELINE.fullmatch(baseline):
        return "undetermined", "no-valid-baseline"
    if mode is None:
        return "missing", "file-missing"
    if target not in digests:
        try:
            digests[target] = _file_digest(target)
        except OSError:
            digests[target] = None
    digest = digests[target]
    if digest is None:
        return "undetermined", "file-unreadable"
    if digest == baseline.lower():
        return "unchanged", "matches-baseline"
    return "modified", "differs-from-baseline"


def _reference_status(
    root: Path, record: dict[str, Any], digests: dict[Path, str | None]
) -> tuple[str, str]:
    """Resolve within the repository, including short Windows names on dangling links."""
    if record["kind"] != "test":
        return "unresolvable", "not-test-evidence"
    parts = _reference_parts(record["ref"])
    if parts is None:
        return "unresolvable", "invalid-reference"
    try:
        target = root.joinpath(*parts).resolve()
        if os.name == "nt" and not target.is_relative_to(root):
            target = target.resolve()
    except RuntimeError:
        return "unresolvable", "invalid-link"
    except OSError as error:
        if error.errno == errno.ELOOP:
            return "unresolvable", "invalid-link"
        return "undetermined", "file-unreadable"
    if not target.is_relative_to(root):
        return "unresolvable", "outside-repository"
    return _compare_file(target, record.get("baselineFingerprint"), digests)


def evidence_freshness(
    repo_root: Path,
    records: list[dict[str, Any]],
    *,
    digests: dict[Path, str | None] | None = None,
) -> list[dict[str, str]]:
    """Diagnose valid evidence rows in order; a caller may share request-local digests."""
    if not records:
        return []
    root = Path(repo_root).resolve()
    cache = {} if digests is None else digests
    findings = []
    for record in records:
        status, reason = _reference_status(root, record, cache)
        findings.append({"ac": record["ac"], "ref": record["ref"], "status": status, "reason": reason})
    return findings
