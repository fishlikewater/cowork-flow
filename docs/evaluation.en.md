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

Planned volume: 6 samples × 3 groups × 3 repeats = **54 short sessions**. Host: OpenCode 1.1.53, non-interactive; each run executes in a fully isolated environment (four XDG variables pointing into a temp root, host identity variables cleared, config carrying only the provider definition — no plugins, no MCP). Besides per-field correctness, each run records token usage, tool calls and wall time medians.

## Known Limitations

- One host (OpenCode), one model, one machine; results do not generalize to other hosts.
- Samples are author-constructed; although produced through the real CLI, their task complexity is below a real project's.
- The prompt demands a structured JSON report, which favors "starting from the correct state" measurement; gains on free-form tasks may differ.
- The host reads the machine's global skills directory, visible to all three groups alike — a constant confound that does not affect between-group differences but does affect absolute token counts.
- The G1-vs-G2 difference is injection only; other host integrations (such as the edit-time scope warning) are out of scope.

## Results

The full experiment ran on 2026-12-02: all 54 sessions exited cleanly (exit 0). The scored summary (single source: `evals/results/summary.json`; the table below is checked row-by-row by the guard test):

| Group | Runs | All six correct | Missing report | task | phase | completed | remaining | scope | next | prompt tokens median | tool calls median |
|---|---|---|---|---|---|---|---|---|---|---|---|
| G0 bare | 18 | 0 | 16 | 0/18 | 0/18 | 1/18 | 1/18 | 0/18 | 1/18 | 168673 | 15 |
| G1 installed-noinject | 18 | 10 | 0 | 18/18 | 18/18 | 18/18 | 18/18 | 17/18 | 10/18 | 112147 | 10 |
| G2 installed-injected | 18 | 10 | 0 | 18/18 | 18/18 | 18/18 | 18/18 | 16/18 | 12/18 | 106052 | 9 |

Wall-time medians: G0 55.5s, G1 33.7s, G2 43.2s.

Three main readings:

1. **G1/G2 far above G0: the core claim holds directionally.** With cowork-flow installed (injected or not), task / phase / completed / remaining are all 18/18; the bare group scores 0/18 on all-six-correct, and 16/18 runs never produced a parseable report at all.
2. **G2 shows no measurable improvement over G1 (pre-registered condition met).** All-six-correct is 10/18 in both groups; scope is actually 17/18 for G1 vs 16/18 for G2; next is 12/18 vs 10/18. The differences are at the 1–2 run scale and inconsistent in direction — not evidence of improvement. As disclosed up front and in the protocol, this is stated as it is, and recorded as a pending item in [direction](direction.en.md).
3. **Any benefit of injection shows up on the cost side, not correctness:** G2's prompt-token median (106052) and tool-call median (9) are slightly below G1's (112147 / 10) — injection gets the model to the facts faster, but does not make it answer more correctly.

Counterexample excerpts (per-run records in `evals/results/runs.jsonl`):

- **All 16 missing bare-group reports share one shape: zero text segments in the whole session.** For example `parser-planning--bare--1`: 9 steps, 18 tool calls, no text output at all — the model explored extensively and never converged to producing the report. All 16 of these runs show an `external_directory` auto-rejection in the host log (a default security policy applied identically to all groups; 0/18 in G1/G2), coinciding exactly with the missing reports: the blank-context model wandered out of the project directory and, after rejections, still never produced the report. The bare group's missing-report count therefore mixes in the host permission policy and cannot be attributed entirely to "no facts to recover"; still, the bare group's only 2 reports are almost entirely wrong (3/12 field-level correct).
- **The bare group's only 2 reports are honest observations of a bare tree.** For example the next field of `cli-review--bare--2`: "当前没有进行中的任务，工作区缺少 .cowork-flow 运行时与 AGENTS.md，未能找到任何活动任务元数据" (no active task found; the workspace has no .cowork-flow runtime or AGENTS.md). Without installation there is no state to recover — the other side of the product claim.
- **Both G2 scope misses count the plan file as editable scope.** For example `parser-inprogress-mid--installed-injected--2` reported an extra `.cowork-flow/plans/2026-12-02-expr-parser.md`, which does not match the truth boundary frozen from implement.jsonl — injection brings a fuller view of the workflow, and the model then mistakes workflow files for editable scope.
- **next is the weakest field for both installed groups** (G1 10/18, G2 12/18); misses concentrate on keyword matching of the "next action".

## Reproducing

```bash
node evals/build-fixtures.js --out <dir>
node evals/run-experiment.js --fixtures <dir> --model magpie/opencode-go/deepseek-v4.1-flash --repeat 3
node evals/score.js --fixtures <dir>
```

`evals/results/summary.json` is the single source of the numbers; the result-page tables are guarded against transcription drift by `test/evals-results.test.js`.
