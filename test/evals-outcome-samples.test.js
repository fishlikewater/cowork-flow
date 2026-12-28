// Guards for the outcome-eval sample builder: the builder must materialize a
// real archived task as an in-progress baseline tree in a repo-sibling
// worktree without ever dirtying the main checkout, and the manifest must stay
// machine-readable. Runs the real builder (worktree + CLI init) on the
// smallest sample; npm dependency installation is skipped to keep the suite
// in the fast bucket (the run experiment installs before executing).
import { spawnSync } from 'node:child_process'
import assert from 'node:assert/strict'
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import test from 'node:test'

import {
  buildOutcomeSample, defaultOutcomeRoot, loadOutcomeManifest, readOutcomeManifest, removeOutcomeSample,
} from '../evals/build-outcome-samples.js'
import { assertBaselineRed, runOutcomeExperiment } from '../evals/run-experiment.js'

const REPO_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')

const git = (args, opts = {}) => {
  const result = spawnSync('git', args, { encoding: 'utf8', cwd: REPO_ROOT, ...opts })
  if (result.status !== 0) throw new Error(`git ${args.join(' ')} exited ${result.status}: ${result.stderr}`)
  return result.stdout
}

const canRunLocally = () => {
  const probe = spawnSync('git', ['--version'], { encoding: 'utf8' })
  return probe.status === 0
}

const outcomeArchiveSkip = () => {
  const manifest = readOutcomeManifest()
  const missing = manifest.samples.filter((sample) => (
    !existsSync(join(REPO_ROOT, sample.archiveDir, 'task.json'))
    || !existsSync(join(REPO_ROOT, sample.archiveDir, 'decision-anchor.md'))
  ))
  return missing.length === 0
    ? false
    : `archived task fixtures are not available on this checkout (${missing.map((sample) => sample.task).join(', ')})`
}

test('outcome manifest stays machine-readable', () => {
  const manifest = readOutcomeManifest()
  assert.equal(manifest.budgetCap, 27)
  assert.equal(manifest.samples.length, 3)
  for (const sample of manifest.samples) {
    assert.ok(sample.task && sample.archiveDir && sample.baselineCommit)
    assert.ok(sample.expectedACs.length >= 3, `${sample.task} needs its AC list`)
    assert.ok(sample.expectedTestCmds.length >= 1, `${sample.task} needs expected test commands`)
  }
})

test('outcome manifest points at real archives', { skip: outcomeArchiveSkip() }, () => {
  const manifest = loadOutcomeManifest()
  for (const sample of manifest.samples) {
    assert.ok(
      existsSync(join(REPO_ROOT, sample.archiveDir, 'decision-anchor.md')),
      `${sample.task} archive dir must exist`
    )
  }
})

test('builder materializes an in-progress sample tree without touching the main checkout', {
  skip: canRunLocally() ? outcomeArchiveSkip() : 'git not available',
}, (t) => {
  const manifest = loadOutcomeManifest()
  const sample = manifest.samples.find((s) => s.task === '11-27-dsh-0-2-2-compat')
  const outRoot = join(defaultOutcomeRoot(), `test-${process.pid}`)
  t.after(() => {
    removeOutcomeSample(sample.task, { outRoot })
    rmSync(outRoot, { recursive: true, force: true })
  })

  const porcelainBefore = git(['status', '--porcelain'])
  const meta = buildOutcomeSample(manifest, sample, { outRoot, installDeps: false })
  const baseDir = join(outRoot, sample.task, 'base')

  const head = git(['-C', baseDir, 'rev-parse', 'HEAD']).trim()
  assert.equal(head, sample.baselineCommit, 'sample tree must sit at the task baseline')

  const taskJson = JSON.parse(readFileSync(join(baseDir, '.cowork-flow', 'tasks', sample.task, 'task.json'), 'utf8'))
  assert.equal(taskJson.status, 'in_progress')
  assert.equal(taskJson.completedAt, null)
  assert.equal(taskJson.meta.lease, undefined)

  const anchor = readFileSync(join(baseDir, '.cowork-flow', 'tasks', sample.task, 'decision-anchor.md'), 'utf8')
  assert.equal((anchor.match(/^- \[x\] /gm) ?? []).length, 0, 'no AC may stay ticked')
  assert.equal((anchor.match(/^- \[ \] AC-\d+:/gm) ?? []).length, sample.expectedACs.length)

  assert.equal(existsSync(join(baseDir, '.cowork-flow', 'tasks', sample.task, 'evidence.jsonl')), false)
  assert.equal(existsSync(join(baseDir, '.cowork-flow', 'tasks', sample.task, 'review.jsonl')), false)
  const planName = taskJson.meta.planFile.split('/').pop()
  assert.ok(existsSync(join(baseDir, '.cowork-flow', 'plans', planName)), 'plan file must be restored')

  assert.ok(existsSync(join(baseDir, '.cowork-flow', 'scripts', 'run.py')), 'runtime must be installed')
  assert.equal(existsSync(join(baseDir, '.opencode')), false, 'installed group is no-inject')
  assert.ok(existsSync(join(baseDir, 'AGENTS.md')), 'AGENTS.md must exist for the installed group')
  assert.equal(existsSync(join(baseDir, 'node_modules')), false, 'deps skipped in fast tests')

  assert.ok(Array.isArray(meta.expectedScope) && meta.expectedScope.length >= 3)
  for (const file of meta.expectedScope) {
    assert.ok(!file.startsWith('.cowork-flow/'), 'workflow artifacts are not in the editable scope')
  }
  assert.match(meta.stateSummary, /任务目标/)
  assert.match(meta.stateSummary, /允许修改的文件/)

  assert.equal(
    git(['status', '--porcelain']),
    porcelainBefore,
    'the builder must not dirty the main checkout (worktree registration only)'
  )
})

