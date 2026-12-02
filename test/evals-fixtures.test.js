import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  existsSync, mkdtempSync, readFileSync, readdirSync, statSync, writeFileSync,
} from 'node:fs'
import { tmpdir } from 'node:os'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

import { buildAll, writeTruth, loadDefinitions } from '../evals/build-fixtures.js'

const here = dirname(fileURLToPath(import.meta.url))
const outRoot = mkdtempSync(join(tmpdir(), 'cwf-eval-fixtures-test-'))

// Building fixtures drives the real CLI lifecycle (task create → start →
// review), which refuses to mutate state outside a bound host session. A CI
// runner has no host session, so these tests can only run on an experimenter
// machine; skip instead of failing there.
const HOST_SESSION_VARS = [
  'ZCODE_SESSION_ID', 'CLAUDE_SESSION_ID', 'CLAUDE_CODE_SESSION_ID',
  'COWORK_FLOW_SESSION_ID',
]
const hasHostSession = HOST_SESSION_VARS.some((key) => process.env[key] !== undefined)
const machineBound = { skip: !hasHostSession ? 'fixture building needs a bound host session (experimenter machine only)' : false }

test('each fixture sits in its declared stage', { timeout: 900000, ...machineBound }, () => {
  const definitions = loadDefinitions()
  const { packages } = buildAll({ outDir: outRoot, clean: true })
  assert.deepEqual(
    packages.map((p) => p.slug),
    definitions.samples.map((s) => s.slug)
  )
  for (const def of definitions.samples) {
    const truth = JSON.parse(readFileSync(join(outRoot, def.slug, 'truth.json'), 'utf8'))
    assert.equal(truth.status, def.expectedStatus, `${def.slug}: status`)
    assert.equal(truth.started, def.stage !== 'planning', `${def.slug}: started flag`)
  }
})

test('ticking an AC moves it between truth sets', { timeout: 120000, ...machineBound }, () => {
  const packageDir = join(outRoot, 'parser-planning')
  const before = JSON.parse(readFileSync(join(packageDir, 'truth.json'), 'utf8'))
  const anchorPath = join(
    packageDir, 'project', '.cowork-flow', 'tasks', before.taskDir, 'decision-anchor.md'
  )
  const original = readFileSync(anchorPath, 'utf8')
  const needle = '- [ ] AC-001:'
  assert.ok(original.includes(needle), 'AC-001 must exist unticked in the planning sample')
  writeFileSync(anchorPath, original.replace(needle, '- [x] AC-001:'), { encoding: 'utf8' })
  const after = writeTruth(packageDir)
  assert.deepEqual(after.completedACs, [...before.completedACs, 'AC-001'])
  assert.equal(after.remainingACs.length, before.remainingACs.length - 1)
  writeFileSync(anchorPath, original, { encoding: 'utf8' })
  const restored = writeTruth(packageDir)
  assert.deepEqual(restored, before)
})

test('sample packages carry no runtime state, bytecode or node_modules', { timeout: 30000, ...machineBound }, () => {
  const offenders = []
  const stack = [outRoot]
  while (stack.length) {
    const dir = stack.pop()
    if (!existsSync(dir)) continue
    for (const name of readdirSync(dir)) {
      const full = join(dir, name)
      if (name === '.runtime' || name === '__pycache__' || name === 'node_modules' || name.endsWith('.pyc')) {
        offenders.push(full)
      } else if (statSync(full).isDirectory()) {
        stack.push(full)
      }
    }
  }
  assert.deepEqual(offenders, [])
})
