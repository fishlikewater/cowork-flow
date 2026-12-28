# Team collaboration

[中文](team.md) | English

When several people, branches, or worktrees use cowork-flow together, task state lives in the repository while runtime state lives locally. This page covers what to commit, why a binding stops resolving after a branch switch, what executor and assignee each mean, and how to repair conflicts.

## What to commit, what to ignore

- Commit: `.cowork-flow/tasks/`, `.cowork-flow/plans/`, the project-owned directories under `.cowork-flow/spec/` (`backend/`, `frontend/`, `guides/`, `references/`), `.cowork-flow/config.yaml`, and `AGENTS.md`.
- Ignore: `.cowork-flow/.runtime/`. On the first runtime write, cowork-flow creates `.runtime/.gitignore` automatically (containing `*` and `!.gitignore`), so locks, session bindings, operation logs, and state snapshots stay out of git.
- Do not commit `.runtime` by hand; if an earlier version already committed it, see the cleanup section below.
- `project sync` only updates framework-managed files; tasks, plans, and project-owned specs are preserved by default.

## Branches and worktrees

- Tasks and plans follow the branch. After switching to a branch that does not contain the current task, the session binding still points at the old path but the directory is gone; the hook and CLI report "task directory not found" and suggest switching back or rebinding explicitly instead of creating a duplicate task.
- Rebind: after returning to the branch that contains the task, run `./.cowork-flow/run task next <task-dir>`; or pick an existing task with `task next --list`.
- Each worktree has its own `.runtime/`, so session bindings, locks, and state snapshots are not shared; task files follow each worktree's checked-out branch.
- Do not advance the same task in parallel worktrees: different checkouts hold different copies of `task.json`, and runtime locks only protect a single working tree.
- Task lease: `task.json.meta.lease` records where the task was last started (`executor`, `branch`, `head`, `at`). It answers "which branch owns this task" as a queryable fact, not a lock; `complete` releases it, and completing from another branch is refused unless `--takeover` confirms completing there and dropping the lease. The board (`task next --list --json` and MCP `task_list`) carries a `lease` field per task, and `doctor` warns with `TASK-HYGIENE-LEASE-BRANCH-MISMATCH` for in-progress or review (`in_progress`/`review`) tasks when the current branch differs from the lease branch.
- Starting the same task from another branch is refused with `LIFECYCLE-LEASE-001`; when the move is intended, pass `--takeover` at start or use `--adopt` for an active task, and the lease is rewritten to the current branch and HEAD. Without git or on detached HEAD, branches are not compared (`lease.branch` stays `null`), so CI keeps working.
- Working rule: **one task, one branch**. Start different tasks for parallel work; after merging a task branch, keep the lease that matches the target branch and `--adopt` on that branch to continue; completing on that branch directly needs `--adopt` first, or `--takeover` on `complete`.
- To advance several tasks in parallel, coordinate through the task board (`task next --list --json`) and dependencies (`--depends-on`), then converge after merging.

## Parallel subagents and slices

