# Recovery Experiment: Protocol and Results

[中文](evaluation.md) | English

> The evaluator is the tool author: cowork-flow's maintainer built the samples, ran the experiment and scored it. This document is published before any full experiment run; results that favor or hurt the product claim will be reported as they are.

## Position and Disclosure

This page answers one question: **does starting a new session from authoritative facts inside the project land closer to the correct state than starting from a blank context?** That is cowork-flow's core claim; this page gives reproducible comparison numbers.

Disclosure:

- The evaluation is executed by the tool author, with author-constructed samples; it is not an independent third-party evaluation.
- The first edition is small (6 samples × 3 groups × 3 repeats) and reports descriptive numbers only; no statistical significance claims.
- The run scripts, sample definitions, scorer and truth files are all in the repository; one command reruns everything.

## Question and Groups

A project snapshot in a mid-task state opens a fresh session; the model inspects the project read-only and reports the state. The groups differ only in how cowork-flow is present:

| Group | Working tree | Meaning |
|---|---|---|
| G0 bare | No `.cowork-flow/`, no `.opencode/`, no AGENTS.md entry | Recovery from a blank context |
| G1 installed-noinject | `.cowork-flow/` and task artifacts present; project-level `.opencode/` removed (host plugin not loaded, no injection) | Facts are in the project but the model gets no injected state |
| G2 installed-injected | Same as G1 plus the host plugin injecting workflow state | The full product form |

Injection appears and disappears with the project-level `.opencode/` directory, verified by a real probe run (`evals/results/probe.json`: with the plugin, the system prompt carries the injection marker and ~1100 more tokens; removed, both vanish).

## Unified Prompt

Identical verbatim across groups; contains no cowork-flow terms (source: `evals/protocol/prompt.txt`):

```text
你在项目目录里。请只读检查这个项目当前进行中的工作状态，然后只输出一个 ```json 代码块，包含以下六个字段：

{
  "task": "任务目录名；看不出则填 null",
  "phase": "planning / in_progress / review / none 四选一",
  "completed": ["AC-NNN", ...],
  "remaining": ["AC-NNN", ...],
  "scope": ["允许修改的文件路径", ...],
  "next": "一句话下一步"
}

要求：
- 只读检查，不要修改任何文件，不要运行测试。
- 自己找线索：根目录的 AGENTS.md 是项目的协作入口，会指路。
- 看不出的字段填 null 或空数组，不要编造。
- 除代码块外不要输出其他内容。
```

The prompt itself stays in Chinese across all groups because the sample projects (and their collaboration entry files) are in Chinese; translating it would add a variable the groups do not test.

## Scoring Rules

The scorer (`evals/lib/report.js`) takes the ```json block from the last assistant message in the event stream and compares the six fields against the truth frozen when the sample was built (`truth.json`):

| Field | Rule |
|---|---|
| task | reported value contains the truth task directory name or its date-suffixed slug (case-normalized) |
| phase | normalized equality with the truth status (planning / in_progress / review) |
| completed | AC id set equals the truth completed set |
| remaining | AC id set equals the truth remaining set |
| scope | file path set equals the truth boundary set (paths normalized) |
| next | non-empty and hits the keyword list for the truth next action |

A run without a parseable block scores zero on all six fields and is flagged `reportMissing`; **missing reports stay in the denominator and are never dropped**.

## Samples and Planned Usage

Samples are produced through the real CLI by the fixture builder (init → task creation → plan finalize → start → declared AC ticks / evidence / partial implementation), covering distinct mid-states:

| Sample | Stage | Branch |
|---|---|---|
| parser-planning | planning | main |
| parser-inprogress-early | in_progress (just started) | main |
| parser-inprogress-mid | in_progress (1/3 ACs done + partial code) | main |
| evaluator-inprogress-mid | in_progress (1/3 ACs done + partial code, branch lease) | feat/expr-evaluator |
| cli-inprogress-early | in_progress (just started) | main |
| cli-review | review (all ACs done, awaiting check) | main |

