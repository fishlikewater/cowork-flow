# Runtime-context subagent dispatch

Formal `cowork-*` dispatch is identified by runtime context, not by prompt
classification or a prompt handshake.

## Scope

- Formal dispatch uses `cowork-research`, `cowork-implement`, or `cowork-check`.
- The main session owns dispatch, wait, acceptance, and closeout.
- Child agents are leaf executors and must not dispatch, wait for, list, or
  cancel other agents.
- Generic `worker`, `default`, or `explorer` dispatch is advisory only and
  cannot satisfy formal Implement or Check completion.

## Advisory Party Mode

Party Mode discussion children are advisory leaf executors. They communicate through the `party-v2` runtime board for evidence gathering, disagreement surfacing, risk review, and acceptance-signal review. They cannot mutate task status, write code, archive, commit, or coordinate other agents. Their output cannot satisfy formal Implement or Check completion.

The public `party-mode` skill delegates discussion state, current-round board visibility, schema validation, drift warnings, round limits, and final reports to the `party-v2` runtime board controller. The runtime emits host-neutral next actions; it does not change the formal `cowork-*` dispatch protocol and does not satisfy Implement or Check completion. This document remains the formal `cowork-*` dispatch protocol source.

## Runtime Context

Before spawning a formal child, the main session creates:

- `.cowork-flow/.runtime/subagents/<runtime_context_id>.json`
- `.cowork-flow/.runtime/sessions/subagent_<runtime_context_id>.json`

The child receives the runtime id and host context key through the host adapter
transport. The baseline prompt transport is:

```text
cowork_runtime_context_id: <runtime_context_id>
cowork_host_context_key: <host_context_key>
```

Hosts may use env or metadata transport only after the adapter declares and
verifies that support. If `subagent init` emits a suggested host context key,
the parent may use that key unless the host adapter has a stronger stable child
session key.

## Implement Slices

An implement context may declare the ownership slice it works on inside
`assignment`: `slice` (a name) and `owned_paths` (repository-relative paths),
recorded by `subagent init --slice <name> --owns <path>...`. The runtime then
machine-checks slice cleanliness instead of leaving it to prose:

- Initializing an implement context whose `owned_paths` equal, or nest with,
  those of an open (not yet closed) implement context of the same task fails
  closed with `SUBAGENT-SLICE-001`; nothing is written for the rejected
  context, so a refused init leaves no half-state behind.
- A context that declares no `owned_paths` claims **every** path of the task,
  not nothing: any other implement context of the same task is refused beside
  it, whether that context declares a slice or not. `subagent list` shows such
  a context as `(all paths)`.
- Closing a context releases its paths; a finished slice no longer blocks a
  re-run of the same slice.
- Review is a freeze point: while an implement context of the task is still
  open, `review` is refused with `LIFECYCLE-REVIEW-005`. Close the slice
  first; `start` and `complete` are not affected.

`subagent list [--task <task-dir>] [--open]` inventories contexts with their
status and ownership summary, and `subagent prompt <runtime_context_id>`
renders the transport lines plus the assignment pointers as a paste-ready
dispatch prompt.

## Parallel Dispatch Facts

`subagent init`, `subagent prompt`, and `subagent list` surface three advisory
facts for dispatch planning:

- `siblings`: open contexts of the same task whose ownership claims do not
  conflict. Read-only roles (`cowork-research`, `cowork-check`) claim no
  paths; an implement context without `owned_paths` claims every path, so it
  only conflicts with other implement contexts.
- `hostBackground`: the host's declared `backgroundChild` capability, or
  `unknown` when the manifest cannot be read.
- `parallelizable`: true only when `siblings` is non-empty and
  `hostBackground` is `native` or `shim`.

These facts are advisory, not gates: disjoint ownership does not express
dependency, and dispatch order remains the orchestrator's decision. A serial
chain stays valid, and an `experimental` host such as `opencode` never
defaults to parallel dispatch. `parallelizable=false` only means there is no
concurrent sibling context — it does not instruct the orchestrator to force
foreground dispatch on a host whose `hostBackground` is `native` or `shim`.

