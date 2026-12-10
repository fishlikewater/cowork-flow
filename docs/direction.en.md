# cowork-flow direction: agent runtime context and the collaboration fact layer

[中文](direction.md) | English

> Status: **approved** · Created: 2026-08-27 · Last updated: 2026-12-08
> This document is the authoritative input for starting later phases. Any revision to the direction must update this document first, then start the phase.
> Implementation details and commit history for completed phases are in the [CHANGELOG](../CHANGELOG.md) (Chinese); this document keeps only the positioning, trade-offs, boundaries, and open items that still hold.

---

## 1. Positioning

> **cowork-flow does not constrain how a model thinks; it guarantees that any agent on any host starts from the same authoritative facts, in any session, at any moment.**

| | Previous positioning | New positioning |
|---|---|---|
| Narrative | Help you build a process (process templates) | Runtime context and collaboration fact layer |
| Means | Task flows, gates, spec documents | State injection, fact consistency, cross-host governance |
| Purpose | Make collaboration "follow the rules" | Make collaboration "start from the correct state" |
| When model capability rises | Constraint-type value decreases (models follow the rules on their own) | Fact-type value increases (state is something a model cannot invent) |

The test: a project's consumer is an agent, not a person. So injection formats, fact output, and contracts always follow "machine-parseable first, human-readable as a fallback".

## 2. Settled trade-offs

- **Injection format: option A (structured fact header + human-readable summary body, with graded degradation)** — structured first; when the channel does not allow it, degrade to attribute lines or a plain summary.
  - Rejected "all-JSON injection": the plain-text channels of dsh / codex waste tokens and break the readability of compact prose breadcrumbs.
  - Rejected "keep text and only add a `--json` output": the core value proposition would not land in injection itself.
- **Fact-layer output**: the CLI + JSON protocol comes first (zero dependencies); MCP follows as a thin adapter.
- **Three-line convergence**: start with "a single protocol spec + three lines implemented against the spec"; code-level sharing is left for later (high cost, and the benefit has already been delivered through protocol consistency).

## 3. What we explicitly do not do

1. No "smarter prompts / AGENTS.md writing craft" — model capability will catch up, and that leaves no data assets.
2. No home-grown cross-agent communication standard — this is a period of protocol competition; wait for the ecosystem to converge.
3. No task execution engine — not a substitute for the agent doing the work, only a guarantee that it starts from the correct state.
4. No deeper process-only gates — keep them as a safety net and stop investing.

## 4. Rejected candidates

| Candidate | Why it was rejected |
|---|---|
| AgentOps / observability | No runtime telemetry assets; building from scratch means switching lanes and breaks with the workflow-engine positioning |
| Task orchestration engine | Overlaps with the orchestration hosts already provide; turning the state model into a distributed system explodes complexity |
| Pure governance and compliance layer | The value of pure gates decreases as models become more self-directed; no differentiation |
| ✅ Fact layer + injection | The repository's thickest assets all live here; cross-host consistency is a structural difference no single-host tool can provide |

## 5. Version line

- **1.8.x released**: evidence-based completion (ACs as facts, `evidence.jsonl`, completion gates).
- **1.9.x released**: collaboration facts for multiple executors — visible board ownership, dependency edges, handoff records.
- **2.0.0 released**: the spec-check mechanism removed in a breaking change, edit-time out-of-scope warnings on every host, and relaxed injection capacity (Verify 10 items / block budget 3400). See the `[2.0.0]` section of the [CHANGELOG](../CHANGELOG.md) (Chinese).
- **2.8.x released (team collaboration baseline)**: runtime ignore hygiene (`.runtime` stays out of the repository), unified degradation semantics for dangling bindings, and team collaboration documentation, all three shipped in 2.7.2; the branch-anchored task lease shipped in 2.7.4.
- Per-version delivery details always follow the CHANGELOG; this document does not repeat them.

## 6. Open items and deferred work

