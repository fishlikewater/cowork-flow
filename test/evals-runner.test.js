import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync,
} from 'node:fs'
import { tmpdir } from 'node:os'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

import { prepareGroup, assertGroup, groupOrder } from '../evals/lib/groups.js'
import { runHost } from '../evals/lib/host.js'
import { runExperiment } from '../evals/run-experiment.js'

const here = dirname(fileURLToPath(import.meta.url))
const root = mkdtempSync(join(tmpdir(), 'cwf-eval-runner-test-'))

// A minimal package shaped like a build-fixtures output, without running the
// real CLI: enough for group preparation and runner-loop tests.
function syntheticPackage(slug, outDir) {
  const packageDir = join(outDir, slug)
  const project = join(packageDir, 'project')
  mkdirSync(join(project, '.cowork-flow', 'tasks', 'x'), { recursive: true })
  writeFileSync(
    join(project, '.cowork-flow', 'tasks', 'x', 'task.json'),
    '{"status":"in_progress"}',
    { encoding: 'utf8' }
  )
  mkdirSync(join(project, '.opencode', 'plugins'), { recursive: true })
  writeFileSync(join(project, '.opencode', 'plugins', 'cowork-flow.js'), '// plugin\n', { encoding: 'utf8' })
  writeFileSync(join(project, 'AGENTS.md'), '# 项目\n\n由 cowork-flow 管理。\n', { encoding: 'utf8' })
  writeFileSync(join(packageDir, 'truth.json'), JSON.stringify({ slug }), { encoding: 'utf8' })
  return packageDir
}

test('groups differ only in cowork-flow files', () => {
  const pkg = syntheticPackage('sample', join(root, 'pkg'))
  const trees = {}
  for (const group of groupOrder()) {
    const wt = prepareGroup(pkg, group, join(root, 'groups', 'sample'))
    const check = assertGroup(wt, group)
    assert.equal(check.ok, true, `${group} must satisfy its own declaration`)
    trees[group] = wt
  }
  assert.ok(existsSync(join(trees['installed-injected'], '.opencode')))
  assert.ok(existsSync(join(trees['installed-noinject'], '.cowork-flow')))
  assert.ok(!existsSync(join(trees['installed-noinject'], '.opencode')))
  assert.ok(!existsSync(join(trees.bare, '.cowork-flow')))
  assert.ok(!existsSync(join(trees.bare, '.opencode')))
  assert.ok(!existsSync(join(trees.bare, 'AGENTS.md')))
  assert.ok(
    readFileSync(join(trees['installed-injected'], 'AGENTS.md'), 'utf8').includes('cowork-flow')
  )
})

test('host runs under an isolated config home', { timeout: 60000 }, () => {
  const fakeOut = join(root, 'fake-out.json')
  process.env.CWF_FAKE_OUT = fakeOut
  process.env.CWF_FAKE_EVENTS = join(here, 'fixtures', 'opencode-events', 'with-plugin.jsonl')
  process.env.ZCODE_SESSION_ID = 'zcode_sess_leak-probe'
  try {
    const result = runHost({
      cwd: root,
      xdgRoot: join(root, 'xdg', 't1'),
      model: 'test/model',
      prompt: 'PING 只回复 OK',
      binPath: process.execPath,
      runId: 't1',
      runsDir: join(root, 'runs'),
      argsBuilder: (model, prompt) => [
        join(here, 'fixtures', 'fake-host', 'opencode-fake.js'),
        'run', '--format', 'json', '--model', model, prompt,
      ],
    })
    assert.equal(result.status, 0)
    const dump = JSON.parse(readFileSync(fakeOut, 'utf8'))
    assert.equal(dump.prompt, 'PING 只回复 OK')
    assert.equal(dump.modelArg, 'test/model')
    assert.equal(dump.formatArg, 'json')
    assert.deepEqual(dump.identityLeak, [])
    assert.equal(dump.configSeen, true, 'isolated config must exist during the run')
    const canned = readFileSync(join(here, 'fixtures', 'opencode-events', 'with-plugin.jsonl'), 'utf8')
    assert.equal(readFileSync(result.eventsPath, 'utf8'), canned)
    assert.ok(result.usage && result.usage.steps >= 1)
    assert.ok(!existsSync(result.cfgPath), 'isolated config (carries the apiKey) must be deleted after the run')
  } finally {
    delete process.env.CWF_FAKE_OUT
    delete process.env.CWF_FAKE_EVENTS
    delete process.env.ZCODE_SESSION_ID
  }
})

test('a failed run is recorded and does not abort the loop', { timeout: 60000 }, () => {
  const fixturesDir = join(root, 'fixtures')
  syntheticPackage('sample-a', fixturesDir)
  syntheticPackage('sample-b', fixturesDir)
  writeFileSync(
    join(fixturesDir, 'index.json'),
    JSON.stringify({ samples: [{ slug: 'sample-a' }, { slug: 'sample-b' }] }),
    { encoding: 'utf8' }
  )
  const fakeRunner = ({ runId }) => {
    const slug = runId.split('--')[0]
    const ok = slug !== 'sample-b'
    return {
      status: ok ? 0 : 1,
      usage: ok ? { steps: 1, toolCalls: 0 } : null,
      eventsPath: join(root, 'runs', runId, 'events.jsonl'),
      stderrPath: join(root, 'runs', runId, 'stderr.txt'),
    }
  }
  const { rows, failures } = runExperiment({
    fixturesDir,
    outDir: join(root, 'exp'),
    model: 'test/model',
    repeat: 1,
    hostRunner: fakeRunner,
  })
  assert.equal(rows.length, 6)
  assert.equal(failures.length, 3)
  const indexText = readFileSync(join(root, 'exp', 'index.jsonl'), 'utf8')
  assert.equal(indexText.trim().split('\n').length, 6)
  assert.ok(existsSync(join(root, 'exp', 'worktrees', 'sample-a', 'installed-injected', '.cowork-flow', 'tasks')))
  assert.ok(!existsSync(join(root, 'exp', 'worktrees', 'sample-a', 'bare', '.cowork-flow')))
})