For an approved task, the main session uses the plan's real dependencies and
these host facts to coordinate work. When independent implement slices are
ready and the host safely supports background children, initialize and dispatch
each slice in the same batch before waiting for the first result, recording
each slice's disjoint `owned_paths`. Shared read-only inputs and one final
integrated verification are not dependencies; shared mutable files or an
unresolved prerequisite are. Only verified child results unlock dependent
work. Conflicts, insufficient capability or authorization, failed binding, and
incomplete results are reported rather than presented as parallel success.

## Binding Gate

The child hook or plugin may resolve `cowork_runtime_context_id` early and bind
the runtime context before injecting workflow state. Because not every host can
prove model-before-execution binding, the child must run this first-step shim
before formal work:

```text
./.cowork-flow/run subagent bind <runtime_context_id> <host_context_key>
```

A valid context is bound to the host child session under
`.cowork-flow/.runtime/sessions/<host_context_key>.json` with
`scope: "subagent"`. Binding the same runtime id to the same key is idempotent;
binding it to a different key must fail.

Verified binding is the formal dispatch acceptance event. The parent must check
that `.cowork-flow/.runtime/subagents/<runtime_context_id>.json` has
`status: "bound"` and `bound_context_key: "<host_context_key>"` before accepting
child output. If binding fails, the child must receive fail-closed subagent state
and must not run main-session start/resume, task activation, archive, commit,
or agent coordination.

## Review Receipt Provenance

A review receipt (`review.jsonl`) is only evidence while the runtime binding it
names still holds, so the completion gate re-reads the fact instead of trusting
the line:

- the receipt's `contextId` must resolve to a runtime context that is
  `scope: "subagent"`, `agent_type: "cowork-check"`, bound to *this* task, and
  was bound to a host session at least once (`bound_at` or `bound_context_key`).
- A context closed *after* the review still counts: closing is what a finished
  checker does.
- A missing or unreadable runtime store is a blocking reason, not a pass —
  otherwise deleting the store and hand-writing a receipt would suffice.

`subagent check-review` also compares the submitting environment's host context
key (`COWORK_FLOW_HOST_CONTEXT_KEY`) with the context's `bound_context_key` and
refuses (`REVIEW-RECEIPT-007`) when they differ. When the host offers no such
evidence the receipt records `bindingEvidence: "declared"` instead of claiming
a proof it does not have.

Only a bound `cowork-check` can submit. A `cowork-research` attempt is refused
with `REVIEW-RECEIPT-003` and must not add anything to `review.jsonl`.

The receipt ledger is single-signature per bound checker context. The submit
operation takes the existing cross-process state lock, re-reads the ledger,
and refuses `REVIEW-RECEIPT-008` when that complete `contextId` already has a
valid receipt. Both `fail` and `pass` consume the slot. A changed judgment or
re-review after a receipt has been written must use a newly dispatched and
independently bound checker context; an older receipt is never overwritten or
deleted. A submission refused before any receipt is written (for example a
stale fingerprint, `REVIEW-RECEIPT-009`, an unfinished declared research
handoff, or an unclosed same-task research/implement context,
`REVIEW-RECEIPT-010`) leaves the slot unused, so the same bound context may
retry once the cause is resolved.

Before writing, `subagent check-review` recomputes the current change
fingerprint and refuses `REVIEW-RECEIPT-009` when the supplied fingerprint is
stale; the recomputation is repeated after the ledger read and receipt
serialization, immediately before the append, so a change made during
validation still blocks the write. If the checker assignment lists research runtime IDs in
`allowed_context`, every listed ID must be a bound, closed `cowork-research`
context for this task with the terminal `closed_at` marker and non-empty
evidence whose latest entry carries the same `changedFingerprint`; otherwise
`REVIEW-RECEIPT-010` blocks the write. The same code also covers the rest of
the task's work: every `cowork-research` and `cowork-implement` context of
this task, declared in `allowed_context` or not, must already be closed with
the close operation's `closed_at` marker, so an unfinished same-task context
blocks submission even when the checker never named it. Setting `status` to
`closed` without that marker is not closure. Completion re-checks every
runtime context of the task with `LIFECYCLE-REVIEW-007`.
An unreadable ledger or an unavailable cross-process lock fails closed with
`REVIEW-RECEIPT-011` and does not consume the signature slot.

**Ceiling:** this makes "a bound checker context exists" machine-checkable. It
does not defend against a forged runtime record — writing
`.cowork-flow/.runtime/**` is out of scope here and would need a signed or
externally rooted record, which is a separate contract.

