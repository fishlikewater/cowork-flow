# Evidence Completion Contract

**Task completion moves from "the process ran" to "the evidence is complete": the
decision-anchor acceptance criteria (AC) are machine-queryable facts, and the
completion gate verifies that an evidence record exists for every AC.**

The gate only decides existence facts (AC declared, checkbox state, evidence
entry present or not). File-change diagnostics are separate; whether one piece
of evidence really proves its AC is a review judgement.

## Evidence records: `evidence.jsonl`

An append-only JSONL file in the task directory, written by the implementer (main
session or subagent) during implementation; the runtime only reads it:

```json
{"ac": "AC-001", "kind": "test", "ref": "tests/test_ac_evidence.py", "note": "covers the three-state assertion", "recordedAt": "2026-10-06", "by": "cwf-cli-1004"}
```

| Field | Required | Meaning |
|---|---|---|
| `ac` | yes | the corresponding AC id (`AC-xxx`, matching the decision-anchor) |
| `kind` | yes | `test` (automated test), `command` (command plus exit code), `manual` (hand-recorded verification) |
| `ref` | yes | where the evidence points: test file/case, command, or the location of the manual record; a non-empty string |
| `baselineFingerprint` | no | for a file-backed `test` record, 64 hexadecimal digits representing the SHA-256 of the file's raw bytes at verification time |
| `note` | no | the core assertion in one sentence |
| `recordedAt` | no | ISO date |
| `by` | no | writer session/actor identifier |

Malformed rows, missing fields, and unknown `kind` values are skipped by the
reader (matching the context JSONL tolerance); the gate only looks at valid
records.

## Read-only file-change diagnostics

When recording a file-backed test, the implementer may calculate and copy its
baseline at verification time, for example:

```shell
python -c "from hashlib import sha256; from pathlib import Path; print(sha256(Path('tests/test_ac_evidence.py').read_bytes()).hexdigest())"
```

The baseline is per file, not per case, and is not the 16-digit review change
fingerprint. The runtime never creates or backfills it. Missing or invalid
baselines do not invalidate otherwise valid evidence.

The diagnostic resolves only `kind: test` references naming a single unquoted
repository-relative file, optionally followed by `::case`, `::Class::case`, or
a case with a bracketed parameter ID. `./` and both slash styles are accepted;
the output preserves the original `ref`. Whitespace in the path (including
its ends), command/list syntax, wildcards, absolute paths and `..` segments
are not allowed. The resolved target must stay inside the repository and, if
present, must be a regular file. A reference through a non-directory path
component is unresolvable. Windows device names are invalid on Windows.
Nothing runs the selector or command.

| Status | Meaning |
|---|---|
| `unresolvable` | Not a file-backed test reference, invalid or ambiguous path/selector, escaping or invalid link, or non-regular target. |
| `undetermined` | No valid file baseline, or an OS error prevents inspection. No file content is read without a valid baseline. |
| `missing` | The reference is valid and has a valid baseline, but the file is absent. Without a valid baseline, an otherwise valid missing file is `undetermined`. |
| `unchanged` | The current file's raw bytes match the recorded SHA-256. This does not mean the test has passed or that the evidence still proves the AC. |
| `modified` | The raw bytes differ from the recorded SHA-256. |

`run state <task> --json` and MCP `task_state` expose `evidenceFreshness`;
project board JSON exposes `evidence.freshness` on each visible card. Each is an
array of `{ac, ref, status, reason}` in valid evidence record order, or `[]`
when there are no records. Reasons are short codes, not file contents or OS
exception text. The project board diagnoses only the tasks shown after filtering
and applying the archive limit. One request hashes each resolved file at most
once; the next request reads it anew. The terminal board counts the same
diagnoses without reading files again. Navigation, task lists, injection,
evidence coverage, review fingerprints and completion gates do not use these
diagnostics.

## Completion gate

The completion action of `task next <dir> --run` appends four stable codes to the
direct lifecycle checks:

| code | Triggering fact | Exemption |
|---|---|---|
| `LIFECYCLE-AC-001` | an unchecked AC row exists | none — do the work, or tick the completed rows |
| `LIFECYCLE-AC-002` | a declared AC has no valid evidence record | `--allow-missing-evidence` (recorded in task.json `meta.evidenceExempt`, with `at`, `flag`, `by`, and the `missing` detail list) |
| `LIFECYCLE-AC-003` | `gateProfile=strict` and decision-anchor yields no AC row | none — a strict task was already required to declare ACs at start, so reading none at completion has only three explanations: the anchor was rewritten, the task was created wrongly, or the anchor is undecodable (corrupted encoding) |
| `LIFECYCLE-AC-004` | `gateProfile=strict` and the ac_evidence module cannot be imported | none — a broken module is not "nothing to check"; the message carries the original exception, and you rerun once the runtime install is fixed |

- The first two codes can appear together; `--allow-missing-evidence` waives
  `LIFECYCLE-AC-002` only, never `003`/`004`.
- **Compatibility path**: a legacy task with no `gateProfile` (every pre-existing
  task) triggers none of these gates when the decision-anchor is missing, declares
  no AC row, or the ac_evidence module is unreadable — item by item identical to
  the behavior before this contract.
- **Strict path**: a `gateProfile=strict` task re-verifies AC existence and
  evidence-module availability at completion — the start-time AC declaration
  requirement does not lapse because completion cannot read it.
- The `meta.evidenceExempt` trace does not accumulate: retries leave only the
  latest completion result.
- **An exemption record must name which items were waived and who approved it**:
  `meta.evidenceExempt` = `{"at", "flag": "--allow-missing-evidence",
  "by": <actor or null>, "missing": [<AC id>…]}`. `by` is the resolved session
  actor, or `null` when none resolves — **not** a stand-in borrowed from
  `creator`/`assignee`. Both the completion output and the archive output print
  this record item by item (the completion output reads the `task.json` just
  written), so "what was recorded" and "what was printed" cannot tell two different
  stories; with no exemption, no exemption rows are printed at all.

## Injection and fact view

- Decision-anchor injection block: a task that declares ACs appends one row
  `AC evidence: <with evidence>/<total>` after the `Acceptance:` row, plus
  ` missing=<comma-separated ids, at most 5>` when any are missing; the three lines
  (Python / zcode shim / opencode plugin) render byte-identically in the same
  format — the Python renderer and the zcode shim are locked by matrix tests,
  and the opencode plugin transports that same output.
- `run state <task> --json` / the MCP fact view: `evidenceCoverage: {total,
  withEvidence, missing[]}`; `null` when no AC is declared.

## Boundaries

- The runtime never writes evidence for you, and never "plays out" the command
  behind an AC to fabricate a record.
- It does not parse AC prose semantics; a missing checkbox on an `AC-xxx` row
  parses as incomplete.
- This contract does not change the file-scope gate or the AC gate; MCP write
  tools still refuse by default (`fact-layer-access.md`).
