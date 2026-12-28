---
name: task-review
description: Use before completing a cowork-flow task to review code, tests, user-defined specs, lifecycle blockers, and completion readiness.
---

# Task Review

Use this Skill during the check phase, before the `task next --run` completion action, or whenever a task needs a focused code review.

## Principles

- Review early enough that fixes are cheap; do not wait until archive/commit to discover blockers.
- Review the current diff and exact task context, not broad conversation memory.
- Separate machine-decidable lifecycle facts from human judgment: lifecycle blockers cover state/scope facts; review judgment explains spec, quality, and risk findings.
- User-defined spec markdown under `.cowork-flow/spec/backend/` and `.cowork-flow/spec/frontend/` is binding for the task: verify the current diff against every applicable requirement and fix every violation before completion. Never skip a spec file because nothing else enforces it, and never defer a violation to the user.
- Prefer fresh verification from the current checkout over stale prior output.
- Reuse verified specialist evidence only when it names the same frozen change set; specialist collection reduces repeated checks but never transfers coverage or final judgment.
- Keep review evidence read-only and receipt issuance single-writer: parallel research gathers evidence, while only one bound `cowork-check` judges the complete result and signs.
- Do not create task-local review artifact files. The review result and command output are the evidence.
- Use advisory helper output only as review input; it must not become a second lifecycle gate.
- Use anti-self-proof discipline: do not accept the agent's own summary, checklist, or intended test coverage as proof without exact diff, command output, or source evidence.
- Use anti-rationalization discipline: treat convenient explanations for missing tests, missing specs, or unchecked lifecycle blockers as findings until verified.
- Keep verification-before-completion explicit: completion requires current commands from this checkout, not stale logs or advisory helper confidence.

## Inputs

Read only what is needed for the current task:

1. `<task>/decision-anchor.md` and acceptance criteria.
2. The linked implementation plan, if present.
3. The check context index (`<task>/check.jsonl`) and each referenced file, if present. Treat it as context only; do not write review conclusions or readiness evidence to it.
4. Current `git diff` / `git status --short`.
5. Relevant `.cowork-flow/spec/backend/` and `.cowork-flow/spec/frontend/` files are mandatory review input, not optional references: the task context lists the spec files for the task's dev_type; read every listed file (start from `index.md`) plus any other file in those two directories that changed paths or task scope touch.
6. Advisory facts from `review-check <task-dir> --json`, when useful.
7. Lifecycle blocker output, if any, from `task next --json`, `task next <dir> --validate`, or `task next <dir> --run --intent review`.
8. When present, specialist-review handoff from `allowed_context` and `expected_output`: research context IDs, runtime evidence locations, artifact references, and the frozen `changeFingerprint`. Read those existing runtime evidence entries first (`./.cowork-flow/run subagent status <id>`), then independently verify coverage, key commands, and the current diff.

## Parallel Specialist Review

Parallel specialist review splits evidence collection, not final judgment. Use it after implementation contexts are closed and the change set, acceptance basis, plan, specs, and task state are frozen. The main session records the current `changeFingerprint` with `./.cowork-flow/run.cmd state <task-dir> --json`; every specialist evidence record must name that same fingerprint and its coverage.

