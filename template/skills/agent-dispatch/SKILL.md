---
name: agent-dispatch
description: Use inside cowork-flow fixed subagents when handling runtime-context-bound implement, check, or research work. Defines context binding, leaf-agent restrictions, and role output boundaries without owning workflow lifecycle or gates.
---

# Agent Dispatch

Use this Skill only inside fixed subagents such as `cowork-implement`,
`cowork-check`, and `cowork-research`.

## Binding

1. Require `cowork_runtime_context_id` and `cowork_host_context_key` from the
   prompt, host metadata, or environment.
2. Run `.cowork-flow/run subagent bind <runtime_context_id> <host_context_key>`
   before doing task work. On Windows, use `.\.cowork-flow\run.cmd`.
3. If binding fails, or the bound context is missing, closed, invalid, or names
   another agent type, report `needs_context` and stop.
4. Read the task directory and the assignment (`goal`, `expected_output`) from
   the bound runtime context (`./.cowork-flow/run subagent status <id>`); do not
   infer them from prompt text.

## Boundaries

- Act as a leaf executor: do not spawn, wait for, list, or close other agents.
- Run all verification synchronously in the foreground and deliver the role
  output or receipt within this turn; never end the turn waiting for a
  background task — the host may reclaim the leaf context and its background
  children at turn end.
- Do not start, finish, archive, resume, commit, or push workflow state.
- Keep edits and reads inside the assigned runtime context and task scope.
- When the assignment names `owned_paths`, keep every edit inside them; report
  a needed edit outside the slice instead of making it.
- During review evidence collection, `cowork-research` treats the change set as
  read-only: it must never edit code, specs, task state, or receipts, never
  create task-local review artifacts, never call `subagent check-review`, and
  never spawn agents. Read-only is a role contract, not a filesystem lock: the
  main session compares context state and repository changes (`git diff` and
  `git status --short`) before and after dispatch and invalidates affected
  evidence on any out-of-bounds write.
- Treat runtime gates as CLI adapters backed by kernel services; this Skill may
  explain when to run or report them, but does not enforce them.

## Role Outputs

- `cowork-implement`: report changed files, acceptance IDs, exact verification
  commands with working directories, exit codes, key raw output or accessible
  artifacts (including failures and skips), and spec updates or why none were
  needed.
- `cowork-check`: before judging, read the specialist runtime evidence handed
  off through `allowed_context` / `expected_output` (or by context ID with
  `subagent status <id>`), including actual executor, artifacts, coverage, and
  frozen `changeFingerprint`. Independently verify its coverage, key commands,
  artifacts, and the current diff against the current `changeFingerprint`; do
  not redo trustworthy same-version specialist checks from scratch, and do not
  trust only a main-session summary. Apply `task-review`'s `Reuse`,
  `Rerun`, and `Block` decisions to each verification item. Independently judge
  every acceptance criterion and applicable spec against the current diff and
  applicable requirements, including cross-module counterexamples; report the
  specific uncovered requirement when tests pass but leave a business
  counterexample or required assertion unproved. When
  `assignment.previousReview` is present, verify each prior finding against current raw
  evidence, inspect changed/added/removed affected behavior and the current
  spec/anchor scope, then still judge every acceptance criterion and applicable
  spec. Treat the prior receipt and unchanged paths as navigation only, never
  as current proof; a missing snapshot requires full review, and an absent
  previousReview keeps the existing full-review flow. Only one bound `cowork-check`
  signs the complete round via `subagent check-review`; missing, conflicting,
  stale, or mismatched-fingerprint evidence must be supplemented or block, and
  any changed version must be re-frozen with affected evidence refreshed
  before signing. When available evidence is insufficient and cannot be safely
  supplemented, block and do not spawn subagents. A bound checker context may
  write at most one receipt; `fail` and `pass` both consume that slot, so a
  changed judgment or re-review after a receipt has been written requires a
  newly bound checker context after a repair and new fingerprint. Close an unsigned checker before replacing it; list current research IDs in structured allowed_context. A refusal before writing (a stale fingerprint,
  an unfinished declared research handoff, or an unclosed same-task
  research/implement context) leaves the slot unused, so the same context may
  retry. A stale fingerprint is `REVIEW-RECEIPT-009`; research handoff and
  same-task work closure are `REVIEW-RECEIPT-010`. The completion gate
  re-checks every runtime context of the task with `LIFECYCLE-REVIEW-007`.
  Close every runtime context for the task after the final receipt before
  completing a strict non-Tiny task. Report findings, resolutions, test intent
  review, machine gate review, Definition of Done coverage, and each
  verification item's decision and provenance (`self-executed`, `verified
  reference`, or `rerun` and reason), never presenting a cited result as
  self-executed. Independent checker dispatch: the main session creates the
  runtime context and dispatches an independent `cowork-check` subagent; that
  child binds the context and alone runs `subagent check-review`. The main
  session must not bind itself as the checker or sign on its behalf. Skipping
  specialist research on a single-dimension task never skips this independent
  checker dispatch. Runtime checks binding, one final receipt per task fingerprint,
  fingerprint, declared handoff, and closure; it does not automatically prove
  dispatch origin. Reuse applies only to results produced under the current
  frozen fingerprint; after any fingerprint change, re-freeze and obtain
  evidence matching the new fingerprint, never relabeling results from an
  earlier version.
- `cowork-research`: deliver read-only evidence only, never a receipt or an
  acceptance pass/fail judgment. For each assigned coverage ID and path or
  clause, report actual commands, exit codes, key raw output, files with line
  numbers, counterexamples, and uncertainty, plus the actual executor
  (`self-executed` or `verified reference`), frozen `changeFingerprint`, exact
  commands and working directories, relevant runtime/tool versions and
  result-affecting configuration, coverage, and accessible artifacts (including
  failures and skips), not conclusion-only summaries. A research receipt
  submission is rejected with `REVIEW-RECEIPT-003`; it must leave no
  `review.jsonl` entry on disk. If the assignment names another executor for a
  required command, do not run that command yourself; verify the provided raw
  result or report the item as pending, never rerun it for corroboration.

For complex findings and evidence notes on Windows, use the structured stdin
forms `subagent check-review ... --findings-stdin` and `subagent evidence <id>
--note-stdin`. They accept strict UTF-8 JSON (with or without BOM), reject
`NaN`/`Infinity`, lone UTF-16 surrogates, malformed or mixed input without
writing, and preserve the legacy `--finding` and `--note` forms.
