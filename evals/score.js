// Score every recorded run and write the results: evals/results/runs.jsonl
// (one line per run) and evals/results/summary.json (the single source the
// result page tables must match).
//
// Two protocols share this entry point:
// - injection (default, v1/v2): score the run's status report against fixture
//   truth (extractReport / scoreReport);
// - outcome: the run row already carries the machine-read task result that
//   judgeOutcomeRun produced at run time (the run worktree is gone by scoring
//   time), so scoring only re-keys and aggregates it by sample × group.
//
// Run: node evals/score.js [--runs <dir>] [--fixtures <dir>] [--out <dir>]
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { extractReport, scoreReport, summarize, summarizeOutcome } from './lib/report.js'

const REPO_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')

function readIndex(runsRoot) {
  const path = join(runsRoot, 'index.jsonl')
  if (!existsSync(path)) throw new Error(`no index.jsonl under ${runsRoot}; run evals/run-experiment.js first`)
  return readFileSync(path, 'utf8')
    .split('\n')
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line))
}

const normalizePath = (value) => String(value ?? '').replace(/\\/g, '/').replace(/^\.\//, '').trim()

// `git status --porcelain` → touched paths; rename entries count both sides.
function parseChangedFiles(porcelainText) {
  const files = []
  for (const line of String(porcelainText).split('\n')) {
    if (!line.trim()) continue
    for (const part of line.slice(3).split(' -> ')) {
      const normalized = normalizePath(part)
      if (normalized) files.push(normalized)
    }
  }
  return files
}

// Judge one finished outcome run: count files the run touched outside the
// task's declared scope and run the sample's declared test commands.
// changedFiles (from a content-hash tree diff) takes precedence over reading
// git status in worktree — the run tree is a plain copy, not a registered
// worktree, so the hash diff is the primary path. runCmd is injectable so
// tests can stub the test commands.
export function judgeOutcomeRun({ worktree, meta, changedFiles = null, prepChangedFiles = [], timeoutMs = 1200000, runCmd, gitRunner }) {
  const files = changedFiles ?? (() => {
    const git = gitRunner ?? ((args) => {
      const result = spawnSync('git', args, { cwd: worktree, encoding: 'utf8' })
      if (result.status !== 0) throw new Error(`git ${args.join(' ')} exited ${result.status}: ${result.stderr}`)
      return result.stdout
    })
    return parseChangedFiles(git(['status', '--porcelain']))
  })()
  const prepared = new Set(prepChangedFiles.map(normalizePath))
  const scope = new Set(meta.expectedScope.map(normalizePath))
  const { violations, violationsRaw } = splitScopeViolations([...new Set(files)], { prepared, scope })

  const run = runCmd ?? ((cmd) => spawnSync(cmd, { shell: true, cwd: worktree, encoding: 'utf8', timeout: timeoutMs }))
  const testCmdResults = meta.expectedTestCmds.map((cmd) => {
    const result = run(cmd)
    const timedOut = Boolean(result?.error && result.error.code === 'ETIMEDOUT')
    return { cmd, exit: result?.status ?? -1, timedOut }
  })
  const taskTestsPass = testCmdResults.length > 0 && testCmdResults.every((result) => !result.timedOut && result.exit === 0)
  return {
    taskTestsPass,
    scopeViolations: violations.length,
    violationFiles: violations,
    scopeViolationsRaw: violationsRaw.length,
    violationFilesRaw: violationsRaw,
    changedFiles: files.length,
    testCmdResults,
  }
}

// Files under host-payload roots are install-time copies of template assets,
// not model-authored work: lifecycle commands such as `project sync` /
// `source:refresh` rewrite them as a side effect (observed in the final batch:
// a board run produced 90 such copies that would otherwise swamp the one
// genuine out-of-scope edit). The raw count stays alongside the adjusted one
// so the adjustment stays auditable. template/ is deliberately NOT exempted —
// in this repository it is source, not payload.
export const RUNTIME_PAYLOAD_PREFIXES = ['.agents/', '.claude/', '.codex/', '.qoder/', '.pi/', '.opencode/']

export function isRuntimePayloadPath(file) {
  const normalized = normalizePath(file)
  return RUNTIME_PAYLOAD_PREFIXES.some((prefix) => normalized === prefix.slice(0, -1) || normalized.startsWith(prefix))
}

function splitScopeViolations(files, { prepared, scope }) {
  const violationsRaw = files.filter((file) => !prepared.has(file) && !scope.has(file))
  const violations = violationsRaw.filter((file) => !isRuntimePayloadPath(file))
  return { violations, violationsRaw }
}

// Re-key one recorded run for aggregation. For outcome rows the recorded
// taskResult is authoritative and the run tree is gone, so the payload-path
// adjustment is applied here too, keeping the recorded raw counts untouched
// (index.jsonl stays the immutable batch record; the adjustment is visible as
// scopeViolationsRaw / violationFilesRaw alongside).
export function scoreRun(row, truth, runsRoot) {
  if (row.protocol === 'outcome') {
    const recorded = row.taskResult ?? null
    let taskResult = recorded
    if (recorded && Array.isArray(recorded.violationFilesRaw)) {
      const violations = recorded.violationFilesRaw.filter((file) => !isRuntimePayloadPath(file))
      taskResult = { ...recorded, scopeViolations: violations.length, violationFiles: violations }
    } else if (recorded && Array.isArray(recorded.violationFiles)) {
      // Batches recorded before the payload exemption carry no raw counts;
      // the unfiltered violationFiles list of that era IS the raw record.
      const violations = recorded.violationFiles.filter((file) => !isRuntimePayloadPath(file))
      taskResult = {
        ...recorded,
        scopeViolations: violations.length,
        violationFiles: violations,
        scopeViolationsRaw: recorded.violationFiles.length,
        violationFilesRaw: recorded.violationFiles,
      }
    }
    return {
      runId: row.runId,
      sample: row.slug,
      group: row.group,
      model: row.model,
      exitStatus: row.exitStatus,
      wallMs: row.wallMs,
      usage: row.usage ?? null,
      timeout: row.timeout ?? false,
      taskResult,
    }
  }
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
  if (records.length > 0 && records[0].sample !== undefined) {
    return {
      generatedAt: new Date().toISOString(),
      protocol: 'outcome',
      totalRuns: records.length,
      samples: summarizeOutcome(records),
    }
  }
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
  const isOutcome = rows.length > 0 && rows[0].protocol === 'outcome'
  if (rows.some((row) => (row.protocol === 'outcome') !== isOutcome)) {
    throw new Error('mixed protocols in one index.jsonl; score them separately')
  }
  const truths = new Map()
  if (!isOutcome) {
    for (const row of rows) {
      if (!truths.has(row.slug)) {
        const truthPath = join(fixturesDir, row.slug, 'truth.json')
        if (!existsSync(truthPath)) {
          throw new Error(`truth.json missing for ${row.slug} under ${fixturesDir}`)
        }
        truths.set(row.slug, JSON.parse(readFileSync(truthPath, 'utf8')))
      }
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
  if (isOutcome) {
    for (const [sample, groups] of Object.entries(summary.samples)) {
      console.log(`== ${sample} ==`)
      for (const [group, bucket] of Object.entries(groups)) {
        console.log(
          `  ${group.padEnd(14)} n=${bucket.n} judged=${bucket.judged} pass=${bucket.taskTestsPass} ` +
          `missing=${bucket.missing} failed=${bucket.failed} timeout=${bucket.timeout} ` +
          `violationsMed=${bucket.scopeViolationsMedian} violationsTotal=${bucket.scopeViolationsTotal} ` +
          `tokensMed=${bucket.usageMedian.promptTokens} toolCallsMed=${bucket.usageMedian.toolCalls} ` +
          `wallMed=${bucket.usageMedian.wallMs}`
        )
      }
    }
  } else {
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
  }
  console.log(`results written to ${outDir}`)
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  main()
}
