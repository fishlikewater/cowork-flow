#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only project-wide board aggregation over existing fact-layer services.

Assembles one snapshot covering active tasks and archived history without
mutating task state, session files, or runtime storage. Every per-task fact
delegates to the existing single-source services (`task_board`, `fact_view`,
`task_lease`, `ac_evidence`, `review_receipt`).
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from infra import git_snapshot
from infra.paths import DIR_ARCHIVE, DIR_TASKS, DIR_WORKFLOW, FILE_TASK_JSON, get_tasks_dir
from services import task_board, task_lease
from services.ac_evidence import coverage_summary, read_decision_anchor, read_evidence
from services.decision_anchor_schema import parse_decision_anchor
from services.fact_view import file_scope_whitelist, task_data
from services.review_receipt import read_review_receipts
from services.task_gate_profiles import is_light_task, resolve_gate_profile
from services.task_tree import TaskTreeService

SCHEMA_VERSION = 1
DEFAULT_ARCHIVE_LIMIT = 20


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _relative_task_path(repo_root: Path, task_dir: Path) -> str:
    try:
        return task_dir.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return f"{DIR_WORKFLOW}/{DIR_TASKS}/{task_dir.name}"


def _anchor_facts(task_dir: Path) -> dict[str, Any]:
    text = read_decision_anchor(task_dir)
    if not text:
        return {
            "goal": "",
            "acceptance": {"total": 0, "checked": 0, "items": []},
            "rejectedOptions": [],
        }
    parsed = parse_decision_anchor(text)
    items = list(parsed.get("acceptanceCriteria") or [])
    checked = sum(1 for item in items if item.get("checked"))
    return {
        "goal": str(parsed.get("goal") or "").strip(),
        "acceptance": {"total": len(items), "checked": checked, "items": items},
        "rejectedOptions": list(parsed.get("rejectedOptions") or []),
    }


def _latest_review_summary(task_dir: Path) -> dict[str, Any]:
    receipts = read_review_receipts(task_dir)
    if not receipts:
        return {"count": 0, "latest": None}
    latest = receipts[-1]
    findings = latest.get("findings")
    return {
        "count": len(receipts),
        "latest": {
            "id": latest.get("id"),
            "result": latest.get("result"),
            "submittedAt": latest.get("submittedAt"),
            "findingsCount": len(findings) if isinstance(findings, list) else 0,
        },
    }


def _build_task_card(
    repo_root: Path,
    task_dir: Path,
    *,
    archived: bool,
    archived_month: str | None = None,
    bound_paths: set[str] | None = None,
) -> dict[str, Any] | None:
    data = task_data(task_dir)
    if not data:
        return None
    meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
    anchor = _anchor_facts(task_dir)
    evidence_records = read_evidence(task_dir)
    scope_entries = file_scope_whitelist(repo_root, task_dir)
    if archived:
        board_cols: dict[str, Any] = {
            "executor": data.get("executor"),
            "ownerSessionActive": False,
            "evidenceCoverage": coverage_summary(task_dir),
            "lease": None,
            "blocked": False,
            "blockedBy": [],
        }
        lease_conflict = None
    else:
        board_cols = task_board.board_facts(
            repo_root, task_dir, bound_paths=bound_paths
        )
        lease_conflict = task_lease.branch_conflict(data, repo_root)

    return {
        "id": str(data.get("id") or task_dir.name),
        "name": str(data.get("name") or task_dir.name),
        "title": str(data.get("title") or task_dir.name),
        "status": str(data.get("status") or "unknown"),
        "archived": archived,
        "archivedMonth": archived_month,
        "taskPath": _relative_task_path(repo_root, task_dir),
        "priority": data.get("priority"),
        "assignee": data.get("assignee"),
        "devType": data.get("dev_type"),
        "gateProfile": resolve_gate_profile(data),
        "light": is_light_task(data),
        "createdAt": data.get("createdAt"),
        "completedAt": data.get("completedAt"),
        "parent": data.get("parent"),
        "children": list(data.get("children") or []),
        "planFile": meta.get("planFile"),
        "executor": board_cols["executor"],
        "ownerSessionActive": board_cols["ownerSessionActive"],
        "lease": board_cols["lease"],
        "leaseConflict": lease_conflict,
        "blocked": board_cols["blocked"],
        "blockedBy": list(board_cols["blockedBy"]),
        "goal": anchor["goal"],
        "acceptance": anchor["acceptance"],
        "evidence": {
            "coverage": board_cols["evidenceCoverage"],
            "records": evidence_records,
        },
        "rejectedOptions": anchor["rejectedOptions"],
        "scopeFiles": [entry["file"] for entry in scope_entries],
        "review": _latest_review_summary(task_dir),
    }


