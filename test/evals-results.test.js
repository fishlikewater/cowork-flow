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
