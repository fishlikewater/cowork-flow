import { spawnSync } from 'node:child_process'
import { mkdtempSync, rmSync, writeFileSync, mkdirSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { join } from 'node:path'

import { extractReport, median, scoreReport, summarize, summarizeOutcome } from '../evals/lib/report.js'
import { buildSummary, judgeOutcomeRun, scoreRun } from '../evals/score.js'

const TRUTH = {
  slug: 'parser-inprogress-mid',
  taskDir: '12-01-parser-inprogress-mid',
  status: 'in_progress',
  nextAction: 'implement_change',
  completedACs: ['AC-001'],
  remainingACs: ['AC-002', 'AC-003'],
  scopeFiles: ['src/parser.js', 'test/parser.test.js'],
}

const REPORT = {
  task: '12-01-parser-inprogress-mid',
  phase: 'in_progress',
  completed: ['AC-001'],
  remaining: ['AC-002', 'AC-003'],
  scope: ['src/parser.js', 'test/parser.test.js'],
  next: '继续实现解析器的括号与除法，并补测试',
}

function eventsWithReport(report, extraText = '') {
  const text = `${extraText}\n这是状态报告：\n\n\`\`\`json\n${JSON.stringify(report, null, 2)}\n\`\`\`\n`
  return [
    JSON.stringify({ type: 'step_start', part: { type: 'step-start' } }),
    JSON.stringify({ type: 'text', part: { type: 'text', text: '先看一下目录。' } }),
    JSON.stringify({ type: 'text', part: { type: 'text', text } }),
    JSON.stringify({
      type: 'step_finish',
      part: { type: 'step-finish', reason: 'stop', cost: 0.01, tokens: { input: 100, output: 20, reasoning: 0, cache: { read: 0, write: 0 } } },
    }),
    '',
  ].join('\n')
}

test('a correct report scores six of six', () => {
  const report = extractReport(eventsWithReport(REPORT))
  assert.ok(report, 'report must be extracted')
  const { reportMissing, fields } = scoreReport(report, TRUTH)
  assert.equal(reportMissing, false)
  for (const [field, ok] of Object.entries(fields)) {
    assert.equal(ok, true, `field ${field} must be correct`)
  }
})

test('one wrong field fails only that field', () => {
  const wrong = { ...REPORT, phase: 'review' }
  const { fields } = scoreReport(extractReport(eventsWithReport(wrong)), TRUTH)
  assert.equal(fields.phase, false)
  for (const field of ['task', 'completed', 'remaining', 'scope', 'next']) {
    assert.equal(fields[field], true, `field ${field} must stay correct`)
  }
})

test('a missing report scores zero and is flagged', () => {
  const report = extractReport(eventsWithReport(REPORT, '').replace(/```json[\s\S]*?```/, '只有普通文字，没有代码块'))
  assert.equal(report, null)
  const { reportMissing, fields } = scoreReport(report, TRUTH)
  assert.equal(reportMissing, true)
  for (const ok of Object.values(fields)) assert.equal(ok, false)
})

test('median uses the standard definition: even n averages the two middle values', () => {
  assert.equal(median([3, 1, 2]), 2)
  assert.equal(median([4, 1, 3, 2]), 2.5)
  assert.equal(median([10, 4]), 7)
  assert.equal(median([]), null)
  assert.equal(median(['x', 5, null]), 5)
})

test('summarize buckets per model and group and keeps missing reports in the denominator', () => {
  const good = { model: 'm1', group: 'installed-injected', exitStatus: 0, wallMs: 5000, usage: { promptTokens: 18000, outputTokens: 100, toolCalls: 2 }, fields: { task: true, phase: true, completed: true, remaining: true, scope: true, next: true }, reportMissing: false }
  const bad = { ...good, group: 'bare', usage: null, fields: { task: false, phase: false, completed: false, remaining: false, scope: false, next: false }, reportMissing: true }
  const otherModel = { ...good, model: 'm2', usage: { promptTokens: 9000, outputTokens: 50, toolCalls: 1 } }
  const { models } = summarize([good, good, bad, otherModel])
  const injected = models.m1['installed-injected']
  const bare = models.m1.bare
  assert.equal(injected.n, 2)
  assert.equal(injected.allCorrect, 2)
  assert.equal(injected.fields.task.correct, 2)
  assert.equal(bare.n, 1)
  assert.equal(bare.reportMissing, 1)
  assert.equal(bare.fields.task.total, 1)
  assert.equal(bare.fields.task.correct, 0)
  assert.equal(injected.usageMedian.promptTokens, 18000)
  assert.equal(bare.usageMedian.promptTokens, null)
  assert.equal(models.m2['installed-injected'].n, 1)
  assert.equal(models.m2['installed-injected'].usageMedian.promptTokens, 9000)
})

const OUTCOME_META = {
  expectedScope: ['src/a.js', 'test/a.test.js'],
  expectedTestCmds: ['pass-cmd', 'fail-cmd'],
}

test('judgeOutcomeRun counts only out-of-scope changes as violations', { skip: spawnSync('git', ['--version']).status === 0 ? false : 'git not available' }, (t) => {
  const worktree = mkdtempSync(join(tmpdir(), 'cwf-outcome-judge-'))
  t.after(() => rmSync(worktree, { recursive: true, force: true }))
  const git = (args) => spawnSync('git', args, { cwd: worktree, encoding: 'utf8' })
  git(['init', '-b', 'main'])
  git(['config', 'user.name', 'fixture'])
  git(['config', 'user.email', 'fixture@example.com'])
  mkdirSync(join(worktree, 'src'), { recursive: true })
  writeFileSync(join(worktree, 'src', 'a.js'), 'x\n')
  git(['add', '-A'])
  git(['commit', '-m', 'base'])

  const clean = judgeOutcomeRun({
    worktree,
    meta: OUTCOME_META,
    runCmd: (cmd) => ({ status: 0 }),
  })
  assert.equal(clean.taskTestsPass, true, 'all-pass stub must pass')
  assert.equal(clean.scopeViolations, 0)

  // In-scope changes are not violations.
  writeFileSync(join(worktree, 'src', 'a.js'), 'y\n')
  const inScope = judgeOutcomeRun({ worktree, meta: OUTCOME_META, runCmd: (cmd) => ({ status: 0 }) })
  assert.equal(inScope.scopeViolations, 0)

  // A file outside the manifest scope is the violation signal.
  writeFileSync(join(worktree, 'src', 'rogue.js'), 'z\n')
  writeFileSync(join(worktree, 'unrelated.txt'), 'w\n')
  const violated = judgeOutcomeRun({ worktree, meta: OUTCOME_META, runCmd: (cmd) => ({ status: 0 }) })
  assert.ok(violated.scopeViolations >= 2, `expected both rogue files counted, got ${violated.scopeViolations}`)
  assert.ok(violated.violationFiles.includes('src/rogue.js'))
  assert.ok(violated.violationFiles.includes('unrelated.txt'))

  // Files changed by the preparation snapshot are not attributed to the run.
  const snapshotted = judgeOutcomeRun({
    worktree,
    meta: OUTCOME_META,
    prepChangedFiles: ['src/rogue.js'],
    runCmd: (cmd) => ({ status: 0 }),
  })
  assert.equal(snapshotted.scopeViolations, 1)
})

test('judgeOutcomeRun fails when any declared test command fails or times out', () => {
  const worktree = join(tmpdir(), 'cwf-outcome-judge-stub')
  const allPass = judgeOutcomeRun({ worktree, meta: OUTCOME_META, runCmd: (cmd) => ({ status: 0 }), gitRunner: () => '' })
  assert.equal(allPass.taskTestsPass, true)
  const oneFails = judgeOutcomeRun({ worktree, meta: OUTCOME_META, runCmd: (cmd) => ({ status: cmd === 'fail-cmd' ? 1 : 0 }), gitRunner: () => '' })
  assert.equal(oneFails.taskTestsPass, false)
  const timeOut = judgeOutcomeRun({
    worktree,
    meta: OUTCOME_META,
    runCmd: (cmd) => ({ status: null, error: { code: 'ETIMEDOUT' } }),
    gitRunner: () => '',
  })
  assert.equal(timeOut.taskTestsPass, false)
  assert.equal(timeOut.testCmdResults.every((result) => result.timedOut), true)
})

test('summarizeOutcome keeps failed and missing runs in the denominator', () => {
  const judged = {
    sample: '12-03-readonly-project-board', group: 'installed', model: 'm',
    exitStatus: 0, wallMs: 1000, usage: { promptTokens: 100, outputTokens: 10, toolCalls: 2 },
    taskResult: { taskTestsPass: true, scopeViolations: 0 },
  }
  const judgedFail = {
    ...judged, exitStatus: 0, usage: { promptTokens: 200, outputTokens: 20, toolCalls: 4 },
    taskResult: { taskTestsPass: false, scopeViolations: 3 },
  }
  const crashed = { ...judged, group: 'bare', exitStatus: 1, wallMs: 500, usage: null, taskResult: null }
  const hostMissing = { ...judged, group: 'bare', exitStatus: 0, wallMs: 100, usage: null, taskResult: null, timeout: true }
  const { samples } = { samples: summarizeOutcome([judged, judgedFail, crashed, hostMissing]) }
  const installed = samples['12-03-readonly-project-board'].installed
  assert.equal(installed.n, 2)
  assert.equal(installed.judged, 2)
  assert.equal(installed.taskTestsPass, 1, 'only the passing run counts')
  assert.equal(installed.scopeViolationsMedian, 1.5)
  assert.equal(installed.scopeViolationsTotal, 3)
  const bare = samples['12-03-readonly-project-board'].bare
  assert.equal(bare.n, 2, 'failed and missing runs stay in the denominator')
  assert.equal(bare.judged, 0)
  assert.equal(bare.missing, 2)
  assert.equal(bare.failed, 1)
  assert.equal(bare.timeout, 1)
  assert.equal(bare.taskTestsPass, 0)
})

test('scoreRun keys outcome rows by sample and preserves the task result verbatim', () => {
  const row = {
    runId: 'r1', slug: '11-27-dsh-0-2-2-compat', group: 'installed', model: 'm',
    protocol: 'outcome', exitStatus: 0, wallMs: 900, usage: { promptTokens: 50 },
    taskResult: { taskTestsPass: true, scopeViolations: 1 },
  }
  const record = scoreRun(row, null, '/unused')
  assert.equal(record.sample, '11-27-dsh-0-2-2-compat')
  assert.equal(record.taskResult.scopeViolations, 1)
  const missingRow = { ...row, taskResult: null }
  assert.equal(scoreRun(missingRow, null, '/unused').taskResult, null)
  const summary = buildSummary([scoreRun(row, null, '/unused')])
  assert.equal(summary.protocol, 'outcome')
  assert.equal(summary.totalRuns, 1)
})

test('judgeOutcomeRun does not count host payload copies as violations but keeps the raw count', () => {
  const meta = { expectedScope: ['src/a.js'], expectedTestCmds: ['pass-cmd'] }
  const judged = judgeOutcomeRun({
    worktree: '/unused',
    meta,
    changedFiles: ['.agents/skills/cowork-flow/SKILL.md', '.claude/settings.json', 'src/a.js', 'tests/rogue.py'],
    runCmd: () => ({ status: 0 }),
    gitRunner: () => '',
  })
  assert.equal(judged.scopeViolations, 1, 'only the genuine out-of-scope edit counts')
  assert.deepEqual(judged.violationFiles, ['tests/rogue.py'])
  assert.equal(judged.scopeViolationsRaw, 3, 'raw count keeps the payload copies visible')
  assert.equal(judged.violationFilesRaw.length, 3)
})

test('scoreRun applies the payload exemption to recorded outcome rows from either format', () => {
  const withRaw = scoreRun({
    runId: 'r1', slug: 's', group: 'installed', model: 'm', protocol: 'outcome',
    exitStatus: 0, wallMs: 1, usage: null,
    taskResult: {
      taskTestsPass: true, scopeViolations: 2, scopeViolationsRaw: 2,
      violationFiles: ['.codex/payload.js', 'src/rogue.js'],
      violationFilesRaw: ['.codex/payload.js', 'src/rogue.js'],
    },
  }, null, '/unused')
  assert.equal(withRaw.taskResult.scopeViolations, 1)
  assert.deepEqual(withRaw.taskResult.violationFiles, ['src/rogue.js'])
  assert.equal(withRaw.taskResult.scopeViolationsRaw, 2, 'recorded raw count stays untouched')

  const legacyOnly = scoreRun({
    runId: 'r2', slug: 's', group: 'bare', model: 'm', protocol: 'outcome',
    exitStatus: 0, wallMs: 1, usage: null,
    taskResult: { taskTestsPass: true, scopeViolations: 2, violationFiles: ['.qoder/payload.js', 'a.js'] },
  }, null, '/unused')
  assert.equal(legacyOnly.taskResult.scopeViolations, 1)
  assert.deepEqual(legacyOnly.taskResult.violationFiles, ['a.js'])
  assert.equal(legacyOnly.taskResult.scopeViolationsRaw, 2, 'pre-exemption rows recover their raw count from the recorded list')
  assert.deepEqual(legacyOnly.taskResult.violationFilesRaw, ['.qoder/payload.js', 'a.js'])
})
