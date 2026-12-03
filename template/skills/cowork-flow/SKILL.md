---
name: cowork-flow
description: Route cowork-flow work through one authoritative workflow entry. Use for starting, resuming, implementing, reviewing, debugging, discussing, or finishing repository work when workflow state and the next allowed operation must be resolved.
---

# Cowork Flow

Use this Skill as the only public workflow router. Do not reproduce lifecycle
rules from other Skills. Do not read or recreate a standalone process-authority document;
`task next`, runtime action specs, Skill command manifests, and `.cowork-flow/spec/` are the
authoritative flow surfaces.

## Resolve State

1. Use the injected `<workflow-state>` when present.
2. If state is absent, run `./.cowork-flow/run task next --json` exactly once.
3. Treat `status`, `allowedOperations`, `requiredArtifacts`,
   `recommendedSkill`, and `blockers` as authoritative.
4. Stop repository mutations when blockers exclude the requested operation.

## Classify Intent

Classify the request into exactly one intent:

- `question`: answer or explain without changing repository state.
- `clarify`: refine goals, boundaries, or acceptance criteria.
- `plan`: create or revise an executable plan.
- `implement`: change code or task artifacts.
- `archive`: archive a completed task and snapshot its bound plan.
- `review`: verify implementation or complete review gates.
- `doubt_review`: run standalone advisory doubt review without lifecycle check dispatch.
- `debug`: diagnose a failure or repeated unsuccessful attempt.
- `discuss`: compare options without advancing task state.
- `batch`: request automated execution of a task graph.

For `question`, answer directly when `answer_questions` is allowed. Do not load
implementation or review Skills.

## Route

Use the `task next` route payload and its `activatedSkill`/`recommendedSkill` fields.
Select at most one public Skill. If the payload has no Skill, follow the allowed
operation directly or report the blocker; never guess a second workflow entry.

Before editing for implement, read `implement.jsonl` and every listed `file` entry.
If `test-first` is listed, read it and write the red test before production code.

## Delegation

Dispatch follows the plan's execution strategy:

- Parallel slices: dispatch one `cowork-implement` per slice, carrying the
  slice brief in the runtime context assignment, including the slice's
  `owned_paths` so the runtime can prove the slices do not overlap; the
  protocol is `.cowork-flow/spec/contracts/subagent-dispatch.md`.
- Before completion, arrange the `cowork-check` dispatch the completion gate
  requires — do not wait for the blocker to tell you. Extra `cowork-check`
  runs are pre-checks only: exactly one `cowork-check` records the review
  receipt.
- Close the review surface before dispatching `cowork-check`: close every
  open implement context, then final `implement.jsonl` scope, anchor goal/AC
  text, bound plan, referenced spec bodies. The receipt hashes their content; a post-check edit — even one
  appended scope entry — stales it and forces a re-dispatch (task-review
  `Receipt freshness`). AC ticks and evidence appends are fingerprint-neutral;
  close them before dispatch so the review judges the final state.
- Parallel read-only work: `cowork-research` children may run side by side;
  dispatch two or three for independent questions instead of widening the
  main context.
- Default to background dispatch when the host supports it; the completion
  signal is the convergence point and acceptance runs after it. Fall back to
  foreground dispatch only when the host lacks background mode or the user
  explicitly requests synchronous execution.
- While a child runs, the main session keeps working on things that never
  touch the child's ground: read-only investigation, runtime-directory work
  (evidence, board, plan drafts, follow-up task drafts), separate worktrees.
- Until convergence, stay off every open child's ground: no edits to the
  tracked worktree or this task's anchor/plan, no current-tree git writes or
  lifecycle transitions, and do not start other tasks.

Public Skills carry workflow guidance. Runtime Gates carry hard enforcement.
Do not recreate an internal protocol layer or another process authority.