- **Settled (2026-10-21): detailed documentation stays Chinese; the README stays bilingual.** The English community is the main venue for spec-driven development discussion, but the detailed documentation is currently about 590 lines and ships in the npm package as plain Markdown, so full bilingual coverage would introduce translation drift and documentation-framework cost. Decision: `docs/`, `template/AGENTS.md`, and `CHANGELOG.md` stay Chinese; `README.md` / `README.en.md` are kept in sync in both languages; no VuePress/mkdocs or directory-based bilingual setup is introduced.
  - **2026-10-22 (step three): English demand confirmed, and `docs/` gains parallel `docs/*.en.md` files.** Five documents (index, architecture, hosts, release, direction) each gain an English version, the Chinese and English pages link to each other at the top, and everything still ships in the npm package as plain Markdown. Translation drift is held down by the pairing and heading-structure gates in `test/docs.test.js`: a missing English file, inconsistent heading levels, or a missing counterpart link all fail.
  - 2026-10-13 clarification: "documentation language: Chinese" constrains the language of **documents produced** while working in a downstream host; it does not require translating the product payloads shipped with the package (`template/skills/`, `template/.cowork-flow/spec/contracts/`, `presets/`) into Chinese.
  - 2026-10-21 (step one): the framework spec documentation shipped with the package is unified in English — `spec/index.md`, `spec/runtime/index.md`, `spec/schemas/index.md`, `spec/references/**`. The six parsed headings in `decision-anchor.md`, the injection block in `workflow-state-templates.md`, `backend/frontend/guides`, and `template/AGENTS.md` stay Chinese.
  - 2026-10-22 (step two): installation can choose `zh-CN` / `en-US`, written to the protected `.cowork-flow/config.yaml` and affecting only `decision-anchor.md` and plan artifacts. The parser permanently accepts both the Chinese and English heading sets; `decision-anchor.md` keeps the Chinese contract and adds an English variant, while `workflow-state-templates.md`, `AGENTS.md`, spec documents, and Skills are not localized by that option. `references/` is still protected by project sync, so an installed project needs a manual refresh to receive the English copies.
- **Delivered (started 2026-11-10, released in 2.7.2): team collaboration baseline.** 1.9.x addressed single-machine multi-executor facts; git-level fact consistency across multiple developers, branches, and worktrees became that version line, limited to runtime ignore hygiene, dangling-binding degradation semantics, and team collaboration documentation, all three now released; cross-branch boards and git hosting are out of scope.
- **Partly implemented (2026-11-19 research, first release 2026-11-20): the conflict model for cross-session and cross-worktree work.** Delivered: a **branch-anchored lightweight task lease** (`meta.lease` records executor, branch, and HEAD; acquired at start, moved by takeover/adopt, released at complete). Start and completion refuse a mismatch with `LIFECYCLE-LEASE-001` (completing from another branch needs `--takeover` to finish there and drop the lease), while `review` stays free of the check. The board and `doctor` expose the lease (`lease` field and `TASK-HYGIENE-LEASE-BRANCH-MISMATCH`) alongside the "one task, one branch" documentation rule; reusing path locks for cross-worktree ownership is deferred because it cannot span worktrees. Putting the lease into the injected workflow-state template is deferred until a real cross-branch mistake (advancing a task on the wrong branch unnoticed) or routine parallel-worktree use appears. **Decided (2026-11-25): none of the four open items gets a new mechanism.** Cross-machine handoff is already covered by `--adopt` (adopt rewrites the lease to the current branch), so that item is closed; lease expiry semantics, the three-way `task.json` merge rule, and explicit claim/release commands stay as they are unless their trigger appears — expiry: a stale lease causes an actual mistake, not just one more `--takeover`; merge: a real `task.json` merge conflict shows up that `task next --validate` and `doctor` fail to flag; claim/release: a real workflow needs to give up branch ownership without completing. Whether a trigger has fired is reported by hand: the lease is released at complete and keeps no history. The research conclusions live in this item; the original research archive was never committed and no longer exists, so it is no longer cited as evidence.
- **Still deferred**: MCP write tools (the `fact-layer-access` contract must be reopened first), new host integrations, and a home-grown cross-agent protocol.
- **Deferred (2026-12-02, first recovery-experiment results): injection shows no measurable correctness gain, so further injection-side investment stays deferred.** The first recovery experiment (OpenCode 1.1.53 × deepseek-v4.1-flash, 6 samples × 3 groups × 3 repeats, see [Evaluation](evaluation.en.md)) shows that fresh-session recovery correctness comes almost entirely from facts living in the project (task/phase/completed/remaining all 18/18 in G1/G2; 0/18 all-six-correct in the bare group), and system-prompt injection adds no measurable correctness gain — all-six-correct is 10/18 in both G1 and G2, with 1–2 reverse differences on scope/next; on the cost side G2 is slightly better (prompt-token median 106052 vs 112147, tool-call median 9 vs 10). Decision: correctness is not injection's selling point; further injection-template additions (such as lease info in the injection) keep their existing trigger-based deferral.
  - **v2 (same day, three model families × 162 runs) confirms and strengthens: the cost-side hypothesis fails too.** deepseek 9=9, GLM 12=12, gpt 14>10 (the injected group is 4 lower); prompt tokens rise in two of three families (+6% / +15% / −2%), and wall time is consistently ~30 s higher (possibly including plugin startup overhead, which the protocol cannot fully attribute). Neither expected benefit of injection (correctness, recovery cost) materialized under this protocol; a next experiment round, if any, should target other hosts and harder samples, not injection.