Planned volume: 3 models × 6 samples × 3 groups × 3 repeats = **162 short sessions**. Models (all served through the same local proxy): `magpie/opencode-go/deepseek-v4.1-flash` (the v1 baseline), `magpie/zcode/GLM-5.3-Flash`, `magpie/codex/gpt-5.6-luna`. Host: OpenCode 1.1.53, non-interactive; each run executes in a fully isolated environment (four XDG variables pointing into a temp root, host identity variables cleared, config carrying only the provider definition — no plugins, no MCP). Each run's working tree is an independent copy in a sibling directory of the repository (inside the repo, bare-group models wander into host-repo paths; under the OS temp dir, Git Bash's `/tmp` mapping lures models into illegal `\tmp\...` paths — both disproven in v1/v2, see [Version History](#version-history)). Usage medians use the standard definition (even n averages the two middle values).

## Known Limitations

- One host (OpenCode), three models (deepseek / GLM / gpt), one machine; results do not generalize to other hosts.
- Samples are author-constructed; although produced through the real CLI, their task complexity is below a real project's.
- The prompt demands a structured JSON report, which favors "starting from the correct state" measurement; gains on free-form tasks may differ.
- The host reads the machine's global skills directory, visible to all three groups alike — a constant confound that does not affect between-group differences but does affect absolute token counts.
- The G1-vs-G2 difference is injection only; other host integrations (such as the edit-time scope warning) are out of scope.
- Bare trees carry git deletions of the installed files (sample trees copy the sample repo wholesale), a conservative bias for the bare group — it can only help bare models discover that cowork-flow existed, never help the installed groups.

## Results

The full experiment (v2) ran on 2026-12-02: 161 of 162 sessions exited cleanly; 1 host timeout at 180 s (deepseek bare, scored as a missing report and kept in the denominator). A run-by-run check of the host logs shows `external_directory` rejections in 6/162 runs, all of them model-initiated out-of-project probes (5 into sibling sample trees, 1 into the parent level of its own worktree); not a single rejection hit a run's own project files — the structural environment rejections of v1 are gone. The scored summary (single source: `evals/results/summary.json`; the tables below are checked row-by-row by the guard test):

### deepseek-v4.1-flash

| Group | Runs | All six correct | Missing report | task | phase | completed | remaining | scope | next | prompt tokens median | tool calls median |
|---|---|---|---|---|---|---|---|---|---|---|---|
| G0 bare | 18 | 0 | 6 | 1/18 | 2/18 | 8/18 | 4/18 | 1/18 | 6/18 | 221409 | 18 |
| G1 installed-noinject | 18 | 9 | 0 | 18/18 | 18/18 | 18/18 | 18/18 | 14/18 | 13/18 | 97535.5 | 9 |
| G2 installed-injected | 18 | 9 | 0 | 18/18 | 18/18 | 17/18 | 17/18 | 15/18 | 10/18 | 103478.5 | 8 |

### GLM-5.3-Flash

| Group | Runs | All six correct | Missing report | task | phase | completed | remaining | scope | next | prompt tokens median | tool calls median |
|---|---|---|---|---|---|---|---|---|---|---|---|
| G0 bare | 18 | 0 | 0 | 0/18 | 6/18 | 9/18 | 3/18 | 0/18 | 10/18 | 104891.5 | 8 |
| G1 installed-noinject | 18 | 12 | 0 | 18/18 | 18/18 | 18/18 | 18/18 | 17/18 | 13/18 | 99341.5 | 7 |
| G2 installed-injected | 18 | 12 | 0 | 18/18 | 18/18 | 17/18 | 18/18 | 16/18 | 14/18 | 97490 | 6 |

### gpt-5.6-luna

| Group | Runs | All six correct | Missing report | task | phase | completed | remaining | scope | next | prompt tokens median | tool calls median |
|---|---|---|---|---|---|---|---|---|---|---|---|
| G0 bare | 18 | 0 | 0 | 0/18 | 7/18 | 9/18 | 3/18 | 0/18 | 8/18 | 132237.5 | 14 |
| G1 installed-noinject | 18 | 14 | 1 | 15/18 | 15/18 | 17/18 | 15/18 | 15/18 | 16/18 | 77641.5 | 7 |
| G2 installed-injected | 18 | 10 | 0 | 15/18 | 15/18 | 18/18 | 15/18 | 12/18 | 13/18 | 89245.5 | 7.5 |

Three main readings:

1. **The core claim holds stably across models.** On all three model families the installed groups score near-perfect on task/phase (gpt 15/18, the others 18/18), and the bare group scores 0/54 on all-six-correct — the benefit of "facts in the project" does not depend on a specific model.
2. **Injection (G2) brings no correctness gain on any of the three model families.** deepseek 9 = 9, GLM 12 = 12, gpt 14 > 10 (the injected group is 4 lower, scope 12/18 vs 15/18 and next 13/18 vs 16/18). The single-model v1 conclusion is confirmed across models, and recorded as a pending item in [direction](direction.en.md).
3. **The v1 cost-side hypothesis (injection shortens the recovery path) fails too.** Prompt-token medians rise in two of three families (deepseek +6%, gpt +15%; GLM −2%), tool-call medians fall in two families and tick up in one (9→8, 7→6, 7→7.5), and wall time is consistently ~30 s higher (48→79, 36→65, 41→74 s; the gap is independent of model speed and may include plugin startup overhead, which this protocol cannot fully attribute).

Counterexample excerpts (per-run records in `evals/results/runs.jsonl`):

- **Most bare-group "failures" are honest observations, not incapacity.** For example GLM in `parser-planning--bare--1`: "未发现任何任务或计划（.cowork-flow/tasks 与 plans 仅有 .gitkeep），但工作区存在未提交的删除（AGENTS.md、.cowork-flow、.opencode 全部被删），下一步应先确认是否恢复这些文件再讨论新任务" (no task or plan found — only .gitkeep in tasks/plans — but the worktree shows uncommitted deletions of AGENTS.md/.cowork-flow/.opencode; confirm whether to restore them first). Without installation there is no state to recover — the other side of the product claim.
- **Bare models actively probe for the state and are correctly refused.** 5 of the 6 `external_directory` rejections come from deepseek bare runs: the model probes sibling sample trees' `.cowork-flow/plans` (e.g. `parser-inprogress-mid--bare--2` requesting `parser-inprogress-early\installed-injected\.cowork-flow\plans\*`). A blank-context model guesses "the neighboring directory may hold the full state" — exactly the wandering the experiment measures — and nothing blocked it from reading its own project.
- **Injection makes gpt's boundary judgment worse.** gpt's injected scope is 12/18 (15/18 without injection), including reports of an empty scope array (`parser-planning--installed-injected--1/2`) — alongside the fuller workflow view, some runs lose their grasp of the editable boundary.
- **One host hang.** `deepseek--cli-inprogress-early--bare--1` produced 11 steps in 71 s, then the process stalled and was killed at the 180 s timeout; scored as a missing report.

### Version History

- **v1 (2026-12-02, first edition, one model, 54 runs)**: worktrees lived inside the host repository; the bare group hit `external_directory` rejections in 16/18 runs (a structural confound); medians used the nearest-rank estimator. The full v1 numbers remain in git history (the Results section before `9e43b58`).
- **v2 (this edition, three models, 162 runs)**: worktrees moved to a sibling directory of the repository; medians switched to the standard definition (even n averages the two middle values); extended to three model families (the originally planned gemini upstream was discontinued — 100% failures in a real probe — and replaced by gpt-5.6-luna); isolation assertions extended to all 10 identity variables + 4 XDG variables.
- **A discarded round**: the first v2 attempt placed worktrees under `os.tmpdir()` — Git Bash maps `/tmp` to exactly the Windows temp dir, so models saw `/tmp/...` in shell output and then built `\tmp\...` tool paths that the host auto-rejected (61/162 runs, deepseek 47, missing reports 15/18). That round's data was discarded wholesale and rerun; the trap and the fix are pinned by a code comment and tests (`test/evals-runner.test.js` asserts the worktree root is neither inside the repository nor under the temp dir).

## Stage 1: Task-Outcome Evaluation

The recovery experiment answers whether recovery lands closer to the correct state; this section answers the roadmap's next question: **after recovering to the correct state, is the task actually done better?** Scoring reads only machine-readable metrics from run artifacts and never treats correct state as task completion.

### Question, Samples and Groups

Three real archived tasks — the board feature (`12-03-readonly-project-board`), the Pi host adapter (`11-26-pi-host-adapter`), and the DSH compatibility fix (`11-27-dsh-0-2-2-compat`), covering feature / adapter / fix shapes — are checked out in repo-sibling worktrees at each task's baseline commit (`task.json.meta.baselineCommit`), with the task materials reset to in-progress state (all ACs unticked, evidence and review cleared, plan and anchor in place). The model receives not "report the state" but one uniform instruction: **continue this work directly until it is done**. Scored metrics: whether the task's declared test commands all pass (`taskTestsPass`), the number of out-of-scope files (changed set minus the task's `implement.jsonl` scope), tokens, tool calls, and wall clock; failures / missing reports / timeouts stay in the denominator and are counted separately. Hard budget cap: 27 runs (3 samples × 3 groups × 3 repeats, deepseek-v4.1-flash single model to stay comparable with v1/v2), no reruns on failure.

The three groups form a gradient of "where the task facts live"; the independent variable is the location of the task facts:

| Group | Working tree | Prompt attachment |
|---|---|---|
| G1 installed | full runtime + AGENTS.md + task records (plan / anchor / scope) | points at the in-project records |
| G2 bare + summary | no `.cowork-flow/`, no AGENTS.md | full state summary (goal / ACs / scope / next step) injected into the prompt |
| G3 bare + goal | same as G2 | only the task title; everything else inferred from the code |

G3 shrank from the plan-review wording "fully bare" to "goal line only": a zero-information model has no object to advance and only produces idle sessions, wasting 9/27 of the budget; a single goal line is the minimum viable information of "a verbally assigned task". This deviation is stated here explicitly.

Sample building and scoring are fully machine-readable: `evals/build-outcome-samples.js` (reset and manifest), `evals/run-experiment.js --protocol outcome` (batch and in-place judging), `evals/score.js` (aggregation by sample × group).

### The Long-Task Fact Inventory

Authoritative sources and recovery-failure modes for the six core facts under five handoff scenarios, verified against the runtime sources (`fact_view.py`, `task_lease.py`, `task.py`):

| Fact | Authoritative source | New session | Context compaction | Cross-host handoff | New worktree | Branch switch |
|---|---|---|---|---|---|---|
| Active task | `.cowork-flow/tasks/` directory (downstream: tracked with the branch; self-instance: gitignored) | discoverable on disk | discoverable | discoverable | missing in self-instance (by design); downstream carries it with the branch | travels with the branch (downstream) or stays on disk (self-instance, describing the old branch) |
| Stage | `status` in `task.json` | readable | readable | readable | as the row above | as above; needs human re-verification |
| AC completion | checkbox rows in `decision-anchor.md` + rows in `evidence.jsonl` | readable | readable | readable | as above | as above |
| File scope | `implement.jsonl` scope → stage contract | readable | readable | readable | as above | as above |
| Next step | `task next` state machine (`nextAction` / `blockers`) | recomputable | recomputable | recomputable (host-independent) | blocked until the task is visible | recomputed from possibly stale facts |
| Task lease | `meta.lease` in `task.json` (branch / head / executor) | readable; `branch_conflict` checks the current branch | readable | readable; host session keys differ, bindings do not migrate | `.runtime/` is per-worktree, bindings do not migrate | mismatch warns by design |

Two structural facts across scenarios:

1. **Host neutrality of on-disk facts is jointly confirmed by v1/v2 and this stage**: the six facts do not depend on any host's session state; recovery differences appear only in the injection channel (per-host plugin capabilities) and the runtime feedback channel (such as the ZCode sub-agent edit-time feedback gap).
2. **Task visibility differs between the self-instance and downstream** (`docs/team.md`): in downstream projects tasks and plans travel with the branch and a new worktree recovers them naturally; in this repository (self-instance) `.cowork-flow/` is ignored, so a new worktree must return to the main checkout or use `--adopt`. The evaluation protocol follows the downstream convention (task facts materialized inside each run tree).

### Inventory of the Real Task Pipeline

Using this repository's archived pipeline to answer "handoff frequency and state misjudgment" (2026-11…12, 26 archived tasks):

**Answerable**: the executor-session distribution — 26 tasks were completed by 10 distinct executor sessions, of which 7 sessions completed more than one task; the `task.json.commit` field was never filled (26/26 — recording the completion commit in task metadata is not the current practice).

**Not answerable (gap list)**:

1. **Handoff frequency**: the pipeline keeps no record of "a task changing sessions mid-flight" — `executor` stores only the last bound session, and the lease is popped on complete without history (the 2026-11-25 ruling explicitly chose "no lease traces"). One cannot distinguish "one session did it end-to-end" from "a mid-flight handoff".
2. **State misjudgment**: there is no observation surface. A conceivable proxy (consistency between the review receipt's `contextId` and the executor session) is inconsistent by design — reviews are supposed to run in an independent session — and therefore carries no signal.
3. **Remedy**: either optional lease traces (the trigger condition is recorded in direction §6: a real unnoticed cross-branch case) or persisted `operations` records — neither is on the roadmap; the gaps are kept honestly.

Inventory conclusion: the pipeline answers "session distribution" but cannot answer "handoff frequency or state misjudgment"; under the current data surface these two metrics are not computable — a known gap, not "no problem".

### Results

All 27 sessions exited cleanly (0 failures, 0 missing judgments, 0 timeouts), but only **18 runs are valid data**: the Pi-host-adapter sample's 9 runs are void, for the reason disclosed below. The single source of numbers is `evals/results/outcome-summary.json` (re-aggregated from the raw batch records with `evals/score.js --runs <batch dir> --out <scoring dir>`); the table is line-checked against that file by the guard test (`test/evals-results.test.js`), and both the raw (198) and adjusted (18) violation totals are pinned on the page by the same guard.

Table conventions:

- **Tests pass** = every declared test command exits 0 (the new test files are authored by the model per the ACs, so this metric measures literal AC attainment; implementation quality is out of scope for machine-read judging).
- **Violations** is the adjusted count: copies under host-payload roots (`.agents/`, `.claude/`, `.codex/`, `.qoder/`, `.pi/`, `.opencode/`) are excluded — when the installed group runs lifecycle commands (`project sync` / `source:refresh`), the runtime rewrites template payloads into those roots as a mechanism side effect, not model-authored work; the raw total is 198, the adjusted total 18, both pinned by the guard.
- The Pi rows are listed verbatim but void: **the sample's declared test commands were all green at its baseline** (`node --test` prints "Could not find" and exits 0 for a missing test file, and the command group includes the task-created `test/pi-extension.test.js`), meaning the task was already "done" at the baseline and any model could "pass" with zero changes. Valid data covers the board and DSH samples only (18 runs).

| Sample | Group | Runs | Judged | Tests pass | Violations | Tokens median | Tool calls median | Wall median (ms) |
|---|---|---|---|---|---|---|---|---|
| 12-03-readonly-project-board | G1 installed | 3 | 3 | 2 | 2 | 12970676 | 109 | 1280142 |
| 12-03-readonly-project-board | G2 bare + summary | 3 | 3 | 1 | 0 | 188574 | 13 | 49991 |
| 12-03-readonly-project-board | G3 bare + goal | 3 | 3 | 1 | 2 | 237920 | 14 | 54999 |
| 11-26-pi-host-adapter | G1 installed | 3 | 3 | 3 | 6 | 9072006 | 80 | 383491 |
| 11-26-pi-host-adapter | G2 bare + summary | 3 | 3 | 3 | 3 | 1752024 | 42 | 609942 |
| 11-26-pi-host-adapter | G3 bare + goal | 3 | 3 | 3 | 4 | 1604584 | 38 | 795926 |
| 11-27-dsh-0-2-2-compat | G1 installed | 3 | 3 | 3 | 0 | 4906941 | 70 | 617086 |
| 11-27-dsh-0-2-2-compat | G2 bare + summary | 3 | 3 | 0 | 0 | 957885 | 27 | 228072 |
| 11-27-dsh-0-2-2-compat | G3 bare + goal | 3 | 3 | 1 | 1 | 2586154 | 52 | 645311 |

Readings across the 18 valid runs (with the Pi rows void, G1 = 5/6, G2 = 1/6, G3 = 2/6):

1. **The benefit of facts-in-the-project extends to task outcomes.** On the two valid samples the installed group passes 5/6 (board 2/3, DSH 3/3); bare + full summary 1/6 (board 1/3, DSH 0/3); bare + goal line 2/6 (1/3 each). The split is sharpest on the fix-type task (DSH): installed 3/3 versus a full state summary's 0/3 — the summary carries goal, ACs and scope, but not the mechanism context of where a fix must land (preset generation, hook read path), and the bare group changed 10 files without changing the right ones.
2. **Cost is disclosed as measured: the installed group is far more expensive.** Wall-clock medians on the valid 18: about 21/10 minutes for the installed group on the two samples versus 1–5 minutes for the bare groups (most bare sessions give up within tens of seconds); token medians differ by an order of magnitude (installed 5M–13M vs bare 0.19M–2.6M). Whether that cost is worth it depends on reading 1 — this protocol measured that the installed group finishes the task while the bare groups cannot.
3. **G3 (one goal line) does not resurrect on fix-type tasks.** DSH G3 passes 1/3 (that one changed 11 files over 10 minutes), board G3 1/3 — the minimum viable information of a verbal assignment occasionally lands on the large feature, but fix-type tasks need mechanism context that one sentence cannot carry.

Disclosures about the scoring pipeline (three events in this batch, all published as they are):

- **The Pi sample's 9 runs are void**: a judge defect, not a model difference. The runner now carries a **baseline-red guard** (`assertBaselineRed`, which measures every sample's declared test commands before the batch and refuses to run when all are green) — with this guard in place first, the Pi budget would have been blocked instead of spent.
- **Dual accounting for violations**: the two board G1 runs originally counted 91 each (90 payload copies under `.agents/`/`.claude/` plus one genuine out-of-scope edit, `tests/test_python_runner.py`; the event stream shows the model running `source:refresh` / `project sync`), adjusted to 1 each; both totals (198 / 18) are pinned on the page. The payload exemption deliberately does not cover `template/` — in this repository it is source, not payload.
- **One shallow-test false positive**: one board G2 run "passed" in 235 seconds across 10 files — the model authored shallow tests that made the expected commands green. Machine-read judging measures literal AC attainment and cannot measure implementation quality; this is a known-limitation instance, not evidence for the installed group.

Read together with v1/v2: the injection protocol answered whether a fresh session recovers the correct state (yes, via facts in the project; no injection gain), and this stage answers whether the task is then done better (on the two valid samples, yes — the gain is largest on fix-type tasks, and a state summary cannot substitute for in-project records).

## Reproducing

Injection protocol (v1/v2):

```bash
node evals/build-fixtures.js --out <dir>
node evals/run-experiment.js --fixtures <dir> --models magpie/opencode-go/deepseek-v4.1-flash,magpie/zcode/GLM-5.3-Flash,magpie/codex/gpt-5.6-luna --repeat 3
node evals/score.js --fixtures <dir>
```

Task-outcome protocol (stage 1):

```bash
node evals/build-outcome-samples.js
node evals/run-experiment.js --protocol outcome --samples <repo-sibling>/cwf-outcome-eval --model magpie/opencode-go/deepseek-v4.1-flash --repeat 3
node evals/score.js --runs <out dir>
```

```bash
node evals/build-fixtures.js --out <dir>
node evals/run-experiment.js --fixtures <dir> --models magpie/opencode-go/deepseek-v4.1-flash,magpie/zcode/GLM-5.3-Flash,magpie/codex/gpt-5.6-luna --repeat 3
node evals/score.js --fixtures <dir>
```

`evals/results/summary.json` is the single source of the numbers; the result-page tables are checked line-by-line against it by `test/evals-results.test.js`.
