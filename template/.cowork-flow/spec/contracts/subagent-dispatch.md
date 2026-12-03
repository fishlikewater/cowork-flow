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

**Ceiling:** this makes "a bound checker context exists" machine-checkable. It
does not defend against a forged runtime record — writing
`.cowork-flow/.runtime/**` is out of scope here and would need a signed or
externally rooted record, which is a separate contract.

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