- **Partition independent work before broad serial review.** When the request or task scope has two or more independent review dimensions—for example acceptance behavior and boundaries versus applicable specs and cross-module risks—default to dispatching 2-3 independent read-only review slices to `cowork-research` contexts in the same batch on the frozen version before waiting for the first child. Every assignment names its coverage IDs and paths or clauses. Do not let a small diff or the absence of a parallel prompt justify collecting all specialist evidence in the main session; skip specialist dispatch only when there is one narrow review dimension or the host cannot safely dispatch, and record the downgrade reason.
- **Keep `cowork-research` read-only.** During review evidence collection, a research context must not edit code, specs, task state, or receipts, must not create task-local review artifacts, must not call `subagent check-review`, and must not spawn agents. Read-only is a role contract, not a filesystem lock: the main session checks context state and repository changes (`git diff` and `git status --short`) before and after dispatch. An out-of-bounds write invalidates that slice's affected evidence, stops collection, and requires a separate single writer before evidence is collected again; it cannot be reported as a successful parallel review.
- **Require raw, checkable evidence.** Every specialist report must provide actual commands, exit codes, key raw output, files with line numbers, counterexamples, uncertainty, and the coverage IDs. A conclusion without raw observations is insufficient.
- **Hand off through existing runtime evidence.** After checking the host return and binding, the main session pipes a UTF-8 JSON object containing the verified raw observation to `./.cowork-flow/run.cmd subagent evidence <id> --note-stdin --changed-fingerprint <fp> --artifact "<accessible log or artifact path>"`. Each note records coverage and the frozen `changeFingerprint`. Runtime evidence may still be appended after the research context closes, and entries remain readable through `./.cowork-flow/run subagent status <id>`. The command saves the supplied note, fingerprint, time, and optional artifact reference; it does not capture full output, verify claims, or confirm that the fingerprint is current. Key raw output must therefore remain in the note or a real accessible artifact. Never rewrite a main-session summary as the specialist's raw result.
- **Hand existing evidence to the new final reviewer.** Pass research context IDs, evidence locations, and the current fingerprint to final review through the existing `subagent init` fields `allowed_context` and `expected_output`. A `cowork-check` first reads those existing runtime evidence entries, then independently verifies coverage, key commands, and the current diff. The checker does not redo every trustworthy same-version specialist check from scratch, but it must still independently judge all acceptance criteria and applicable specs and must not trust the main-session summary alone.
- **Re-collect or block on gaps or drift.** The main session checks each conclusion, raw output, location, counterexample, uncertainty, and fingerprint at the same frozen version. The final reviewer independently compares the current `changeFingerprint` with every evidence record. Missing items, timeouts, conflicts, mismatched fingerprints, or stale evidence require supplemental collection or an explicit block; none may become a silent pass. When a confirmed defect needs a fix, close review, assign one responsible writer to fix it, revalidate the affected items and integrated result, re-freeze, and obtain evidence matching the new fingerprint. If changes occur during final review, re-freeze, refresh affected evidence, and re-review.
- **Keep one signer and one signature.** Only one bound `cowork-check` judges the complete round against the original checklist and calls `subagent check-review` to issue the formal receipt. A bound checker context can write one receipt total, whether the result is `pass` or `fail`; changing a judgment or re-reviewing after a receipt has been written requires a newly dispatched checker context. A refusal before writing (stale fingerprint, a declared research context still open, or a same-task research/implement context still open) leaves the slot unused, so the same bound context may retry once the cause is fixed. `cowork-research` is not a checker: its receipt submission is refused with `REVIEW-RECEIPT-003` and must not persist any receipt entry. Votes, agent claims, or advisory review suggestions never replace the formal result. Coverage comparison remains a workflow responsibility and adds no standalone gate; the existing receipt submission path enforces both the declared research handoff and the same-task work closure with `REVIEW-RECEIPT-010`, and completion re-checks every runtime context of the task with `LIFECYCLE-REVIEW-007`. A research evidence entry may store the frozen version as `changedFingerprint`; the checker independently verifies it. The runtime keeps checking only the latest valid receipt while rejecting duplicate receipts from one context; appending runtime evidence is fingerprint-neutral and does not invalidate an already signed receipt.
- **Close the task runtime before completion.** After the final receipt, close the checker and every other runtime context bound to the task. Strict non-Tiny completion checks the terminal `closed` marker for every task context, declared to the checker or not; changing a context's status without the close operation does not satisfy the gate. Legacy and Tiny task semantics remain unchanged.
- **Use structured transport for complex values.** On Windows, `--findings-stdin` accepts a strict UTF-8 JSON array of finding objects and `--note-stdin` accepts a strict UTF-8 JSON object with a non-empty `note`. Each form is mutually exclusive with its legacy argument, accepts an optional BOM, and rejects `NaN`/`Infinity`, lone UTF-16 surrogates, malformed, wrong-shaped, or mixed input without writing. Add `--changed-fingerprint` to research evidence so the checker can verify the frozen version.

## Task Review Checklist

- **Scope**: every changed file is planned or justified; no unrelated cleanup sneaks in.
- **Behavior**: acceptance criteria are satisfied through observable behavior, not implementation-shaped assertions.
- **Tests**: test intent is explicit; tests fail for meaningful regressions, reject shallow tests such as existence/mock/snapshot-only checks, and cover boundary/error paths when relevant.
- **Evidence coverage**: when the decision anchor declares acceptance criteria (`AC-xxx`), verify each one has an evidence record in `<task>/evidence.jsonl` — or a recorded `meta.evidenceExempt` exemption from an explicit `--allow-missing-evidence` completion. Schema and gate codes (`LIFECYCLE-AC-001..004`) are defined in `.cowork-flow/spec/contracts/evidence-completion.md`. A record must point at real proof (test, command output, or manual verification note); a record that restates the AC without evidence is a finding.
- **Receipt freshness**: a strict task's completion gate requires the latest receipt to match the current change fingerprint, which covers the changed paths' content, the anchor's goal and AC text, the bound plan, `dev_type`, the referenced spec bodies, and `implement.jsonl`. Appending a scope entry to `implement.jsonl` — or editing a referenced spec body — therefore invalidates the receipt, so the review is re-run on the final state. That is the intended cost, not a defect. Evidence appends, AC ticks, and `.cowork-flow/.runtime/**` stay fingerprint-neutral, so closeout never invalidates what it just checked.
- **User specs**: every applicable backend/frontend requirement is verified against the diff and marked `pass`, `finding`, or `not_applicable` with reason. Every `finding` is fixed during review; an unfixed spec violation blocks completion and is never accepted as-is or deferred to the user. For each requirement, also ask whether it is machine-checkable (可机检) and name the command that decides it together with what that command reports when the clause is broken: a machine-checkable clause left with no deciding command is itself a finding. Review never rewrites the clause text — a conflict between a clause and the implementation is raised through the review for the user to decide. Delegated subagents do not edit specs; they report candidates up.
- **Specs**: project specs are updated when behavior/contracts changed, or the review states why no spec update is needed.
- **Code quality**: naming, layering, error handling, state boundaries, security-sensitive paths, and complexity are reviewed against applicable user specs.
- **Structure fit**: the plan's declared hotspot and change shape match the diff, and the change actually reduces responsibility.
  - Declared replace/extract/delete: the diff must delete or rewrite the old path. Additions alone mean the strategy was not executed.
  - Declared append: the plan must name the concrete obstacle (call site, compatibility, missing baseline test), not "minimal change".
  - A new helper that only moves code without reducing responsibilities is not a fix.
  - Evidence: `git diff -- <path>`; when the plan says "not a hotspot", independently run `git log --oneline -10 -- <file>` or `git blame -L <start>,<end> -- <file>` on the tracked source path.
  - Record each structural finding with `disposition`: `fixed` or `accepted`. An accepted finding carries `acceptedBy` and `acceptedAt` in the receipt.
