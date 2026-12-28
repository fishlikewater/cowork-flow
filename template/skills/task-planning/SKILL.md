---
name: task-planning
description: Use when requirements are clear enough to turn into an executable multi-step cowork-flow implementation plan.
---

# Task Planning

Create a plan that another agent can execute without guessing.

## Inputs

Before writing a plan, confirm the request has an executable scope, acceptance criteria, and intended behavior. If those are missing, ask for clarification.

Read:

- Active task `decision-anchor.md`.
- The installed `.cowork-flow/templates/plan-template.md`.
- Relevant decision-anchor, design, guide, or spec files.
- Relevant `.cowork-flow/spec/` indexes and target specs.
- `.cowork-flow/spec/guides/index.md` for non-trivial, ambiguous, cross-layer, or reusable-work planning.
- Files that define the contracts being changed.
- Recent history of every target file: `git log --oneline -10 -- <file>`; for a gitignored live copy, query its tracked `template/` source path. When an existing function already exceeds the 60-line soft budget, `git blame -L <start>,<end> -- <file>`.

## Plan Shape

Save plans to `.cowork-flow/plans/YYYY-MM-DD-<slug>.md` unless the user asks for another path.

Use the installed `.cowork-flow/templates/plan-template.md` as the plan skeleton. It carries the execution rule, header table, goal and acceptance sections, global constraints, file boundaries, the per-task brief fields, and the final verification section, so this Skill does not restate them.

If the installed template is missing, stop and report it (run `cwf project sync .` to install it); do not invent a replacement shape.

The template is distributed at install time for the project language configured in `.cowork-flow/config.yaml` (`zh-CN` by default, or `en-US`). Write the plan in that language. Keep the template's machine-readable goal line and `AC-NNN` identifiers unchanged so task creation and workflow gates can parse them. Do not translate paths, commands, code identifiers, or spec file names.

### Skeleton Generation

Generate the first version from the installed template instead of retyping its structure:

```bash
./.cowork-flow/run plan new --title "<plan title>" --slug <ascii-slug>
```

`plan new` replaces the title placeholder, writes `.cowork-flow/plans/YYYY-MM-DD-<slug>.md`, and refuses to overwrite an existing plan unless `--force` is explicit. Fill the generated skeleton; do not invent a second plan shape. If the installed template is missing, the command stops with a `cwf project sync .` hint.

### Plan Readiness Gate

After filling the plan and anchor, finalize them before human review:

```bash
./.cowork-flow/run plan finalize <task-dir>
```

`plan finalize` checks the plan and anchor for template shape, concrete section content, AC rows, complete task briefs, verification commands, matching goal/AC text, the spec-check result, and a non-empty `implement.jsonl`. On success it writes `task.json.meta.planReady` with plan/anchor digests.

New strict non-Tiny tasks require this snapshot at start. Present the finalized plan and anchor for human review; start only verifies that the reviewed files have not changed. If either file changes after finalize, run `plan finalize` again and re-review before starting. Tiny and legacy tasks keep their existing exemptions.

### Plan Style: Task Briefs, Not Design Docs

Plans exist to prevent implementation drift. They must guide implementation by pinning task order, file boundaries, key symbols, the core patch shape, test proof, completion conditions, and prohibited drift. They are not architecture essays and must not explain every possible option.

Do not write option-comparison tables unless the user explicitly asks. Do not copy complete implementations into the plan. The plan should expose the core patch shape: where to change, what behavior changes, what key branch or pseudocode should guide the edit, how tests prove it, and which boundaries must not be crossed.

Fill the template in order: header table and goal first, then acceptance criteria, global constraints, file boundaries, one task brief per executable step, and a final verification section. Do not add a second plan shape or rename the template sections.

## Task Rules

- Classify the plan before writing tasks:
  - **Tiny**: pure docs, names, comments, or no-behavior cleanup. Use file boundaries, completion conditions, and one verification command.
  - **Normal**: ordinary behavior, test, or workflow guidance changes. Use the full task brief.
  - **High-risk**: workflow, runtime, template, spec, hook, state-machine, migration, or security-sensitive changes. Use the full task brief plus code-fact sources and explicit drift boundaries.