- **Stage-1 first-batch results (2026-12-10, 27 long sessions, 18 valid): the facts-in-the-project benefit extends to task outcomes.** Three real archived tasks are reset to in-progress and the model is told to just continue the work (protocol in [Evaluation](evaluation.en.md), Stage 1 section): the installed group passes 5/6 (board 2/3, DSH fix 3/3), bare + full state summary 1/6, bare + goal line 2/6; the split is sharpest on the fix-type task (installed 3/3 vs state summary 0/3) — a state summary cannot substitute for in-project records; what it lacks is the mechanism context of where a fix must land. Cost is disclosed as measured: the installed group costs an order of magnitude more tokens/wall time; whether that is worth it depends on the outcome gap. Scoring-pipeline events disclosed alongside: the Pi sample's 9 runs are void (a baseline-all-green illusion from a judge defect; the runner now carries a baseline-red guard); violations are dual-accounted 198/18 (host-payload sync copies exempted); one shallow-test false positive is recorded.
- **Watch item (internally ready, demand unproven)**: machine-parseable ACs are the first building block for interoperability with Spec Kit / OpenSpec (spec artifacts ↔ decision-anchor mapping), and fit the "state layer beneath SDD tools" positioning. The multi-executor collaboration mainline shipped in 1.9.0, so the original internal-readiness condition has been met; whether to start this work is decided by real demand, and the trigger conditions are in stage 4 of the next-stage overall plan.

## 7. Metrics

1. **Cross-host behavioral consistency**: fingerprints and slim triggers on each host are asserted by tests, with 0 drift.
2. **Cost of integrating a new host**: from days down to hours (a direct measure of protocol-spec completeness).
3. **Injection token cost**: injected volume in long sessions does not grow linearly with the number of messages.
4. **Fact freshness incidents**: multi-session task contamination / stomping incidents trend toward zero.
5. **Adoption**: weekly npm downloads and the number of activated projects — using numbers to verify whether the "deep route" delivers.
6. **Recovery experiment**: state-recovery correctness and cost of fresh sessions with and without injection; protocol and results in [Evaluation](evaluation.en.md). First edition: descriptive numbers from one host, one model, author-constructed samples; no significance claims.
7. **Long-task recovery**: recovery correctness of the active task, phase, AC completion, file scope, next step, and task lease across new sessions, context compaction, handoff between hosts, and new worktrees and branch switches. State recovery keeps the conclusion of the item above and is re-measured when the host changes.
8. **Task outcome and cost**: whether a task goes better once it resumes from the correct state — tests passing, out-of-scope edits, tokens, tool calls, and wall time, all read as machine-readable metrics from run artifacts; failed runs and missing reports stay in the denominator, and a correct state is not counted as a completed task. The first batch of 27 long sessions (2026-12-10, 18 valid) has run: installed 5/6, state summary 1/6, goal line 2/6; protocol and numbers in [Evaluation](evaluation.en.md).
9. **Source mapping and change detection**: ACs stay traceable to their requirement source, implementation, and evidence, and a source change can trigger a pending-recheck judgment; each of the five states — source missing, unresolvable, modified, unchanged, and undeterminable — has a diagnosable result.
10. **Cross-channel consistency**: the CLI, MCP, and each host read the same normalized facts for the same task, and MCP stays read-only.
11. **Pure cowork-flow regression**: the same set of native task cases gives the same results with external spec interoperability enabled and disabled; a project that uses no external spec needs no extra install steps, configuration, or concepts.