- **Lifecycle blockers**: state/scope blockers are fixed before acceptance; review does not invent hard blockers for natural-language specs.
- **Delegated acceptance**: when the implementation came from a delegated subagent, verify the changed paths against the task scope and the applicable `spec/` requirements before accepting its report — delegated sessions receive no edit-phase hook feedback on some hosts, so the report can be silently out of scope or out of spec; every violation is fixed or blocks acceptance.
- **Advisory facts**: helper output is used to focus review, not to declare pass/fail or block completion.
- **Anti-self-proof**: every claimed pass maps to source, diff, test output, or lifecycle output.
- **Anti-rationalization**: every accepted gap has an explicit user decision or narrow technical reason.

## Review Report Format

A finding is a machine-readable fact, not prose: the completion path and `subagent check-review` both consume it. Every finding carries three keys:

- `clause`: the requirement it judges — a user-spec clause, an acceptance criterion (`AC-xxx`), or a repo convention.
- `command`: the command that decides it, run from this checkout.
- `negativeProof`: what that command reports when the clause is broken — the evidence that the check can actually fail instead of always passing.

`command` and `negativeProof` may be `null` only for a judgment no command can decide (naming, layering, design intent); a machine-checkable clause left without a command is itself a finding. Use the same three keys when recording the finding in a review receipt:

```json
{"clause": "所有源文件 UTF-8 无 BOM", "command": "python scripts/check_bom.py", "negativeProof": "写入 BOM 后该命令退出码 1 并打印 offending file"}
```

Structural example:

```json
{"clause": "The plan declares replace but the diff only adds lines", "command": "git diff -- path/to/file.py", "negativeProof": "deleted=0 and the old branch is still present", "disposition": "fixed"}
```

`./.cowork-flow/run subagent check-review <subagent-id> --task-dir <dir> --result pass --changed-fingerprint <fp> --finding '<json>'` (repeatable).

The receipt is only as good as its provenance: completion re-reads the runtime
context it names, so the receipt must come from a `cowork-check` context that
was bound to *this* task. When this environment resolves no host context key,
the receipt records `bindingEvidence: "declared"` — say so in the report rather
than presenting the review as session-verified.

## Severity

- `critical`: correctness, security, data loss, lifecycle bypass, or completion would be invalid. Blocks completion.
- `important`: maintainability, missing meaningful tests, spec drift, or likely future bug. Fix before completion unless explicitly accepted.
- `minor`: clarity or polish that does not invalidate completion. May be noted without blocking.
- Structural findings are `important` or `critical`, never `minor`.
- Violations of user-defined backend/frontend specs are not eligible for acceptance at any severity; they are fixed or block completion.

## Output

Return a concise review result with:

- `acceptanceId`: covered acceptance criteria or `overall`.
- `status`: `pass`, `needs_fix`, or `blocked`.
- `findings`: severity, file, line/scope, impact, fix, plus the `clause` / `command` / `negativeProof` triple defined in Review Report Format.
- `test_intent_review`: why tests prove the intended behavior or what is missing.
- `user_spec_review`: applicable spec files, per-requirement result, findings, and the "clause → command → negative proof" list for every machine-checkable requirement the review judged (`none` when nothing was machine-checkable).
- `lifecycle_check_review`: lifecycle commands run, blocker status, and resolution.
- `verification`: exact commands run from this checkout.
- `specUpdates`: files updated or reason no update was needed.
- `resolution`: what was fixed and what remains.

Do not claim completion from checklist intent or advisory helper output alone; completion requires current verification output.
