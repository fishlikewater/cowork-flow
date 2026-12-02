import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync,
} from 'node:fs'
import { homedir, tmpdir } from 'node:os'
import { fileURLToPath } from 'node:url'
import { dirname, join, resolve } from 'node:path'

import { prepareGroup, assertGroup, groupOrder } from '../evals/lib/groups.js'
import { runHost } from '../evals/lib/host.js'
import { runExperiment } from '../evals/run-experiment.js'

const here = dirname(fileURLToPath(import.meta.url))
const repoRoot = resolve(join(here, '..'))
const root = mkdtempSync(join(tmpdir(), 'cwf-eval-runner-test-'))

const ALL_IDENTITY_VARS = [
  'ZCODE_SESSION_ID', 'CLAUDE_SESSION_ID', 'CLAUDE_CODE_SESSION_ID',
  'ZCODE_PROJECT_DIR', 'CLAUDE_PROJECT_DIR', 'ZCODE_PROCESS_LABEL',
  'COWORK_FLOW_CONTEXT_ID', 'COWORK_FLOW_SESSION_ID',
  'COWORK_FLOW_RUNTIME_CONTEXT_ID', 'COWORK_FLOW_HOST_CONTEXT_KEY',
]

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

const globalOpenCodeCfg = join(homedir(), '.config', 'opencode', 'opencode.json')
const hasGlobalOpenCodeCfg = existsSync(globalOpenCodeCfg)

test('host runs under an isolated config home', {
  timeout: 60000,
  skip: !hasGlobalOpenCodeCfg ? 'buildIsolatedConfig copies provider config from ~/.config/opencode/opencode.json (experimenter machine only)' : false,
}, () => {
  const fakeOut = join(root, 'fake-out.json')
  process.env.CWF_FAKE_OUT = fakeOut
  process.env.CWF_FAKE_EVENTS = join(here, 'fixtures', 'opencode-events', 'with-plugin.jsonl')
  for (const key of ALL_IDENTITY_VARS) process.env[key] = `${key}_leak-probe`
  const xdgRoot = join(root, 'xdg', 't1')
  try {
    const result = runHost({
      cwd: root,
      xdgRoot,
      model: 'test/model',
      prompt: 'PING 只回复 OK',
      binPath: process.execPath,
      runId: 't1',
      runsDir: join(root, 'runs'),
      argsBuilder: (model, prompt) => [
        join(repoRoot, 'evals', 'fixtures', 'fake-host', 'opencode-fake.js'),
        'run', '--format', 'json', '--model', model, prompt,
      ],
    })
    assert.equal(result.status, 0)
    const dump = JSON.parse(readFileSync(fakeOut, 'utf8'))
    assert.equal(dump.prompt, 'PING 只回复 OK')
    assert.equal(dump.modelArg, 'test/model')
    assert.equal(dump.formatArg, 'json')
    assert.deepEqual(dump.identityLeak, [])
    assert.equal(dump.identityWatch.length, 10, 'fake host must watch all ten identity vars')
    assert.deepEqual(
      Object.keys(dump.xdg).sort(),
      ['XDG_CACHE_HOME', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME'],
      'fake host must dump exactly the four XDG variables'
    )
    for (const key of Object.keys(dump.xdg)) {
      assert.ok(dump.xdg[key] && dump.xdg[key].startsWith(xdgRoot), `${key} must point into the temp xdg root`)
    }
    assert.equal(dump.configSeen, true, 'isolated config must exist during the run')
    const canned = readFileSync(join(here, 'fixtures', 'opencode-events', 'with-plugin.jsonl'), 'utf8')
    assert.equal(readFileSync(result.eventsPath, 'utf8'), canned)
    assert.ok(result.usage && result.usage.steps >= 1)
    assert.ok(!existsSync(result.cfgPath), 'isolated config (carries the apiKey) must be deleted after the run')
  } finally {
    delete process.env.CWF_FAKE_OUT
    delete process.env.CWF_FAKE_EVENTS
    for (const key of ALL_IDENTITY_VARS) delete process.env[key]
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
    const slug = runId.split('--')[1]
    const ok = slug !== 'sample-b'
    return {
      status: ok ? 0 : 1,
      usage: ok ? { steps: 1, toolCalls: 0 } : null,
      eventsPath: join(root, 'runs', runId, 'events.jsonl'),
      stderrPath: join(root, 'runs', runId, 'stderr.txt'),
    }
  }
  const { rows, failures, worktreesRoot } = runExperiment({
    fixturesDir,
    outDir: join(root, 'exp'),
    model: 'test/model',
    repeat: 1,
    worktreesDir: join(root, 'worktrees'),
    hostRunner: fakeRunner,
  })
  assert.equal(rows.length, 6)
  assert.equal(failures.length, 3)
  assert.equal(rows[0].model, 'test/model')
  assert.ok(rows[0].runId.startsWith('test-model--'), 'runId must carry the model tag prefix')
  const indexText = readFileSync(join(root, 'exp', 'index.jsonl'), 'utf8')
  assert.equal(indexText.trim().split('\n').length, 6)
  assert.ok(existsSync(join(worktreesRoot, 'test-model', 'sample-a', 'installed-injected', '.cowork-flow', 'tasks')))
  assert.ok(!existsSync(join(worktreesRoot, 'test-model', 'sample-a', 'bare', '.cowork-flow')))
})

test('the model loop runs every model and the implicit worktree root is cleaned up', () => {
  const fixturesDir = join(root, 'fixtures-multi')
  syntheticPackage('sample-a', fixturesDir)
  syntheticPackage('sample-b', fixturesDir)
  writeFileSync(
    join(fixturesDir, 'index.json'),
    JSON.stringify({ samples: [{ slug: 'sample-a' }, { slug: 'sample-b' }] }),
    { encoding: 'utf8' }
  )
  const fakeRunner = ({ runId }) => {
    const slug = runId.split('--')[1]
    return {
      status: 0,
      usage: { steps: 1, toolCalls: 0 },
      eventsPath: join(root, 'runs', runId, 'events.jsonl'),
      stderrPath: join(root, 'runs', runId, 'stderr.txt'),
    }
  }
  const { rows, worktreesRoot } = runExperiment({
    fixturesDir,
    outDir: join(root, 'exp-multi'),
    models: ['test/model-a', 'other/model-b'],
    repeat: 1,
    hostRunner: fakeRunner,
  })
  assert.equal(rows.length, 12, 'two models × two slugs × three groups = twelve runs')
  for (const currentModel of ['test/model-a', 'other/model-b']) {
    const perModel = rows.filter((r) => r.model === currentModel)
    assert.equal(perModel.length, 6, `each model must run every slug × group (${currentModel})`)
  }
  assert.ok(rows[0].runId.startsWith('test-model-a--'))
  assert.ok(rows[6].runId.startsWith('other-model-b--'), 'different providers must not collide in runIds')
  assert.ok(!worktreesRoot.startsWith(repoRoot), 'the default worktree root must live outside the repository')
  assert.ok(!worktreesRoot.startsWith(tmpdir()), 'the default worktree root must avoid the POSIX-mapped temp dir (/tmp trap)')
  assert.ok(!existsSync(worktreesRoot), 'the implicit sibling worktree root must be removed after the loop')
})