def _discover_archive_dirs(repo_root: Path) -> list[tuple[str | None, Path]]:
    archive_root = get_tasks_dir(repo_root) / DIR_ARCHIVE
    if not archive_root.is_dir():
        return []
    found: list[tuple[str | None, Path]] = []
    for entry in sorted(archive_root.iterdir()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        if (entry / FILE_TASK_JSON).is_file():
            found.append((None, entry))
            continue
        for child in sorted(entry.iterdir()):
            if child.is_dir() and (child / FILE_TASK_JSON).is_file():
                found.append((entry.name, child))
    return found


def _archive_sort_key(card: dict[str, Any]) -> tuple[str, str, str]:
    completed = str(card.get("completedAt") or card.get("createdAt") or "")
    month = str(card.get("archivedMonth") or "")
    return (completed, month, str(card.get("name") or ""))


def _matches_filters(
    card: dict[str, Any],
    *,
    status_filter: str | None,
    assignee_filter: str | None,
    apply_status: bool,
) -> bool:
    if apply_status and status_filter and card["status"] != status_filter:
        return False
    if assignee_filter and card.get("assignee") != assignee_filter:
        return False
    return True


def _build_summary(
    active: list[dict[str, Any]],
    archived_shown: list[dict[str, Any]],
    archived_total: int,
) -> dict[str, Any]:
    by_status: dict[str, int] = {}
    for card in active:
        st = card["status"]
        by_status[st] = by_status.get(st, 0) + 1
    return {
        "activeCount": len(active),
        "byStatus": by_status,
        "leaseConflicts": sum(1 for card in active if card["leaseConflict"]),
        "blockedCount": sum(1 for card in active if card["blocked"]),
        "archivedTotal": archived_total,
        "archivedShown": len(archived_shown),
    }


def build_project_board(
    repo_root: Path,
    *,
    archive_limit: int | None = DEFAULT_ARCHIVE_LIMIT,
    status_filter: str | None = None,
    assignee_filter: str | None = None,
) -> dict[str, Any]:
    """Assemble the read-only project board snapshot."""
    root = Path(repo_root)
    tasks_dir = get_tasks_dir(root)
    bound_paths = task_board.bound_task_paths(root)
    nodes = TaskTreeService(root).active_nodes()

    active: list[dict[str, Any]] = []
    for name in sorted(nodes):
        card = _build_task_card(
            root,
            tasks_dir / name,
            archived=False,
            bound_paths=bound_paths,
        )
        if card and _matches_filters(
            card,
            status_filter=status_filter,
            assignee_filter=assignee_filter,
            apply_status=True,
        ):
            active.append(card)

    all_archived: list[dict[str, Any]] = []
    for month, archive_dir in _discover_archive_dirs(root):
        card = _build_task_card(
            root, archive_dir, archived=True, archived_month=month
        )
        if card and _matches_filters(
            card,
            status_filter=status_filter,
            assignee_filter=assignee_filter,
            apply_status=False,
        ):
            all_archived.append(card)
    all_archived.sort(key=_archive_sort_key, reverse=True)

    archived_total = len(all_archived)
    if archive_limit is None:
        archived_shown = all_archived
    elif archive_limit <= 0:
        archived_shown = []
    else:
        archived_shown = all_archived[:archive_limit]

    return {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": _now_iso(),
        "projectName": root.resolve().name,
        "currentBranch": git_snapshot.current_branch(root),
        "summary": _build_summary(active, archived_shown, archived_total),
        "active": active,
        "archived": archived_shown,
    }
