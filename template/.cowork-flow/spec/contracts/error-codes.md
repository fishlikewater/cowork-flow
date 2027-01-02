# Runtime Error Codes

Every runtime error code that can reach a result's `code` field, with the
condition that produces it. A code is a stable contract: consumers match on the
code, never on the message text.

Codes are defined in `scripts/services/*.py` and surface in CLI output, `--json`
results, and the closeout blockers.

## Codes

| Code | Raised when | Defined at |
|---|---|---|
| `LIFECYCLE-AC-001` | At completion the decision-anchor still has at least one unchecked acceptance row — the work is unfinished, not unproven. | `services/lifecycle_checks.py:269` |
| `LIFECYCLE-AC-002` | At completion a declared acceptance criterion has no valid record in `evidence.jsonl` and `--allow-missing-evidence` was not passed. | `services/lifecycle_checks.py:288` |
| `LIFECYCLE-AC-003` | A `strict` task reaches completion with no readable acceptance row, which is impossible unless the anchor was rewritten, the task was created wrong, or the anchor is undecodable. | `services/lifecycle_checks.py:246` |
| `LIFECYCLE-AC-004` | A `strict` task reaches completion while `services.ac_evidence` cannot be imported, so the acceptance gate cannot run at all. | `services/lifecycle_checks.py:232` |
| `LIFECYCLE-ADOPT-001` | An `--adopt` request fails the fail-closed adoption preconditions: status is not `in_progress`/`review`, the task records no executor, no adopter identity resolves, the identity is a process-fallback (shared) label, or the adopter already is the current executor. | `services/task_lifecycle.py:820` (also `:838`, `:859`, `:871`, `:882`) |
| `LIFECYCLE-CHECK-001` | The lifecycle check for the stage being entered reports blockers, so review or complete cannot proceed. | `services/task_lifecycle.py:684` |
| `LIFECYCLE-CONTEXT-001` | A session-activating stage (start/activate) cannot build the active-task session state, so the activation has no session to bind. | `services/task_lifecycle.py:716` |
| `LIFECYCLE-DEPENDENCY-001` | The start preflight finds a `dependsOn` target that is not `completed`; the blocker text is `task depends on unfinished work: <names>`. | `services/lifecycle_policy.py:93` |
| `LIFECYCLE-EXECUTOR-001` | The start activation point finds the task already owned by a different executor and no `--takeover` was passed, including the foreign-session idempotent re-run. | `services/task_lifecycle.py:577` (also `:1028`) |
| `LIFECYCLE-LEASE-001` | The start activation point or completion finds `task.json.meta.lease.branch` different from the current branch, both branches are known, and `--takeover` was not passed. Completion uses the same code and blocks instead of releasing, with blocker text pointing at the release path. The lease is written only by start/takeover/adopt and released at complete. | `services/task_lifecycle.py:391` |
| `LIFECYCLE-RECOVERY-001` | An interrupted transaction from an earlier run cannot be replayed by `UnitOfWork.recover_all`, so the task is never loaded. | `services/task_lifecycle.py:538` |
| `LIFECYCLE-REVIEW-001` | A `strict`, non-light task reaches completion with no independent review receipt at all. | `services/lifecycle_checks.py:444` |
| `LIFECYCLE-REVIEW-002` | The latest review receipt does not have `result: "pass"`, so the newest review stands as a failure. | `services/lifecycle_checks.py:456` |
| `LIFECYCLE-REVIEW-003` | The latest receipt's `changedFingerprint` differs from the fingerprint recomputed now — the change set, plan, goal, acceptance text, or applicable specs moved after the review. | `services/lifecycle_checks.py:467` |
| `LIFECYCLE-REVIEW-004` | The latest receipt is not backed by a runtime binding: its `contextId` is missing or unreadable, does not resolve to a `cowork-check` subagent context bound to this task, or was never bound to a host session. | `services/lifecycle_checks.py:479` |
| `LIFECYCLE-REVIEW-005` | The task reaches `review` while a `cowork-implement` runtime context of that task is still open. Review refuses to advance until every slice is closed, so a receipt never covers a change set a slice can still write; `start` and `complete` are not affected. | `services/task_lifecycle.py:392` |
| `LIFECYCLE-REVIEW-006` | A strict, non-light task's latest valid receipt names a `contextId` that has more than one valid receipt in the task ledger; a checker context can sign only once, so a new judgment needs a new checker context. | `services/lifecycle_checks.py:512` |
| `LIFECYCLE-REVIEW-007` | A strict, non-light task reaches completion while any runtime context bound to that task, declared to the checker or not, lacks the terminal `closed` status and `closed_at` marker. This is the final closeout gate covering every context of the task; receipt submission already refuses unfinished same-task `cowork-research`/`cowork-implement` work with `REVIEW-RECEIPT-010`. | `services/lifecycle_checks.py:537` |
| `LIFECYCLE-TASK-001` | The task directory passed to a lifecycle command does not exist. | `services/task_lifecycle.py:529` |
| `LIFECYCLE-TRANSITION-001` | The task's current status cannot transition to the target status of the stage being run. | `services/task_lifecycle.py:641` |
| `LIFECYCLE-UOW-001` | The `UnitOfWork` write fails: task metadata cannot be re-read before commit/takeover, changed under it (optimistic-concurrency conflict), or `unit.commit()` raises. | `services/task_lifecycle.py:942` (also `:949`, `:998`, `:1051`, `:1059`, `:1095`) |
| `SUBAGENT-SLICE-001` | A `cowork-implement` runtime context claims `owned_paths` that equal, or nest with, the claims of an open (not yet closed) implement context of the same task. An undeclared claim set counts as every path of the task, so it conflicts with any sibling implement context; nothing is written for the rejected context. | `services/workflow_runtime.py:159` |
| `REVIEW-RECEIPT-001` | `subagent check-review` names a `contextId` that resolves to no runtime context at all. | `services/review_receipt.py:148` |
| `REVIEW-RECEIPT-002` | The submitting runtime context is not `scope: "subagent"`, so it is not a delegated child context. | `services/review_receipt.py:153` |
| `REVIEW-RECEIPT-003` | The submitting context is a subagent but not `agent_type: "cowork-check"`; a `cowork-research` or any other role cannot sign. | `services/review_receipt.py:158` |
| `REVIEW-RECEIPT-004` | The submitting context is a `cowork-check` but is not bound to this task. | `services/review_receipt.py:164` |
| `REVIEW-RECEIPT-005` | The submitting context is outside the submittable statuses (`bound`, `active`) or was never bound to a host session, so the receipt could not name a real reviewer session. | `services/review_receipt.py:171` |
| `REVIEW-RECEIPT-006` | The receipt payload cannot name a review: `result` is not `pass`/`fail`, `changedFingerprint` is blank, `findings` is not a list of objects, the payload holds values that cannot be encoded as UTF-8 JSON, or serialization fails before the append. | `services/review_receipt.py:55` (also `:61`, `:69`, `:80`, `:318`) |
| `REVIEW-RECEIPT-007` | The submitting environment resolves a host context key different from the context's `bound_context_key`, so another session is reporting for the bound checker. | `services/review_receipt.py:200` |
| `REVIEW-RECEIPT-008` | A bound `cowork-check` context already has a valid receipt for the task, including when the earlier result was `fail`; after a receipt has been written, that context cannot be used for a retry or a changed judgment. | `services/review_receipt.py:306` |
| `REVIEW-RECEIPT-009` | The fingerprint supplied to `subagent check-review` differs from the current task change fingerprint, so the receipt would judge a different version. | `services/review_receipt.py:372` |
| `REVIEW-RECEIPT-010` | `subagent check-review` proceeds while the review handoff is unfinished: a research context declared in the checker's `allowed_context` does not exist, is not a subagent or `cowork-research` context, is not bound to this task, was never bound to a host session, is still open or closed without the `closed_at` marker, has no evidence, or its latest evidence does not carry the submitted fingerprint; or any `cowork-research`/`cowork-implement` context of the same task is still open or closed by status alone without the `closed_at` marker. Completion re-checks every runtime context of the task with `LIFECYCLE-REVIEW-007`. | `services/review_receipt.py:385` (also `:415`, `:420`, `:426`, `:432`, `:438`, `:457`, `:468`) |
| `REVIEW-RECEIPT-011` | The review ledger could not be read or its cross-process lock could not be acquired; the command fails closed without consuming a receipt slot. | `services/review_receipt.py:272` (also `:295`) |
| `REVIEW-RECEIPT-012` | Another checker is bound, the checker no longer owns its host session, or a final receipt already exists for the current task fingerprint. Close an unsigned checker before replacement; after a signature, repair and freeze a new version before re-review. | `services/review_receipt.py` |

## Non-error `LIFECYCLE-*` codes

These carry the same prefix but are not error codes, so no condition above applies
to them:

- `LIFECYCLE-OK` — a stage completed successfully.
- `LIFECYCLE-IDEMPOTENT` / `LIFECYCLE-IDEMPOTENT-VALIDATED` — the requested stage
  was already satisfied, so the call is a validated no-op.
- `LIFECYCLE-EXECUTOR-TAKEN-OVER` / `LIFECYCLE-EXECUTOR-ADOPTED` — ownership was
  reassigned by `--takeover` / `--adopt`.

## Exemptions

`LIFECYCLE-AC-002` is the only code in this set a flag can waive
(`--allow-missing-evidence`). Details are in `evidence-completion.md`.