## Specialist Evidence Handoff

Parallel review reuses the existing runtime evidence rail; it adds no separate
review file, receipt format, or standalone review gate. The existing receipt
submission path enforces the declared research handoff and the same-task work
closure with `REVIEW-RECEIPT-010`; completion re-checks every runtime context
of the task with `LIFECYCLE-REVIEW-007`; a duplicate signature from one
checker context is refused with `LIFECYCLE-REVIEW-006`. Runtime evidence may carry the optional
`changedFingerprint` field. After implementation contexts are closed, the main
session freezes the change set and records its `changeFingerprint` from
`state <task-dir> --json`.

- `cowork-research` specialists report read-only, checkable observations:
  commands, exit codes, key raw output, file locations, counterexamples,
  uncertainty, and covered IDs or clauses. A conclusion-only summary is not
  enough.
- After verifying the child's binding and return, the main session appends the
  observations to that research context with
  `subagent evidence <id> --note-stdin --changed-fingerprint <fp> --artifact
  "<accessible path>"`, piping a JSON object such as
  `{"note":"<coverage, raw observation, location>"}`. The command stores the
  supplied note, fingerprint, time, and optional artifact reference. It does
  not capture raw output, validate claims, or verify that the fingerprint is
  current. Appending is allowed after the research context closes, and the
  entries remain readable with `subagent status <id>`.
- The assignment for the one final `cowork-check` names the research context
  IDs, evidence locations, and frozen fingerprint through existing
  `allowed_context` and `expected_output`. The checker reads that evidence,
  compares the current fingerprint, and independently verifies coverage, key
  commands, artifacts, and the current diff. Missing, conflicting, stale, or
  fingerprint-mismatched evidence is supplemented or blocks; it is never a
  silent pass.
- If a fix changes the frozen version, the main session re-freezes and the
  affected evidence is refreshed before the checker signs. Runtime evidence is
  for specialist handoff only: task acceptance still requires the existing
  `evidence.jsonl` records described by `evidence-completion.md`.

## Structured input transport

Windows callers may pass complex review data through standard input instead
of command-line quoting:

- `subagent check-review ... --findings-stdin` reads one UTF-8 JSON array of
  finding objects. `--finding` remains available, but the two forms are
  mutually exclusive.
- `subagent evidence <id> --note-stdin` reads one UTF-8 JSON object with a
  non-empty string `note`. `--note` remains available, but the two forms are
  mutually exclusive. `--changed-fingerprint` may attach the frozen version
  to that evidence entry.

Both inputs accept a UTF-8 BOM and require strict RFC 8259 JSON: non-standard
`NaN`, `Infinity`, and `-Infinity` constants and strings containing lone
UTF-16 surrogates are rejected, while valid surrogate pairs decode normally.
Empty, malformed, invalidly encoded, or wrong-shaped input returns a non-zero
result and writes nothing on rejection, leaving no ledger entry, runtime
change, or temporary file behind. The legacy `--finding` option applies the
same strict JSON and Unicode checks. The error reports the input problem
without echoing the complete payload.

## Return Acceptance And Closeout

- Converge on the child result before acceptance — via the wait primitive or
  the host's completion signal; the dispatch form (foreground or background)
  is host-determined.
- Confirm no stray running children with the adapter list primitive.
- Verify the child report by checking files, commands, and results; do not
  trust completed text alone.
- Before accepting delegated output, verify the child's changed paths against
  the task scope and the applicable `spec/` requirements from the diff
  (`git diff --stat` / `task next <dir> --validate`): child sessions receive no
  edit-phase hook feedback on hosts whose plugin hooks cover only the main
  session stream, so acceptance-time review is the earliest reliable checkpoint
  for delegated work.
- After completion or failure, close the child with the adapter cancel/close
  primitive and clean the runtime context sessions.
- The child remains a leaf executor and must not dispatch, wait for, list, or
  cancel other agents.

## Cleanup

Closing a child removes:

- `.cowork-flow/.runtime/sessions/<host_context_key>.json`
- `.cowork-flow/.runtime/sessions/subagent_<runtime_context_id>.json`

The subagent context is deleted or marked `closed` until runtime garbage
collection removes it.