- Batch by dependency: the main session coordinates around the real dependencies in the approved plan. Independent research or implementation slices that are ready in the same batch should be dispatched before waiting for the first result. Shared read-only inputs and one final integration check are not dependencies; shared mutable files or unresolved prerequisites are. `parallelizable` is advisory, and an initial `false` does not disable same-batch dispatch when the slices are independent and the host supports background child contexts.
- One slice, one owner: when running slices in parallel, each implement subagent declares its slice and `owned_paths` in the assignment; two open implement slices of the same task must not be equal or be a directory prefix of one another. Closing a slice releases its paths, so a finished slice does not block re-running the same path.
- Omitting `owned_paths` means claiming every path of the task: any implementation context running alongside it is refused with `SUBAGENT-SLICE-001`, and nothing is written.
- `review` is a freeze point: while an implement context is still open, review refuses to advance (`LIFECYCLE-REVIEW-005`); close it first, then review. `start` and `complete` are not affected.
- Read-only work may run in parallel: several `cowork-research` contexts can gather evidence against the same frozen version (for example, behavior/tests and specs/cross-module risk) because they hold no path write locks; each reports raw commands, exit codes, locations, counterexamples, and coverage. Only the one formal `cowork-check` records the review receipt; extra runs are pre-checks only.
- Evidence can be handed over: after verifying binding and return, the main session pipes a UTF-8 JSON object containing the specialist observation to `./.cowork-flow/run.cmd subagent evidence <id> --note-stdin --changed-fingerprint <fp> --artifact "<accessible path>"`. This stores the supplied note, fingerprint, time, and optional reference; it does not capture output, validate claims, or verify that the fingerprint is current. Appending still works after the context closes, and `subagent status <id>` shows the entries. Task acceptance still uses `evidence.jsonl` as defined by `evidence-completion.md`; the two records are not substitutes.
- One final checker: existing `subagent init` fields `allowed_context` and `expected_output` hand the research context IDs, evidence locations, and current fingerprint to the single `cowork-check`; it reads that evidence, compares the current fingerprint, and independently verifies coverage, key commands, and the current diff, supplementing or blocking on missing, conflicting, stale, or mismatched evidence. Reusing specialist evidence does not transfer reviewer responsibility. A `cowork-research` attempt to submit the formal receipt is refused with `REVIEW-RECEIPT-003` and must not write to `review.jsonl`.
- Single signature and closeout: one bound `cowork-check` context may write one receipt only; both `pass` and `fail` consume that signature. A changed judgment or re-review after a receipt has been written creates a new checker context. A submission refused before writing (such as a stale fingerprint, `REVIEW-RECEIPT-009`, an unfinished research handoff, or an unclosed same-task research/implement context, `REVIEW-RECEIPT-010`) does not consume the signature, so the same bound context may retry once the cause is resolved. Before signing, the command recomputes the current fingerprint (again after the ledger read and receipt serialization, immediately before the append) and checks every research ID in `allowed_context` for the same task, a real binding, terminal closure, and latest evidence carrying the same `changedFingerprint`; every `cowork-research` and `cowork-implement` context of the task must also be really closed (`closed` with `closed_at`), whether or not `allowed_context` declared it, and an unfinished one blocks submission with `REVIEW-RECEIPT-010`. Completion then re-checks every runtime context of the task with `LIFECYCLE-REVIEW-007`. A strict non-Tiny task cannot complete until every runtime context for that task is closed with `closed_at`; changing only its status is insufficient.
- Structured input: on Windows, use `subagent check-review ... --findings-stdin` for a strict UTF-8 JSON array of findings and `subagent evidence <id> --note-stdin --changed-fingerprint <fp>` for a research note and fingerprint. Both forms accept an optional BOM, reject empty input, `NaN`/`Infinity`, lone UTF-16 surrogates, malformed, invalidly encoded, wrongly shaped, or mixed input without writing or leaving temporary files, and keep the legacy `--finding` and `--note` options.
- Cross-worktree runs have no runtime mutual exclusion: the runtime lock protects a single working tree only (see above), so conflicts are handled by branch and lease conventions.

## executor vs assignee

- `assignee` is the person: `--assignee` at task creation, used for board ownership and filtering (`task next --list --mine`).
- `executor` is the session identity that currently holds the task: written when `task next <dir> --run` starts it. To continue from another machine or session, take over explicitly with `--adopt`; adoption resets the review baseline and keeps the former executor's audit fields.
- `ownerSessionActive` is only a binding hint: `false` does not mean the task is unowned, and sessions working with an explicit directory or in another worktree never show up as bindings here.
- Hand ownership over with `--adopt`; `--takeover` only applies at start and does not reset the baseline.

## Cross-machine handover

1. The original executor commits and pushes the task directory (`task.json`, `decision-anchor.md`, `implement.jsonl`, and so on).
2. The new executor pulls the branch and runs `./.cowork-flow/run task next <task-dir> --run --adopt`.
3. The handover output lists the former executor, the former baseline, remaining unchecked ACs, and evidence coverage, so work can continue directly.

## Merge conflicts and manual repair

- `task.json` is a fact file, and hand-editing it is a legitimate repair path; after resolving a merge conflict, `task next --validate` and `doctor --all` should report no new errors.
- Cycles, dependencies on missing tasks, empty executors, and similar anomalies fail closed at the start / review gates instead of passing silently.
- Do not hand-edit `_state`: `revision` and `operation_id` are concurrency-control and idempotency metadata.
- After a merge, run `./.cowork-flow/run doctor --all` before continuing.

## Cleaning up a committed .runtime

- `doctor --all` reports `RUNTIME-GIT-HYGIENE-UNIGNORED` (runtime files are not ignored) or `RUNTIME-GIT-HYGIENE-TRACKED` (runtime files are tracked).
- Clean up with `git rm -r --cached .cowork-flow/.runtime`; after committing, the next runtime write creates `.runtime/.gitignore` automatically.
- Cleanup does not delete local files; locks, bindings, and snapshots stay in the working tree.
