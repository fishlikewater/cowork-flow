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
- Before completion, arrange the single independent `cowork-check` the
  completion gate requires: exactly one `cowork-check` records the review
  receipt. Use `task-review`'s **Short Review Handoff** for
  the assignment and evidence locators; do not dispatch extra checkers as
  pre-checks. Use its **Parallel Specialist Review** rule to decide whether
  a material evidence gap justifies read-only specialist work.
- **Independent checker dispatch.** The main session creates the runtime
  context and dispatches an independent `cowork-check` subagent; that child
  binds the context and alone runs `subagent check-review`. The main session
  must not bind itself as the checker or sign on its behalf. Skipping
  specialist research on a single-dimension task never skips this independent
  checker dispatch. Runtime checks binding, one final receipt per task
  fingerprint, structured handoff, and closure; it does not automatically prove
  dispatch origin.
- Close the review surface before dispatching `cowork-check`: close every
  open implement context, then final `implement.jsonl` scope, anchor goal/AC
  text, bound plan, referenced spec bodies. The receipt hashes their content; a post-check edit — even one
  appended scope entry — stales it and forces a re-dispatch (task-review
  `Receipt freshness`). AC ticks and evidence appends are fingerprint-neutral;
  close them before dispatch so the review judges the final state.
- For read-only planning or diagnosis outside final review, independent
  `cowork-research` questions may run side by side when useful.
- **Assign verification ownership before read-only review.** Once
  implementation is frozen, extract every required verification command from
  the approved plan and check for an existing trustworthy result from the same
  task, change version, and execution conditions. Assign exactly one executor
  to each required command; multiple acceptance criteria may share one result,
  but different commands, entrypoints, arguments, platforms, working
  directories, runtimes, or other material conditions stay distinct — even
  when one suite includes the same files as another. If no trustworthy result
  exists, designate its single executor before execution, preferring the
  responsible specialist for read-only checks; the main session is the
  executor for workspace-writing integration commands and runs them before
  freezing the review surface, checking that the tracked version stays
  unchanged. Whenever two or more read-only slices run in the same batch, only
  the designated executor may run a required command: every other assignment
  must explicitly say not to execute that command, and a non-executor slice
  that cannot see the raw result yet reports the verification item as pending
  for the executor instead of running it for corroboration. When a trustworthy
  final-integration result already exists, the main session shares its
  raw-output locator and conditions with all slices instead of executing it
  again. Apply `task-review` for reuse, supplemental-run, and block decisions;
  this Skill does not define an automatic command parser, cache, or scheduler.
- **Share reusable evidence without transferring execution.** For an existing
  trustworthy result, the executor or main session shares its original
  raw-output location and execution conditions with specialists and final
  review; neither specialist review nor final review reruns that command
  without a `task-review` rerun reason. Specialists and final review verify
  provenance from the raw output and relevant test assertions. Citing a shared
  result never makes the citing context its executor. Each verification
  assignment states whether the context is responsible for execution, only
  verifies the source result, or independently seeks counterexamples. If a
  specialist depends on an unfinished shared result, it inspects source and
  counterexamples first, then verifies the result after convergence rather
  than rerunning, waiting on another child, or dispatching another child.
  Unverified gaps require supplemental evidence or an explicit block, never a
  silent skip. Non-executor slices must not rerun a command assigned to
  another context, even for corroboration or a second sample; a generic
  preference for fresh output is not a rerun reason.
- **Keep the main session as coordinator, not a third full-suite runner.**
  After read-only review begins, the main session does not become a third
  full-suite runner duplicating specialist execution: it verifies bindings,
  worktree state, coverage, and raw output, and owns closure. It does not rerun
  commands already assigned to a specialist or `cowork-check`; the existing
  single-receipt rule still applies.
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
