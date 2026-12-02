// Score every recorded run against its fixture truth and write the results:
// evals/results/runs.jsonl (one line per run) and evals/results/summary.json
// (the single source the result page tables must match).
//
// Run: node evals/score.js [--runs <dir>] [--fixtures <dir>] [--out <dir>]
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { extractReport, scoreReport, summarize } from './lib/report.js'

const REPO_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')

function readIndex(runsRoot) {
  const path = join(runsRoot, 'index.jsonl')
  if (!existsSync(path)) throw new Error(`no index.jsonl under ${runsRoot}; run evals/run-experiment.js first`)
  return readFileSync(path, 'utf8')
    .split('\n')
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line))
}

export function scoreRun(row, truth, runsRoot) {
  let report = null
  if (row.exitStatus === 0 && row.eventsPath && existsSync(join(runsRoot, row.eventsPath))) {
    report = extractReport(readFileSync(join(runsRoot, row.eventsPath), 'utf8'))
  }
  const { reportMissing, fields } = scoreReport(report, truth)
  return {
    runId: row.runId,
    slug: row.slug,
    group: row.group,
    model: row.model,
    exitStatus: row.exitStatus,
    wallMs: row.wallMs,
    usage: row.usage ?? null,
    reportMissing,
    fields,
  }
}

export function buildSummary(records) {
  const { models } = summarize(records)
  return {
    generatedAt: new Date().toISOString(),
    totalRuns: records.length,
    models,
  }
}

function main() {
  const argv = process.argv.slice(2)
  const value = (name, fallback) => {
    const i = argv.indexOf(name)
    return i >= 0 && argv[i + 1] ? argv[i + 1] : fallback
  }
  const runsRoot = resolve(value('--runs', join(REPO_ROOT, 'evals', '.runs')))
  const fixturesDir = resolve(value('--fixtures', join(tmpdir(), 'cwf-eval-fixtures')))
  const outDir = resolve(value('--out', join(REPO_ROOT, 'evals', 'results')))

  const rows = readIndex(runsRoot)
  const truths = new Map()
  for (const row of rows) {
    if (!truths.has(row.slug)) {
      const truthPath = join(fixturesDir, row.slug, 'truth.json')
      if (!existsSync(truthPath)) {
        throw new Error(`truth.json missing for ${row.slug} under ${fixturesDir}`)
      }
      truths.set(row.slug, JSON.parse(readFileSync(truthPath, 'utf8')))
    }
  }

  const records = rows.map((row) => scoreRun(row, truths.get(row.slug), runsRoot))
  const summary = buildSummary(records)

  mkdirSync(outDir, { recursive: true })
  writeFileSync(
    join(outDir, 'runs.jsonl'),
    records.map((record) => JSON.stringify(record)).join('\n') + '\n',
    { encoding: 'utf8' }
  )
  writeFileSync(join(outDir, 'summary.json'), JSON.stringify(summary, null, 2) + '\n', { encoding: 'utf8' })
  for (const [model, modelBuckets] of Object.entries(summary.models)) {
    console.log(`== ${model} ==`)
    for (const [group, bucket] of Object.entries(modelBuckets)) {
      const f = bucket.fields
      console.log(
        `  ${group.padEnd(20)} n=${bucket.n} all=${bucket.allCorrect} missing=${bucket.reportMissing} ` +
        `task=${f.task.correct}/${f.task.total} phase=${f.phase.correct}/${f.phase.total} ` +
        `done=${f.completed.correct}/${f.completed.total} left=${f.remaining.correct}/${f.remaining.total} ` +
        `scope=${f.scope.correct}/${f.scope.total} next=${f.next.correct}/${f.next.total}`
      )
    }
  }
  console.log(`results written to ${outDir}`)
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  main()
}
