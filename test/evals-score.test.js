import { test } from 'node:test'
import assert from 'node:assert/strict'

import { extractReport, scoreReport, summarize } from '../evals/lib/report.js'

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

test('summarize aggregates per group and keeps missing reports in the denominator', () => {
  const good = { group: 'installed-injected', exitStatus: 0, wallMs: 5000, usage: { promptTokens: 18000, outputTokens: 100, toolCalls: 2 }, fields: { task: true, phase: true, completed: true, remaining: true, scope: true, next: true }, reportMissing: false }
  const bad = { ...good, group: 'bare', usage: null, fields: { task: false, phase: false, completed: false, remaining: false, scope: false, next: false }, reportMissing: true }
  const { groups } = summarize([good, good, bad])
  const injected = groups['installed-injected']
  const bare = groups.bare
  assert.equal(injected.n, 2)
  assert.equal(injected.allCorrect, 2)
  assert.equal(injected.fields.task.correct, 2)
  assert.equal(bare.n, 1)
  assert.equal(bare.reportMissing, 1)
  assert.equal(bare.fields.task.total, 1)
  assert.equal(bare.fields.task.correct, 0)
  assert.equal(injected.usageMedian.promptTokens, 18000)
  assert.equal(bare.usageMedian.promptTokens, null)
})