- Each task names exact files to create, modify, or test.
- Each task is small enough to execute and verify independently.
- Every Normal or High-risk task fills every required field in the template's task brief: Purpose, Code Fact Sources, File Boundaries, Key Symbols, Implementation Notes, Test Proof, Verification Command, Completion Conditions, Prohibited Drift, and Deviation Conditions.
- Every Normal or High-risk task fills the hotspot and change-shape brief field (immediately after Key Symbols in the installed template). Treat the target as a hotspot when any of these is true: the target function already exceeds the 60-line soft budget; it has 6+ control-flow branches or 3+ nesting levels; the target file is an executable source file touched by 5+ commits in the last 180 days (query the tracked `template/` source path for gitignored live copies); or this change adds a parameter, boolean flag, or mode branch to an existing function. The churn criterion does not apply to docs, skills, or templates. A hotspot defaults to replace/extract/delete; append requires a concrete reason why the old path cannot be changed.
- Every Normal or High-risk task fills the dispatch decision brief field (immediately after the hotspot field in the installed template): record one decision — no dispatch, research dispatch, implement dispatch, or both — with a concrete rationale. Implement dispatch names each slice, its unique backticked owned paths, dependencies, outputs, and verification; research dispatch names the independent questions. A one-word decision without its rationale or branch evidence does not pass `plan finalize`.
- Once a task exists, when the plan's code facts or planning inputs include two or more independent research or planning questions — including separate constraints and acceptance counterexamples — default to dispatching them in the same read-only batch to two or three `cowork-research` children instead of widening the main context or serializing them. Each child returns facts, suggested boundaries, dependencies, failure counterexamples, and verification commands; the main session alone merges one plan and records the questions in the dispatch decision field. With no active task, keep them as candidate questions for brainstorming handoff only.
- For Tiny tasks, keep the brief short but still name exact file boundaries, completion conditions, and verification commands.
- For behavior changes, include a failing test before implementation when behavior can be tested.
- For implementation tasks whose changed files are covered by `.cowork-flow/spec/` requirements, name the covered spec files in the plan and add the clause check to the task's `Verification Command` and the plan's `Final Verification`: run the deciding command when one exists, otherwise check clause by clause and record `pass` / `not_applicable` with reason. For strict non-Tiny tasks this is a hard start gate: the bound plan and the task anchor must use the configured-language verification heading and carry a filled spec-check result. The template placeholder `<pass / not_applicable + reason>` blocks start; replace it before starting. The content remains self-declared and is reviewed by the check agent.
- Do not add shallow tests just to satisfy process. Avoid tests that only assert existence, mirror implementation details, count mock calls without behavior, or snapshot empty structure.
- For complex problems, test depth first: business invariants, cross-layer contracts, state transitions, error boundaries, and real regression paths before narrow unit cases.
- Map behavior-changing tests to stable `decision-anchor.md` acceptance IDs when useful; do not create `tdd.jsonl` or write TDD evidence records into `check.jsonl`.
- Avoid placeholders such as `TODO`, `TBD`, "handle edge cases", or "write tests".
- Keep root/template parity explicit when both copies exist.
- When guide material changes the intended approach, capture the selected conclusion in `decision-anchor.md`, the task brief, or explicit prohibited drift; do not leave it as unstated background knowledge.
- If a task needs more than about 15 lines of implementation pseudocode, split it or narrow the scope. Plans should guide the edit, not replace the implementation.

### Anti-Rationalization - Planning Phase

| Agent Rationalization | Rebuttal | Alternative |
|---|---|---|
| "This task is too small, let's merge it." | Task granularity is determined by acceptance criteria, not line count. Merge only when AC cannot be split. | Split until each step has a distinct AC; keep steps independent even when short. |
| "Write a rough plan first, refine during implementation." | Rough plans do not constrain implementation. Unconstrained implementation invites scope creep and rework. | Use `decision-anchor.md` to derive acceptance criteria, then write task briefs with file boundaries, key symbols, implementation notes, test proof, completion conditions, and prohibited drift. |
| "Skip the plan since we already have decision-anchor." | `decision-anchor.md` defines what to do; the plan defines how to do it and in what order. Without a plan, dependency mistakes surface mid-implementation and increase rework. | Derive ACs from `decision-anchor.md`, then map each AC to concrete files and verification commands. |
| "This task does not need a verification command." | No verification means no completion signal. Every task needs an executable verification command. | Add at least one automated check, such as typecheck, test, lint, or build. |
| "The plan should explore every alternative." | Heavy option analysis slows routine implementation and hides the path to execute. | State the chosen path and drift boundaries. Add option analysis only when the user asks or the decision is genuinely architectural. |
| "This change is only 10 lines, no refactor needed." | Patch size is not the criterion; 10 lines added to an 80-line function is still a patch. | Classify the hotspot, then choose the shape. |
| "The old path cannot move, so append is the only option." | "Cannot move" must name the call site, compatibility constraint, or missing baseline test; otherwise add the test and replace. | State the concrete obstacle, or change the shape. |
| "Extracting a helper counts as restructuring." | Moving code without reducing responsibilities is a fake refactor. | The target structure must say which responsibility moved out. |

