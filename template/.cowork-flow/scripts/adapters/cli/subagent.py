#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Runtime-context scoped subagent state."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from . import _bootstrap as _bootstrap  # noqa: F401
else:
    import _bootstrap  # noqa: F401
from runtime.host_identity import (
    HostIdentity,
    declared_host,
    detect_host,
    host_ids,
    identity_for,
)
from runtime.session_state import (
    resolve_context_key,
    resolve_host_context_key,
    runtime_context_path,
    sessions_dir,
    subagent_contexts_dir,
)
from services.review_receipt import (
    ReviewReceiptError,
    build_incremental_review,
    submit_review_receipt,
)
from services.workflow_runtime import (
    ALL_PATHS,
    RuntimeContextError,
    RuntimeContextService,
    normalize_relative_path,
)
from adapters.cli.execution_context_args import build_internal_execution_context_parser
from adapters.host.host_manifest import HostManifestError, load_host_manifest
from infra.paths import get_repo_root

VALID_STATUSES = {"pending", "bound", "active", "success", "needs_context", "blocked", "closed"}
FIXED_AGENT_TYPES = {"cowork-research", "cowork-implement", "cowork-check"}
GENERIC_AGENT_TYPE = "worker"
ROLE_AGENT_TYPE_ALIASES = {
    "research": "cowork-research",
    "implement": "cowork-implement",
    "check": "cowork-check",
}


class InputPayloadError(ValueError):
    """Raised when an explicit stdin payload is not valid for a command."""


def _reject_nonstandard_json_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON constant {value!r}")


