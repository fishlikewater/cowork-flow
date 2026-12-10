import { test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const repoRoot = resolve(join(here, '..'))
const summaryPath = join(repoRoot, 'evals', 'results', 'summary.json')
const runsPath = join(repoRoot, 'evals', 'results', 'runs.jsonl')

const GROUP_LABELS = {
  zh: { bare: 'G0 未安装', 'installed-noinject': 'G1 已安装无注入', 'installed-injected': 'G2 已安装有注入' },
  en: { bare: 'G0 bare', 'installed-noinject': 'G1 installed-noinject', 'installed-injected': 'G2 installed-injected' },
}

// The result-page tables must be generated from summary.json, never hand-typed:
// each row is one exact line and the test rebuilds it from the summary, for
// every model × group bucket.
function expectedRow(group, bucket, labels) {
  const cell = (field) => `${bucket.fields[field].correct}/${bucket.fields[field].total}`
  return [
    `| ${labels[group]}`,
    `${bucket.n}`,
    `${bucket.allCorrect}`,
    `${bucket.reportMissing}`,
    cell('task'), cell('phase'), cell('completed'), cell('remaining'), cell('scope'), cell('next'),
    `${bucket.usageMedian.promptTokens}`,
    `${bucket.usageMedian.toolCalls}`,
  ].join(' | ') + ' |'
}

test('result tables equal summary.json for every model and group', () => {
  assert.ok(existsSync(summaryPath), 'summary.json must exist (run evals/score.js first)')
  const summary = JSON.parse(readFileSync(summaryPath, 'utf8'))
  assert.ok(summary.models && !summary.groups, 'v2 summary must bucket by models')
  for (const [lang, file] of [['zh', 'docs/evaluation.md'], ['en', 'docs/evaluation.en.md']]) {
    const page = readFileSync(join(repoRoot, file), 'utf8')
    for (const [model, groups] of Object.entries(summary.models)) {
      for (const [group, bucket] of Object.entries(groups)) {
        const row = expectedRow(group, bucket, GROUP_LABELS[lang])
        assert.ok(page.includes(row), `${file} must contain the ${model} / ${group} row exactly as summarized:\n${row}`)
      }
    }
  }
})

test('runs cover the declared multi-model sample size', () => {
  assert.ok(existsSync(runsPath), 'runs.jsonl must exist')
  const lines = readFileSync(runsPath, 'utf8').split('\n').filter((l) => l.trim())
  const summary = JSON.parse(readFileSync(summaryPath, 'utf8'))
  // Pins for the published v2 edition: three model families × 6 samples ×
  // 3 groups × 3 repeats = 162. These are literal so that dropping a model
  // or a run cannot regenerate a "green" result page.
  assert.equal(Object.keys(summary.models).length, 3, 'the published edition covers exactly three models')
  assert.equal(lines.length, 162)
  assert.equal(lines.length, summary.totalRuns, 'runs.jsonl lines must equal summary.totalRuns')
  assert.equal(lines.length, Object.keys(summary.models).length * 6 * 3 * 3, 'runs = models × 6 samples × 3 groups × 3 repeats')
  const rows = lines.map((l) => JSON.parse(l))
  const slugs = new Set(rows.map((r) => r.slug))
  assert.equal(slugs.size, 6)
  const models = new Set(rows.map((r) => r.model))
  assert.deepEqual(models, new Set(Object.keys(summary.models)))
  for (const row of rows) {
    assert.ok(row.model, 'every run row must record its model')
  }
})

// Stage 1 (task-outcome protocol): the published sample × group table must be
// rebuildable from outcome-summary.json, and the payload-adjusted violation
// counts must not silently swallow the raw counts recorded at run time.
const OUTCOME_SUMMARY_PATH = join(repoRoot, 'evals', 'results', 'outcome-summary.json')
const OUTCOME_RUNS_PATH = join(repoRoot, 'evals', 'results', 'outcome-runs.jsonl')
const OUTCOME_SAMPLES = ['12-03-readonly-project-board', '11-26-pi-host-adapter', '11-27-dsh-0-2-2-compat']
const OUTCOME_GROUPS = ['installed', 'bare-summary', 'bare-goal']
const OUTCOME_GROUP_LABELS = {
  zh: { installed: 'G1 安装 cowork-flow', 'bare-summary': 'G2 裸 + 状态摘要', 'bare-goal': 'G3 裸 + 仅目标' },
  en: { installed: 'G1 installed', 'bare-summary': 'G2 bare + summary', 'bare-goal': 'G3 bare + goal' },
}

function expectedOutcomeRow(sample, group, bucket, labels) {
  return [
    `| ${sample}`,
    labels[group],
    `${bucket.n}`,
    `${bucket.judged}`,
    `${bucket.taskTestsPass}`,
    `${bucket.scopeViolationsTotal}`,
    `${bucket.usageMedian.promptTokens}`,
    `${bucket.usageMedian.toolCalls}`,
    `${bucket.usageMedian.wallMs}`,
  ].join(' | ') + ' |'
}

test('stage-1 outcome tables equal outcome-summary.json for every sample and group', () => {
  assert.ok(existsSync(OUTCOME_SUMMARY_PATH), 'outcome-summary.json must exist (run evals/score.js --runs <outcome dir> first)')
  const summary = JSON.parse(readFileSync(OUTCOME_SUMMARY_PATH, 'utf8'))
  assert.equal(summary.protocol, 'outcome')
  assert.equal(summary.totalRuns, 27, 'the published stage-1 edition is the 27-run batch')
  for (const [lang, file] of [['zh', 'docs/evaluation.md'], ['en', 'docs/evaluation.en.md']]) {
    const page = readFileSync(join(repoRoot, file), 'utf8')
    for (const sample of OUTCOME_SAMPLES) {
      for (const group of OUTCOME_GROUPS) {
        const row = expectedOutcomeRow(sample, group, summary.samples[sample][group], OUTCOME_GROUP_LABELS[lang])
        assert.ok(page.includes(row), `${file} must contain the outcome ${sample} / ${group} row exactly as summarized:\n${row}`)
      }
    }
  }
})

test('stage-1 raw violation counts stay auditable on the result page', () => {
  const rows = readFileSync(OUTCOME_RUNS_PATH, 'utf8').trim().split('\n').map((l) => JSON.parse(l))
  assert.equal(rows.length, 27, 'outcome-runs.jsonl must carry the full batch')
  const rawTotal = rows.reduce((sum, row) => sum + (row.taskResult?.scopeViolationsRaw ?? 0), 0)
  const adjustedTotal = rows.reduce((sum, row) => sum + (row.taskResult?.scopeViolations ?? 0), 0)
  assert.ok(rawTotal > adjustedTotal, `payload exemption must be visible in the data (raw ${rawTotal} vs adjusted ${adjustedTotal})`)
  for (const [lang, file] of [['zh', 'docs/evaluation.md'], ['en', 'docs/evaluation.en.md']]) {
    const page = readFileSync(join(repoRoot, file), 'utf8')
    assert.ok(
      page.includes(String(rawTotal)),
      `${file} must state the raw violation total ${rawTotal} alongside the adjusted table`
    )
  }
})