## 8. Next-stage overall plan

> Status: **route proposal**. The mainline positioning is approved together with this document; each milestone below is reviewed and started on its own, and a milestone that has not been started is not part of any schedule. This chapter plans the route only and changes no runtime, task format, or host behavior.

### 8.1 Mainline and boundaries

- **Mainline**: persistent in-project facts and long-task context continuity — any agent resumes from the same project facts across the sessions and hosts of a long task, and advances under verifiable gates. cowork-flow does not replace the coding agent, SDD tools, or a team's requirement system.
- **Pure cowork-flow stays self-sufficient**: task, decision-anchor, AC, `evidence.jsonl`, review, and the lifecycle gates remain self-sufficient. A project that uses no external spec needs no external SDD tool and no extra configuration: no new dependency to install, no adapter to enable, no change to the task format.
- **Fact outlet and write path**: the CLI, the read-only MCP, and host consumers read from the same fact view; writes go only through the CLI lifecycle gates, and MCP stays stateless and read-only.
- **Evidence**: "a record exists" and "it is sufficient to prove the AC" stay separate. The runtime checks structural facts only; evidence quality is still judged in review.
- **Who owns the upstream spec**: an external spec is maintained by its source (another tool or team). cowork-flow keeps a traceable reference and maintains the local execution state and verification records (AC, `evidence.jsonl`, review receipt); it does not copy or rewrite the upstream spec.
- **Where external spec sources sit**: OpenSpec / Spec Kit are only candidate sources — explicitly enabled, read-only, last in the route, and with unproven demand; the trigger conditions are in stage 4 of 8.3. The two have different formats, and neither a shared format nor stable identifiers may be assumed; format details are left to the first interoperability research task.
- **Not in this route**: automatic task execution, MCP writes, a mandatory spec process.

### 8.2 Adjacent capabilities and trends

Peer projects are compared by adjacent capability rather than by feature list, summarizing only each project's public positioning and way of working; their internals were not examined:

- **[GitHub Spec Kit](https://github.com/github/spec-kit)**: spec-driven development, bug fixing, and idea evaluation are separate entry points, with composable extensions, presets, workflows, and a catalog. Its on-demand composition and incremental extension are worth borrowing, so that cowork-flow is not collapsed into a single SDD process.
- **[OpenSpec](https://github.com/Fission-AI/OpenSpec)**: lightweight Markdown specs and change folders support iterative proposal, implementation, and archiving, and cross-repository stores are being explored. It shows that an upstream spec may be maintained by another tool or team; cowork-flow should keep a traceable reference and the task execution state.
- **[Superpowers](https://github.com/obra/superpowers)**: composable skills carry a way of working across many coding-agent hosts — requirement clarification, planning, TDD, subagent execution, and review — and represent the adjacent direction of programmatic skills and host extensions. cowork-flow's difference still lies in cross-session shared facts, lifecycle state, and gate evidence; skills alone should not become the only state store.

External trends in long-running tasks and tool interoperability:

- **Harnesses and long-running tasks**: recent agent engineering practice focuses on harness capability, context management, tool use, approval, subagent collaboration, and persisting intermediate results. [OpenAI's harness engineering practice](https://openai.com/index/harness-engineering/) lists context management as one of the main challenges of large complex tasks and treats plans and progress records as first-class artifacts kept in the repository; [Anthropic's long-running agent research](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents) treats sustained progress across context windows as an open problem; the [OpenAI Agents API](https://openai.com/index/introducing-the-agents-api/) has made working across context windows, automatic compaction, and persistent sessions native capabilities of a managed platform. Native host and platform capabilities cover a single platform only; cowork-flow's difference is that the facts live inside the project, cross hosts, are gateable, and can be checked by a person. The next stage therefore measures fact recovery and task outcome first, then decides whether to add injection or automation.
- **MCP**: the [MCP 2026-07-28 specification](https://blog.modelcontextprotocol.io/posts/2026-07-28/) turns the protocol from a stateful bidirectional protocol into a stateless request/response protocol, dropping the initialize handshake and session IDs; session state is handled explicitly by the application layer instead. The protocol layer no longer carries sessions, so project state and governance belong even more in in-project facts and the existing CLI lifecycle gates; MCP fits as a thin read channel.

**Route judgment**: the next stage answers four questions in turn — after resuming from the correct state, does the task go better; after a source changes, is old evidence mistaken for valid; is the same set of facts equally recoverable on different hosts; is an external spec source worth connecting. Demand for the fourth question is unproven, so it is marked as conditionally triggered and is not a prerequisite for the other stages. Models and hosts keep changing; a new mechanism must be supported by cross-model, cross-host task-outcome evaluation, not decided by expected model capability or prompt wording alone.

### 8.3 Four milestones

The four milestones depend on each other progressively: stages 2 and 3 each take stage 1's outputs as their premise, and stage 4 takes the outputs of stages 2 and 3. Each stage is organized by dependencies, target outputs, expected effect, the gate for entering the next stage, and stop conditions; the gate of the last stage is written as the conditions for wider adoption. Each milestone is reviewed and started on its own; an evaluation inside one states first which decision its result will change.

#### Stage 1: Long-task fact recovery and task outcome

- **Depends on**: the existing recovery experiments (v1, v2) and their evaluation toolchain — one host, three models, author-constructed samples; the conclusions are not extrapolated to real projects. State recovery keeps the existing conclusion and is not re-evaluated; this stage measures task outcome.
- **Target outputs**:
  - Long-task recovery scenarios and a fact list: active task, phase, AC completion, file scope, next step, and task lease, with the authoritative source and the visible failure of each fact. Scenarios cover new sessions, context compaction, handoff between hosts, and new worktrees and branch switches; tasks and plans travel with the branch, runtime state (`.runtime/`) is per worktree, and rebinding and `--adopt` follow the existing team conventions.
  - A task-outcome evaluation probe: the shared prompt changes from reporting state to continuing the in-flight work; scoring uses machine-readable metrics only (tests passing, out-of-scope edits, tokens, tool calls, wall time); failed runs, missing reports, and timeouts stay in the denominator. A suggested starting point is about 27 long sessions (3 samples × 3 groups × 1 model × 3 runs); the budget cap is set when the milestone is started.
  - An inventory of this repository's real task history: whether it can answer how often handoff happens and how often state is misjudged; where it cannot, the gap is listed.
- **Expected effect**:
  - Learn whether cowork-flow's value stops at state visibility or extends to task outcome.
  - Let real comparison results decide further investment, instead of stacking ineffective injection to add context.
- **Gate for entering the next stage**:
  - Every task-outcome metric is machine-readable from run artifacts, with no manual scoring.
  - Fact recovery and task outcome are reported separately; a correct state is not counted as a completed task, and failed runs and missing reports stay in the denominator.
  - The report states the evaluation scope and does not extrapolate a small sample to the real-project population.
- **Stop conditions**:
  - When the task-outcome difference between the installed group and the bare group does not exceed run-to-run variation, no further task-outcome evaluation is added.
  - When the variation is too large to judge, it is written up honestly as "not measurable", not as "no difference", and evaluation is likewise not extended.

#### Stage 2: Evidence freshness and invalidation reasons

- **Depends on**: the authoritative source of each fact in stage 1's fact list.
- **Current state (this stage adds increments only)**: for strict, non-light tasks, native source freshness is already covered by the review receipt change fingerprint — the receipt is invalidated when any of the change-set content, goal, AC text, plan, dev type, applicable specs, or scope index changes (`LIFECYCLE-REVIEW-003`). Light and legacy tasks do not go through that gate and are out of this stage's scope; they differ in what evidence they require — light tasks do not require evidence, while a legacy task that declares ACs is still held to the evidence-existence gate (`LIFECYCLE-AC-001`, `LIFECYCLE-AC-002`), which is likewise an existing capability.
- **Target outputs**:
  - How an `evidence.jsonl` record whose `ref` resolves to a file is presented after that file changes or disappears following the record; only the structural fact is presented, whether it is sufficient to prove the AC is still judged by the reviewer, and the runtime does not write evidence on its own. `command` and `manual` records and records whose file cannot be located get no file comparison.
  - The invalidation reason is split from a single stale state into source missing, unresolvable, modified, unchanged, and undeterminable (the state when no baseline was recorded); all five states have a diagnosable result, and where the baseline comes from is set when the milestone is started.
  - This state model serves as the interface for later external source mapping; this stage implements no external source.
  - Compatibility samples and regression cases for pure cowork-flow tasks, proving that a task can still be completed end to end without an external spec.
- **Expected effect**:
  - After a spec or an AC changes, existing test and review results are not mistaken for proof against the new requirement.
  - The reviewer can locate the scope of a change along source, AC, implementation, and evidence, while the human quality judgment is kept.
- **Gate for entering the next stage**:
  - The four states — source missing, unresolvable, modified, undeterminable — each have a diagnosable result and can never silently show as verified.
  - When nothing has changed, the existing evidence and review paths stay valid and behavior is unchanged.
  - The pure cowork-flow task format, CLI lifecycle, and completion gates have regression cases.
- **Stop conditions**: stop and reopen the discussion only if it can be implemented solely by letting the runtime write evidence on its own or letting the runtime conclude "whether the evidence is sufficient to prove the AC"; presenting freshness as a structural fact and revising the `evidence-completion` contract accordingly are within this stage's scope.

#### Stage 3: Cross-host consistency

- **Depends on**: stage 1's evaluation protocol and samples. There is no dependency on stage 2; the per-host probe engineering can also be started in parallel with stages 1 and 2.
- **Target outputs**:
  - A non-interactive probe per host: isolated environment, host identity variables, injection detection, and usage collection; one separate task per host, with every trap hit locked down in code comments and tests.
  - Re-running the stage 1 protocol on the hosts that already have a probe.
  - A host difference table: which facts are recoverable on which hosts, and at what recovery cost.
- **Expected effect**:
  - "Any agent on any host starts from the same authoritative facts" is verified in end-to-end behavior, not only by fingerprint assertions.
  - A behavioral baseline for onboarding new hosts.
- **Gate for entering the next stage**:
  - A suggested starting point is 2 new hosts: one everyday primary host and one plain-text injection channel host; the specific hosts are set when the milestone is started.
  - The same fact list is comparable across hosts.
  - When stage 1 does not reach a positive result (a negative result or not measurable), this stage re-measures state recovery only and does not measure task outcome.
- **Stop conditions**: when a host's identity and configuration cannot be isolated, it is recorded as unreachable for evaluation and gets no further investment.

#### Stage 4: OpenSpec / Spec Kit read-only interoperability (conditionally triggered)

- **Depends on**: stage 2's source state model; stage 3's cross-host evaluation capability.
- **Trigger conditions**: a real issue or user request appears; or your own project actually uses cowork-flow together with one of them. The milestone is started only when either is met; while untriggered it gets no investment and is not a prerequisite for the other milestones. Once triggered, the dependent outputs of stages 2 and 3 still have to be ready; when they are not, the dependencies are completed first, or folded into the stage 4 start review.
- **Target outputs**:
  - Verify the workflow hypothesis first: the upstream is a spec source only, and the execution state of record is cowork-flow's. Both tools ship their own execution entry points; if the hypothesis fails, no parser is written.
  - If the hypothesis holds: real fixtures for each of the two sources (added, modified, deleted, missing, unresolvable); for each mapping, the location in the source text, the source state, and the freshness result; and clear conventions for enabling, conflicts, and version compatibility.
  - Enabled through explicit configuration; when not enabled, the native task path is used unchanged; MCP, the CLI, and host consumers keep reading from the same fact view.
- **Expected effect**:
  - Teams that already have an SDD tool and spec library keep their existing requirement source and hand task execution state and local verification to cowork-flow.
  - Teams that use only cowork-flow need no new install steps, configuration, or concepts.
- **Conditions for wider adoption**:
  - Each of the two sources passes mapping-correctness, change-detection, and malformed-input tests.
  - The same set of native task cases gives the same results with interoperability enabled and disabled.
  - The CLI, MCP, and supported hosts read the same normalized facts for the same task, and MCP has no write capability.
- **Stop conditions**: when upstream formats change so often that maintenance costs more than it returns, or when the two execution-state sources admit no clear convention, stop and record.

### 8.4 Route-level success signals

- Cross-session recovery relies on stable, queryable project facts, not model recall or the state of a single host.
- The relationship between an AC and its requirement source, implementation, and evidence is traceable, and a source change can trigger a pending-recheck judgment.
- The CLI and MCP keep sharing the fact layer, and host differences stay in the thin adapter surface.
- Optional spec interoperability does not change how pure cowork-flow is used.
- A new mechanism is widened only after real task outcomes and cross-host regression.