def _reject_duplicate_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _validate_utf8_value(value: object, path: str) -> None:
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"non-finite number at {path}")
        return
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError as error:
            raise ValueError(
                f"invalid Unicode scalar value at {path} (offset {error.start})"
            ) from error
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_utf8_value(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            _validate_utf8_value(key, f"{path} key")
            _validate_utf8_value(item, f"{path}.{key}")
        return


def _decode_json_payload(option_name: str, text: str) -> object:
    if not text.strip():
        raise InputPayloadError(f"{option_name} requires a non-empty JSON payload")
    try:
        payload = json.loads(
            text,
            parse_constant=_reject_nonstandard_json_constant,
            object_pairs_hook=_reject_duplicate_json_keys,
        )
    except json.JSONDecodeError as error:
        raise InputPayloadError(
            f"{option_name} requires valid JSON at line {error.lineno}, "
            f"column {error.colno}: {error.msg}"
        ) from error
    except RecursionError as error:
        raise InputPayloadError(f"{option_name} JSON nesting is too deep") from error
    except ValueError as error:
        raise InputPayloadError(f"{option_name} requires strict JSON: {error}") from error
    try:
        _validate_utf8_value(payload, "payload")
    except ValueError as error:
        raise InputPayloadError(f"{option_name} contains {error}") from error
    return payload


def _read_json_stdin(option_name: str) -> object:
    stream = getattr(sys.stdin, "buffer", None)
    try:
        raw = stream.read() if stream is not None else sys.stdin.read().encode("utf-8")
    except OSError as error:
        raise InputPayloadError(f"{option_name} could not read stdin: {error}") from error
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise InputPayloadError(
            f"{option_name} requires UTF-8 input; invalid byte at offset {error.start}"
        ) from error
    return _decode_json_payload(option_name, text)


def _finding_from_argument(raw: str) -> dict:
    try:
        item = _decode_json_payload("--finding", raw)
    except InputPayloadError as error:
        raise InputPayloadError(
            f"--finding must be a strict UTF-8 JSON object: {error}"
        ) from error
    if not isinstance(item, dict):
        raise InputPayloadError("--finding must be a JSON object")
    return item


def _findings_from_stdin() -> list[dict]:
    payload = _read_json_stdin("--findings-stdin")
    if not isinstance(payload, list):
        raise InputPayloadError("--findings-stdin requires a JSON array of objects")
    findings: list[dict] = []
    for index, finding in enumerate(payload):
        if not isinstance(finding, dict):
            raise InputPayloadError(
                f"--findings-stdin item {index} must be a JSON object"
            )
        findings.append(finding)
    return findings


def _note_from_stdin() -> str:
    payload = _read_json_stdin("--note-stdin")
    if not isinstance(payload, dict):
        raise InputPayloadError("--note-stdin requires a JSON object")
    note = payload.get("note")
    if not isinstance(note, str) or not note.strip():
        raise InputPayloadError("--note-stdin requires a non-empty string note")
    return note


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "subagent"


def _relative(repo_root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return str(path)


def _next_id(base_dir: Path, title: str) -> str:
    prefix = datetime.now().strftime("rtx_%Y%m%d_%H%M%S")
    base = f"{prefix}_{_slug(title)}"
    candidate = base
    counter = 2
    while (base_dir / f"{candidate}.json").exists():
        candidate = f"{base}_{counter}"
        counter += 1
    return candidate


def _detect_host() -> str | None:
    """The host whose per-session env var is present, or None.

    None is the honest answer when this process carries no host evidence:
    defaulting to another host would file this session's runtime context
    under that host's identity.
    """
    return detect_host(os.environ)


def _resolve_host(host_id: str | None) -> HostIdentity:
    """The host for this dispatch, or ValueError when it cannot be established.

    Guessing another host would file this session's runtime context under that
    host's identity, so a missing or unregistered host is refused instead.
    """
    resolved = host_id or declared_host(os.environ) or _detect_host()
    if resolved is None:
        raise ValueError(
            "host is required when no session host is detectable; "
            f"pass --host with one of: {', '.join(host_ids())}"
        )
    identity = identity_for(resolved)
    if identity is None:
        raise ValueError(
            f"unknown host: {resolved}; known hosts: {', '.join(host_ids())}"
        )
    return identity


def _host_background(repo_root: Path, host: str) -> str:
    """Declared background-child capability, or `unknown` when unreadable."""
    try:
        manifest = load_host_manifest(repo_root)
        return manifest.platform(host).capabilities.get("backgroundChild", "unknown")
    except HostManifestError:
        return "unknown"


def _init_dispatch_facts(
    context: dict,
    *,
    repo_root: Path,
    task_dir: str | None,
    runtime_context_id: str,
) -> tuple[list[str], str]:
    """Advisory siblings and host background capability for a new context."""
    assignment = context.get("assignment")
    assignment = assignment if isinstance(assignment, dict) else {}
    owned = [str(path) for path in (assignment.get("owned_paths") or [])]
    siblings = (
        RuntimeContextService(repo_root).parallel_candidates(
            task_dir=str(task_dir),
            agent_type=str(context.get("agent_type") or ""),
            owned_paths=owned,
            exclude_id=runtime_context_id,
        )
        if task_dir
        else []
    )
    return siblings, _host_background(repo_root, str(context.get("host") or ""))


def _host_context_prefix(host: str) -> str:
    normalized = host.strip().lower()
    if normalized == "claude-code":
        return "claude"
    return re.sub(r"[^a-z0-9]+", "_", normalized).strip("_") or "host"

def _suggest_host_context_key(host: str, runtime_context_id: str) -> str:
    return f"{_host_context_prefix(host)}_{runtime_context_id}"

def _print_runtime_error(error: RuntimeContextError) -> None:
    print(f"Error: {error.code}: {error.detail}", file=sys.stderr)

def _resolve_agent_type(role: str, agent_type: str | None) -> tuple[str, str]:
    normalized_role = role.strip()
    requested = agent_type.strip() if isinstance(agent_type, str) else ""
    if requested:
        if requested in FIXED_AGENT_TYPES:
            if normalized_role in FIXED_AGENT_TYPES and normalized_role != requested:
                raise ValueError(f"agent-type {requested} cannot use role {normalized_role}")
            if normalized_role in ROLE_AGENT_TYPE_ALIASES and ROLE_AGENT_TYPE_ALIASES[normalized_role] != requested:
                raise ValueError(f"agent-type {requested} cannot use role {normalized_role}")
            return requested, "formal"
        if requested == GENERIC_AGENT_TYPE:
            if normalized_role in FIXED_AGENT_TYPES or normalized_role in ROLE_AGENT_TYPE_ALIASES:
                raise ValueError("agent-type worker requires non-fixed role")
            return requested, "advisory"
        raise ValueError("agent-type must be cowork-research, cowork-implement, cowork-check, or worker")
    if normalized_role in FIXED_AGENT_TYPES:
        return normalized_role, "formal"
    if normalized_role in ROLE_AGENT_TYPE_ALIASES:
        return ROLE_AGENT_TYPE_ALIASES[normalized_role], "formal"
    return GENERIC_AGENT_TYPE, "advisory"


def cmd_init(args: argparse.Namespace) -> int:
    repo_root = get_repo_root()
    base_dir = subagent_contexts_dir(repo_root)
    runtime_context_id = _next_id(base_dir, args.title)
    task_dir = getattr(args, "execution_task_dir", None)
    try:
        identity = _resolve_host(args.host)
        adapter = args.adapter or identity.adapter
        agent_type, dispatch_kind = _resolve_agent_type(args.role, getattr(args, "agent_type", None))
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    host = identity.id
    if dispatch_kind == "formal" and not task_dir:
        print("Error: fixed agent dispatch requires --execution-task-dir", file=sys.stderr)
        return 1

    context = _initial_context(
        args,
        runtime_context_id=runtime_context_id,
        task_dir=task_dir,
        host=host,
        adapter=adapter,
        agent_type=agent_type,
        dispatch_kind=dispatch_kind,
    )
    if agent_type == "cowork-check" and task_dir:
        task_path = Path(task_dir)
        if not task_path.is_absolute():
            task_path = repo_root / task_path
        previous = build_incremental_review(repo_root, task_path)
        if previous is not None:
            context["assignment"]["previousReview"] = previous
    try:
        initialized = RuntimeContextService(repo_root).initialize(
            runtime_context_id,
            context,
        )
    except RuntimeContextError as error:
        _print_runtime_error(error)
        return 1
    siblings, host_background = _init_dispatch_facts(
        context,
        repo_root=repo_root,
        task_dir=task_dir,
        runtime_context_id=runtime_context_id,
    )
    payload = _init_payload(
        args,
        repo_root=repo_root,
        runtime_context_id=runtime_context_id,
        logical_context_key=initialized.logical_context_key,
        host=host,
        agent_type=agent_type,
        task_dir=task_dir,
        dispatch_kind=dispatch_kind,
        siblings=siblings,
        host_background=host_background,
    )
    print(json.dumps(payload, ensure_ascii=False))
    return 0


def _initial_context(
    args: argparse.Namespace,
    *,
    runtime_context_id: str,
    task_dir: str | None,
    host: str,
    adapter: str,
    agent_type: str,
    dispatch_kind: str,
) -> dict:
    allowed_context = [
        {"file": item, "reason": "prompt-named context"}
        for item in args.allowed_context
    ]
    assignment: dict = {
        "title": args.title,
        "goal": args.goal or args.title,
        "allowed_context": allowed_context,
        "expected_output": args.expected_output,
        "source": args.source,
    }
    slice_name = (getattr(args, "slice", None) or "").strip()
    if slice_name:
        assignment["slice"] = slice_name
    owned_paths: list[str] = []
    for path in getattr(args, "owns", None) or []:
        normalized = normalize_relative_path(path)
        if normalized:
            owned_paths.append(normalized)
    if owned_paths:
        assignment["owned_paths"] = owned_paths
    return {
        "schema_version": 2,
        "runtime_context_id": runtime_context_id,
        "scope": "subagent",
        "host": host,
        "adapter": adapter,
        "agent_type": agent_type,
        "role": args.role,
        "task_dir": task_dir,
        "parent_context_key": resolve_context_key(),
        "transport": {
            "kind": "prompt",
            "key": "cowork_runtime_context_id",
        },
        "assignment": assignment,
        "authority": {
            "may_start_task": False,
            "may_resume_main": False,
            "may_archive": False,
            "may_commit": False,
            "may_spawn": False,
        },
        "status": "pending",
        "dispatch_kind": dispatch_kind,
        "created_at": _now(),
        "bound_context_key": None,
        "closed_at": None,
    }


def _init_payload(
    args: argparse.Namespace,
    *,
    repo_root: Path,
    runtime_context_id: str,
    logical_context_key: str,
    host: str,
    agent_type: str,
    task_dir: str | None,
    dispatch_kind: str,
    siblings: list[str],
    host_background: str,
) -> dict:
    host_context_key = _suggest_host_context_key(host, runtime_context_id)
    return {
        "id": runtime_context_id,
        "runtimeContextId": runtime_context_id,
        "cowork_runtime_context_id": runtime_context_id,
        "hostContextKey": host_context_key,
        "cowork_host_context_key": host_context_key,
        "agentType": agent_type,
        "role": args.role,
        "taskDir": task_dir,
        "dispatchKind": dispatch_kind,
        "siblings": siblings,
        "parallelizable": bool(siblings) and host_background in ("native", "shim"),
        "hostBackground": host_background,
        "runtimeContextFile": _relative(
            repo_root,
            runtime_context_path(repo_root, runtime_context_id),
        ),
        "logicalSessionFile": _relative(
            repo_root,
            sessions_dir(repo_root) / f"{logical_context_key}.json",
        ),
        "promptTransport": (
            f"cowork_runtime_context_id: {runtime_context_id}\n"
            f"cowork_host_context_key: {host_context_key}"
        ),
        "bindCommand": f".cowork-flow/run subagent bind {runtime_context_id} {host_context_key}",
    }


def _find_subagent(repo_root: Path, runtime_context_id: str) -> dict:
    context = RuntimeContextService(repo_root).load(runtime_context_id)
    if not context:
        raise FileNotFoundError(runtime_context_id)
    return context


def cmd_status(args: argparse.Namespace) -> int:
    repo_root = get_repo_root()
    try:
        context = _find_subagent(repo_root, args.subagent_id)
    except FileNotFoundError:
        print(f"Error: subagent not found: {args.subagent_id}", file=sys.stderr)
        return 1
    print(json.dumps(context, ensure_ascii=False, indent=2) + "\n", end="")
    return 0


def cmd_prompt(args: argparse.Namespace) -> int:
    """Render a paste-ready dispatch prompt for one runtime context.

    Host-neutral by design: the two transport lines the runtime parses,
    then generic pointers the child resolves itself via the CLI.
    """
    repo_root = get_repo_root()
    try:
        context = _find_subagent(repo_root, args.subagent_id)
    except FileNotFoundError:
        print(f"Error: subagent not found: {args.subagent_id}", file=sys.stderr)
        return 1
    assignment = context.get("assignment")
    assignment = assignment if isinstance(assignment, dict) else {}
    host_context_key = _suggest_host_context_key(
        str(context.get("host") or ""),
        args.subagent_id,
    )
    lines = [
        f"cowork_runtime_context_id: {args.subagent_id}",
        f"cowork_host_context_key: {host_context_key}",
        "",
        "First read your assignment; do not infer it from this prompt:",
        f".cowork-flow/run subagent status {args.subagent_id}",
        f"Goal: {assignment.get('goal') or context.get('title') or ''}",
        f"Expected output: {assignment.get('expected_output') or ''}",
    ]
    slice_name = assignment.get("slice")
    owned = [str(path) for path in (assignment.get("owned_paths") or [])]
    if slice_name or owned:
        lines.append(f"Slice: {slice_name or '(unnamed)'}")
        if owned:
            lines.append(f"Owned paths: {', '.join(owned)}")
    if isinstance(assignment.get("previousReview"), dict):
        lines.append(
            "Incremental review: read assignment.previousReview through "
            "`subagent status` and verify prior findings and the repair delta "
            "before judging; it is navigation only, not current proof."
        )
    task_dir = str(context.get("task_dir") or "")
    siblings = (
        RuntimeContextService(repo_root).parallel_candidates(
            task_dir=task_dir,
            agent_type=str(context.get("agent_type") or ""),
            owned_paths=owned,
            exclude_id=args.subagent_id,
        )
        if task_dir
        else []
    )
    host_background = _host_background(repo_root, str(context.get("host") or ""))
    parallelizable = bool(siblings) and host_background in ("native", "shim")
    lines.extend(
        [
            "",
            "Parallel dispatch (advisory, not assignment): "
            f"siblings={', '.join(siblings) if siblings else 'none'} "
            f"parallelizable={'true' if parallelizable else 'false'} "
            f"hostBackground={host_background} "
            "(default to background dispatch when hostBackground is native or shim; "
            "parallelizable=false only means no concurrent sibling).",
        ]
    )
    print("\n".join(lines))
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    repo_root = get_repo_root()
    task_dir = getattr(args, "task", None)
    if task_dir:
        candidate = Path(task_dir)
        if candidate.is_absolute():
            try:
                candidate = candidate.resolve().relative_to(repo_root.resolve())
            except ValueError:
                pass
        task_dir = candidate.as_posix()
    service = RuntimeContextService(repo_root)
    contexts = service.list_contexts(
        task_dir=task_dir,
        open_only=bool(getattr(args, "open", False)),
    )
    if not contexts:
        print("no subagent contexts")
        return 0
    for context in contexts:
        assignment = context.get("assignment")
        assignment = assignment if isinstance(assignment, dict) else {}
        owned = [str(path) for path in (assignment.get("owned_paths") or [])]
        if not owned and context.get("agent_type") == "cowork-implement":
            owns = ALL_PATHS
        else:
            owns = ",".join(owned) or "-"
        context_task_dir = str(context.get("task_dir") or "")
        siblings = (
            service.parallel_candidates(
                task_dir=context_task_dir,
                agent_type=str(context.get("agent_type") or ""),
                owned_paths=owned,
                exclude_id=str(context.get("runtime_context_id") or ""),
            )
            if context_task_dir
            else []
        )
        print(
            f"{context.get('runtime_context_id', '?')}  "
            f"{context.get('status', 'unknown')}  "
            f"{context.get('agent_type', 'unknown')}  "
            f"{context.get('task_dir') or '-'}  "
            f"slice={assignment.get('slice') or '-'}  "
            f"owns={owns}  "
            f"siblings={len(siblings)}"
        )
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    if args.status not in VALID_STATUSES:
        print(f"Error: status must be one of {', '.join(sorted(VALID_STATUSES))}", file=sys.stderr)
        return 1
    repo_root = get_repo_root()
    try:
        context = _find_subagent(repo_root, args.subagent_id)
    except FileNotFoundError:
        print(f"Error: subagent not found: {args.subagent_id}", file=sys.stderr)
        return 1
    try:
        context = RuntimeContextService(repo_root).update(
            args.subagent_id,
            status=args.status,
            note=args.note,
        )
    except RuntimeContextError as error:
        _print_runtime_error(error)
        return 1
    if context is None:
        print(f"Error: subagent not found: {args.subagent_id}", file=sys.stderr)
        return 1
    print(f"subagent {args.subagent_id} status={args.status}")
    return 0


def cmd_bind(args: argparse.Namespace) -> int:
    repo_root = get_repo_root()
    try:
        context = RuntimeContextService(repo_root).bind(
            args.subagent_id,
            args.context_key,
        )
    except RuntimeContextError as error:
        _print_runtime_error(error)
        return 1
    if context is None:
        print(f"Error: cannot bind runtime context: {args.subagent_id}", file=sys.stderr)
        return 1
    print(json.dumps(context, ensure_ascii=False, indent=2) + "\n", end="")
    return 0


def cmd_evidence(args: argparse.Namespace) -> int:
    repo_root = get_repo_root()
    try:
        note = _note_from_stdin() if args.note_stdin else args.note
    except InputPayloadError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    try:
        context = RuntimeContextService(repo_root).evidence(
            args.subagent_id,
            note=note,
            artifact=getattr(args, "artifact", None),
            changed_fingerprint=getattr(args, "changed_fingerprint", None),
        )
    except RuntimeContextError as error:
        _print_runtime_error(error)
        return 1
    if context is None:
        print(f"Error: subagent not found: {args.subagent_id}", file=sys.stderr)
        return 1
    entries = context.get("evidence") or []
    print(f"subagent {args.subagent_id} evidence entries={len(entries)}")
    return 0


def cmd_close(args: argparse.Namespace) -> int:
    repo_root = get_repo_root()
    try:
        closed = RuntimeContextService(repo_root).close(args.subagent_id)
    except RuntimeContextError as error:
        _print_runtime_error(error)
        return 1
    if not closed:
        print(f"Error: subagent not found: {args.subagent_id}", file=sys.stderr)
        return 1
    print(f"subagent {args.subagent_id} closed")
    return 0


def cmd_check_review(args: argparse.Namespace) -> int:
    repo_root = get_repo_root()
    task_dir = Path(args.task_dir)
    if not task_dir.is_absolute():
        task_dir = repo_root / task_dir
    try:
        if args.findings_stdin:
            findings = _findings_from_stdin()
        else:
            findings = [_finding_from_argument(raw) for raw in args.finding or []]
    except InputPayloadError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    try:
        receipt = submit_review_receipt(
            RuntimeContextService(repo_root),
            task_dir,
            context_id=args.subagent_id,
            result=args.result,
            findings=findings,
            changed_fingerprint=args.changed_fingerprint,
            # The bound key is a *host context* key (subagent bind records it),
            # so the session key to compare against is the host one; None when
            # this environment carries no such evidence.
            session_context_key=resolve_host_context_key({}),
        )
    except ReviewReceiptError as error:
        print(f"Error: {error.code}: {error.detail}", file=sys.stderr)
        return 1
    print(json.dumps(receipt, ensure_ascii=False))
    return 0


def _add_init_command(subparsers: argparse._SubParsersAction) -> None:
    init = subparsers.add_parser("init", help="Create runtime subagent context")
    init.add_argument("--title", required=True)
    init.add_argument("--role", default="subagent")
    init.add_argument("--agent-type")
    init.add_argument("--execution-task-dir", default=argparse.SUPPRESS)
    init.add_argument("--source", default="auto")
    init.add_argument("--goal")
    init.add_argument("--expected-output", default="Files changed, validation commands, and blockers.")
    init.add_argument("--allowed-context", action="append", default=[])
    init.add_argument("--slice", default=None, help="Slice name this child owns")
    init.add_argument(
        "--owns",
        action="append",
        default=[],
        help="Owned repository-relative path (repeatable); overlapping claims of an open implement context fail closed",
    )
    init.add_argument("--host", default=None)
    init.add_argument("--adapter", default=None)
    init.set_defaults(func=cmd_init)


def _add_status_command(subparsers: argparse._SubParsersAction) -> None:
    status = subparsers.add_parser("status", help="Print subagent runtime context")
    status.add_argument("subagent_id")
    status.set_defaults(func=cmd_status)


def _add_prompt_command(subparsers: argparse._SubParsersAction) -> None:
    prompt = subparsers.add_parser(
        "prompt",
        help="Render a paste-ready dispatch prompt for a runtime context",
    )
    prompt.add_argument("subagent_id")
    prompt.set_defaults(func=cmd_prompt)


def _add_list_command(subparsers: argparse._SubParsersAction) -> None:
    listing = subparsers.add_parser(
        "list",
        help="List subagent runtime contexts (open-first inventory)",
    )
    listing.add_argument("--task", default=None, help="Only contexts of this task directory")
    listing.add_argument("--open", action="store_true", help="Only contexts not yet closed")
    listing.set_defaults(func=cmd_list)


def _add_update_command(subparsers: argparse._SubParsersAction) -> None:
    update = subparsers.add_parser("update", help="Update subagent runtime status")
    update.add_argument("subagent_id")
    update.add_argument("--status", required=True)
    update.add_argument("--note")
    update.set_defaults(func=cmd_update)


def _add_bind_command(subparsers: argparse._SubParsersAction) -> None:
    bind = subparsers.add_parser("bind", help="Bind host session to runtime context")
    bind.add_argument("subagent_id")
    bind.add_argument("context_key")
    bind.set_defaults(func=cmd_bind)


def _add_evidence_command(subparsers: argparse._SubParsersAction) -> None:
    evidence = subparsers.add_parser(
        "evidence",
        help="Append an evidence entry to a runtime context (does not move task status)",
    )
    evidence.add_argument("subagent_id")
    note = evidence.add_mutually_exclusive_group(required=True)
    note.add_argument("--note")
    note.add_argument("--note-stdin", action="store_true")
    evidence.add_argument("--artifact", default=None)
    evidence.add_argument("--changed-fingerprint", default=None)
    evidence.set_defaults(func=cmd_evidence)


def _add_close_command(subparsers: argparse._SubParsersAction) -> None:
    close = subparsers.add_parser("close", help="Close subagent runtime context")
    close.add_argument("subagent_id")
    close.set_defaults(func=cmd_close)


def _add_check_review_command(subparsers: argparse._SubParsersAction) -> None:
    check_review = subparsers.add_parser(
        "check-review",
        help=(
            "Record an independent review receipt for a task (only a bound "
            "cowork-check context can submit)"
        ),
    )
    check_review.add_argument("subagent_id")
    check_review.add_argument(
        "--task-dir",
        dest="task_dir",
        required=True,
        help="Task under review (repo-relative or absolute)",
    )
    check_review.add_argument("--result", required=True, choices=("pass", "fail"))
    check_review.add_argument(
        "--changed-fingerprint",
        dest="changed_fingerprint",
        required=True,
        help="Fingerprint of the change set this review covers",
    )
    findings = check_review.add_mutually_exclusive_group()
    findings.add_argument(
        "--finding",
        action="append",
        default=[],
        help=(
            "Review finding as a JSON object (repeatable), using the review "
            "report keys: clause, command, negativeProof (command and "
            "negativeProof may be null for a judgment no command decides)"
        ),
    )
    findings.add_argument(
        "--findings-stdin",
        action="store_true",
        help="Read a UTF-8 JSON array of finding objects from standard input",
    )
    check_review.set_defaults(func=cmd_check_review)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Runtime-context scoped subagent state",
        parents=[build_internal_execution_context_parser()],
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    _add_init_command(subparsers)
    _add_status_command(subparsers)
    _add_prompt_command(subparsers)
    _add_list_command(subparsers)
    _add_update_command(subparsers)
    _add_bind_command(subparsers)
    _add_evidence_command(subparsers)
    _add_close_command(subparsers)
    _add_check_review_command(subparsers)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