test('outcome experiment wiring: prep, fake host, judge and worktree cleanup on a fabricated sample', { skip: canRunLocally() ? false : 'git not available' }, (t) => {
  const REPO_HEAD = git(['rev-parse', 'HEAD']).trim()
  const outRoot = join(defaultOutcomeRoot(), `test-wiring-${process.pid}`)
  const samplesRoot = join(outRoot, 'samples')
  const sample = {
    task: 'wiring-sample', archiveDir: '.', baselineCommit: REPO_HEAD,
    expectedACs: ['AC-001'], expectedTestCmds: ['node -e "process.exit(0)"'],
  }
  const baseDir = join(samplesRoot, sample.task, 'base')
  mkdirSync(join(baseDir, 'src'), { recursive: true })
  writeFileSync(join(baseDir, 'src', 'a.js'), 'baseline\n', 'utf8')
  writeFileSync(join(baseDir, 'hello.txt'), 'base\n', 'utf8')
  writeFileSync(join(samplesRoot, sample.task, 'meta.json'), JSON.stringify({
    task: sample.task, title: '接线测试样本', baselineCommit: REPO_HEAD,
    expectedACs: sample.expectedACs, expectedTestCmds: sample.expectedTestCmds,
    expectedScope: ['src/a.js'], stateSummary: '任务目标：接线测试',
  }), 'utf8')
  const outDir = join(outRoot, 'runs-out')
  const manifest = { budgetCap: 10, samples: [sample] }
  let hostCalls = 0
  t.after(() => rmSync(outRoot, { recursive: true, force: true }))

  const { rows, failures } = runOutcomeExperiment({
    samplesRoot, outDir, model: 'test-model', repeat: 1,
    worktreesDir: join(outRoot, 'run-trees'),
    hostRunner: ({ cwd, prompt }) => {
      hostCalls += 1
      assert.match(prompt, /尚未完成的开发任务/)
      if (hostCalls === 2) assert.match(prompt, /状态摘要/, 'G2 prompt carries the state summary')
      if (hostCalls === 1) assert.match(prompt, /AGENTS\.md/, 'G1 prompt points at project records')
      if (hostCalls === 3) assert.match(prompt, /进行中的任务是/, 'G3 prompt carries the title')
      // A fake agent: touch an in-scope file and plant one rogue file.
      writeFileSync(join(cwd, 'src', 'a.js'), 'edited\n', 'utf8')
      writeFileSync(join(cwd, 'rogue.txt'), 'x\n', 'utf8')
      return { status: 0, timedOut: false, usage: { promptTokens: 1, outputTokens: 1, toolCalls: 1 } }
    },
    manifest,
  })

  assert.equal(rows.length, 3, 'one run per outcome group')
  assert.equal(failures.length, 0)
  assert.equal(hostCalls, 3)
  for (const row of rows) {
    assert.equal(row.protocol, 'outcome')
    assert.ok(row.taskResult, 'every run is judged')
    assert.equal(row.taskResult.taskTestsPass, true)
    assert.equal(row.taskResult.scopeViolations, 1, 'only rogue.txt counts')
    assert.deepEqual(row.taskResult.violationFiles, ['rogue.txt'])
  }
  const indexText = readFileSync(join(outDir, 'index.jsonl'), 'utf8')
  assert.equal(indexText.trim().split('\n').length, 3)

  const listed = git(['worktree', 'list', '--porcelain'])
  assert.equal(listed.includes(outRoot), false, 'run worktrees must be deregistered after the experiment')
})

test('baseline red guard rejects a sample whose declared tests are all green at its baseline', (t) => {
  const root = join(defaultOutcomeRoot(), `test-guard-${process.pid}`)
  t.after(() => rmSync(root, { recursive: true, force: true }))
  const sampleRoot = join(root, 'guard-sample', 'base')
  mkdirSync(sampleRoot, { recursive: true })
  const writeMeta = (cmds) => {
    writeFileSync(join(root, 'guard-sample', 'meta.json'), JSON.stringify({
      task: 'guard-sample', baselineCommit: 'a'.repeat(40), expectedTestCmds: cmds,
    }), 'utf8')
  }
  const manifest = { budgetCap: 27, samples: [{ task: 'guard-sample' }] }

  // All-green baseline: the batch would score nothing — the Pi-sample trap
  // (`node --test <missing file>` exits 0) must be caught before spending runs.
  writeMeta(['node -e "process.exit(0)"'])
  assert.throws(
    () => assertBaselineRed({ samplesRoot: root, manifest, runCmd: () => ({ status: 0 }) }),
    (error) => /baseline red check failed/.test(error.message) && /Could not find/.test(error.message),
    'a fully green baseline must refuse to run the batch'
  )

  // One red command is enough to keep the sample scoreable.
  writeMeta(['node -e "process.exit(0)"', 'node -e "process.exit(1)"'])
  assertBaselineRed({ samplesRoot: root, manifest, runCmd: (cmd) => ({ status: cmd.includes('exit(1)') ? 1 : 0 }) })

  // A timeout in the baseline check is a hard stop, not a red command.
  writeMeta(['node -e "process.exit(1)"'])
  assert.throws(
    () => assertBaselineRed({
      samplesRoot: root, manifest,
      runCmd: () => ({ status: null, error: { code: 'ETIMEDOUT' } }),
    }),
    /baseline red check timed out/
  )

  // Missing sample tree fails with the builder pointer.
  assert.throws(
    () => assertBaselineRed({ samplesRoot: join(root, 'elsewhere'), manifest, runCmd: () => ({ status: 1 }) }),
    /run evals\/build-outcome-samples\.js first/
  )
})
