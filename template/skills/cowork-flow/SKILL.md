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

Dispatch follows the approved plan's dependency order and the host's declared
capacity:

- **Dispatch hint is not child identity.** `<codex-dispatch-mode>` is a workflow
  hint, not proof that this session is a child; only a bound runtime context
  or `<workflow-state status="delegated_subtask">` establishes child identity.
  When a main session in `in_progress` or `review` has no bound child context
  and the approved plan has ready independent implement slices, a `sub-agent`
  hint is not permission to skip dispatch or implement the slices directly:
  create each `cowork-implement` runtime context and dispatch the ready batch.
- Parallel implement slices: when the approved plan has ready independent
  implement slices and the host background capability is `native` or `shim`,
  create and dispatch one `cowork-implement` per slice in the same batch before
  waiting for the first child. Carry each slice brief in the runtime context
  assignment, including the slice's `owned_paths`, and register each slice's
  disjoint `owned_paths` for the task before parallel execution so the runtime
  can prove the slices do not overlap; the protocol is
  `.cowork-flow/spec/contracts/subagent-dispatch.md`. Shared final verification
  is not a dependency. `parallelizable=false` on the first child does not
  disable parallel dispatch; it only reflects the siblings known when that child
  initialized.
- Degrade on real constraints: an `experimental` or unsupported host stays
  serial by default. Do not treat slice conflicts, insufficient host capacity,
  exceeded authorization, failed binding, or incomplete child output as success;
  keep conflicting or dependent work serial and report the downgrade reason.
  Unlock dependent slices only after their prerequisites are verified.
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
- After the completion signal, verify each child's binding, owned files,
  commands, and results before accepting output or unlocking dependencies.
  Report actual assignments, downgrade reasons, and failed or unverified items.
- While children run, the main session may do only non-overlapping read-only
  work: read-only investigation and runtime-directory work (evidence, board,
  plan drafts, follow-up task drafts).
- Until convergence, stay off every open child's ground: never edit the same
  tracked worktree while an implement child is open; do not edit this task's
  anchor/plan, run no current-tree git writes or lifecycle transitions, and do
  not start other tasks.

Public Skills carry workflow guidance. Runtime Gates carry hard enforcement.
Do not recreate an internal protocol layer or another process authority.
