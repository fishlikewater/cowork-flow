import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

import { parseUsage } from '../evals/lib/usage.js'

// Recorded OpenCode 1.1.53 `run --format json` streams (real probe runs,
// 2026-12-01). Expected totals were hand-counted independently of the
// implementation; see the numbers below.
const fixture = (name) =>
  readFileSync(
    join(dirname(fileURLToPath(import.meta.url)), 'fixtures', 'opencode-events', name),
    'utf8'
  )

test('parseUsage reads tokens and tool calls from a recorded stream', () => {
  const withPlugin = parseUsage(fixture('with-plugin.jsonl'))
  assert.deepEqual(
    { steps: withPlugin.steps, toolCalls: withPlugin.toolCalls },
    { steps: 1, toolCalls: 0 }
  )
  assert.equal(withPlugin.inputTokens, 4396)
  assert.equal(withPlugin.outputTokens, 3)
  assert.equal(withPlugin.reasoningTokens, 0)
  assert.equal(withPlugin.cacheReadTokens, 13440)
  assert.equal(withPlugin.cacheWriteTokens, 0)
  assert.equal(withPlugin.promptTokens, 17836)
  assert.ok(Math.abs(withPlugin.cost - 0.00070152) < 1e-9)

  const withoutPlugin = parseUsage(fixture('without-plugin.jsonl'))
  assert.equal(withoutPlugin.steps, 1)
  assert.equal(withoutPlugin.toolCalls, 0)
  assert.equal(withoutPlugin.inputTokens, 8513)
  assert.equal(withoutPlugin.outputTokens, 2)
  assert.equal(withoutPlugin.cacheReadTokens, 8192)
  assert.equal(withoutPlugin.promptTokens, 16705)
  assert.ok(Math.abs(withoutPlugin.cost - 0.001302726) < 1e-9)
})

test('parseUsage sums tokens across steps and counts tool_use events', () => {
  const run = parseUsage(fixture('tool-run.jsonl'))
  assert.equal(run.steps, 2)
  assert.equal(run.toolCalls, 1)
  assert.equal(run.inputTokens, 33768)
  assert.equal(run.outputTokens, 112)
  assert.equal(run.reasoningTokens, 51)
  assert.equal(run.cacheReadTokens, 2048)
  assert.equal(run.cacheWriteTokens, 0)
  assert.equal(run.promptTokens, 35816)
  assert.ok(Math.abs(run.cost - 0.005169144) < 1e-9)
})

test('parseUsage rejects a stream without usage', () => {
  const text = [
    JSON.stringify({ type: 'step_start', part: { type: 'step-start' } }),
    JSON.stringify({ type: 'text', part: { type: 'text', text: 'OK' } }),
    '',
  ].join('\n')
  assert.throws(() => parseUsage(text), /step_finish/)
})