## Fixed-Agent Dispatch

> For formal fixed-agent work: create a runtime context with `.cowork-flow/run subagent init`, pass `cowork_runtime_context_id: <runtime_context_id>` through the active Host Adapter, then dispatch `cowork-implement` or `cowork-check`. Close the runtime context after verification.

Use this path when a task is dispatched to a fixed agent. The plan owns the task boundaries; the runtime context binds the dispatched agent to the current task.

## Plan Approval Gate

A plan can be marked approved only when all conditions hold:

- Every task in the plan has clear acceptance criteria.
- Every task has implementation steps and verification commands.
- Task dependencies are explicit, including whether work is serial or parallelizable.
- The plan uses the installed `.cowork-flow/templates/plan-template.md` shape and the configured output language. For strict non-Tiny tasks, the runtime blocks start when the plan or anchor lacks the configured-language verification section or a filled spec-check result.
- For new strict non-Tiny tasks, the plan and anchor have passed `plan finalize` and the human has reviewed that snapshot. Any later edit requires another finalize and review.

`implement.jsonl` is the current task's context index — the files in scope and
the spec pointers it needs — not the task list. The plan owns the task list.

## Post-Approval Options

- **Step-by-task progression** (default path): the user runs `task next <task-dir> --run` for the current safe action, completes the task, then runs `task next <next-task-dir> --run` for the next task. This timing governs progression between tasks and human review gates; it does not require independent work inside one approved task to run serially.
- **Batch mode**: triggered only when the user explicitly says "auto" or "batch"; see `skills/batch-execution/SKILL.md`. Each task still must be verified independently.

> **Default is step-by-task progression.** Do not enter batch mode unless the user explicitly says "auto".

## Parallel Work

Execution strategy guide:

- Do not require the user to predeclare parallel execution; evaluate feasibility while writing the plan. Once a task exists, if at least two independent research or planning questions remain and host permissions and capability allow safe read-only dispatch, default to sending 2-3 `cowork-research` children in the same batch before waiting for the first result. Give each child one independent question, expected facts, failure counterexamples, and a verification command; the main session alone merges the evidence into one plan. With no active task, only list candidate questions for brainstorming handoff.
- Every plan must state the execution strategy as dependency-ordered serial work or dependency-ordered parallel batches. Record prerequisites, same-batch members, each item's unique file ownership (`owned_paths` for implementation slices), expected outputs, verification commands, and the join point. Only real dependencies stay serial.
- Use dependency-ordered parallel low-conflict slices when file ownership is clean and each slice has independent verification. Shared read-only inputs, shared acceptance criteria, and one final integrated verification are not shared writes and do not create a dependency; shared mutable files, helpers, generated outputs, or an unresolved behavior chain do. Keep conflicting or dependent items serial or narrow the batch, and state the fallback reason, especially when the user requests synchronous work or permissions/capability are insufficient.
- Same-task slices may run in the same working tree only with disjoint owned paths; do not auto-create branches or worktrees for them. Use worktree parallel when independent tasks may touch package metadata, generated assets, build outputs, or broad config; for cross-task work, use a separate `git worktree` or clone and coordinate through the task board (`--depends-on`, `blockedBy`).
- Parallel work items belong in the plan only when they are independent low-conflict slices with a safe dispatch path. After a parallel batch, include one final integrated verification step before Check/Finish.

## Self-Review

Before handoff:

1. Confirm every `decision-anchor.md` acceptance criterion maps to a task.
2. Search the plan for placeholders.
3. Confirm every Normal or High-risk task fills every required brief field in the template.
4. Check names, paths, command syntax, and expected outputs.
5. Confirm the plan says to stop and report back when code facts conflict with the plan, a plan-external file becomes necessary, or a test fails for an unplanned reason.
6. Confirm Final Verification carries the applicable `.cowork-flow/spec/<dev_type>/` clause check with an actual `pass` / `not_applicable` result, or states why no spec file applies. For strict non-Tiny tasks the runtime blocks start when this line is missing or still the template placeholder.
7. Confirm the plan is written in the configured language and keeps the machine-readable goal line and `AC-NNN` identifiers unchanged.
8. Run `plan finalize <task-dir>` and fix every reported blocker before handing the plan to the user for review.
9. Confirm every Normal/High-risk brief has a non-placeholder hotspot and change-shape field, and that the declared shape matches the planned diff.
10. Confirm the plan records real dependencies, same-batch members, unique owned paths, verification commands, and the join point instead of forcing independent work through item-by-item serial order.
