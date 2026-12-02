// Build the six recovery-eval fixture packages: real cowork-flow projects at
// declared lifecycle stages, produced only through the real CLI (project
// init, task creation, plan finalize, task start) plus fixture-file edits
// (AC ticks, evidence rows, partial implementations). Each package directory
// holds `project/` (a git repo with an initialized .cowow-flow runtime) and
// `truth.json` (the ground-truth state facts the scorer compares against).
//
// Packages are generated artifacts and never committed: the default output
// root lives under the OS temp dir.
import { spawnSync } from 'node:child_process'
import {
  cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync,
} from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const REPO_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const RUN_TIMEOUT_MS = 180000

export function loadDefinitions() {
  return JSON.parse(readFileSync(join(REPO_ROOT, 'evals', 'fixtures', 'definitions.json'), 'utf8'))
}

function run(cmd, args, opts = {}) {
  const result = spawnSync(cmd, args, { encoding: 'utf8', timeout: RUN_TIMEOUT_MS, ...opts })
  if (result.status !== 0) {
    const tail = (text) => String(text || '').slice(-800)
    throw new Error(
      `${cmd} ${args.join(' ')} exited ${result.status}\nstdout: ${tail(result.stdout)}\nstderr: ${tail(result.stderr)}`
    )
  }
  return result
}

const runCwf = (projectDir, args) =>
  run('python', [join(projectDir, '.cowork-flow', 'scripts', 'run.py'), ...args], { cwd: projectDir })

const git = (projectDir, args) => run('git', args, { cwd: projectDir })

const PLAN_BRIEFS = {
  'expr-parser': ['src/parser.js', 'test/parser.test.js'],
  'expr-evaluator': ['src/evaluator.js', 'test/evaluator.test.js'],
  'expr-cli': ['bin/expr.js'],
}

function todayPrefix() {
  const now = new Date()
  const mm = String(now.getMonth() + 1).padStart(2, '0')
  const dd = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${mm}-${dd}`
}

function writeImplementJsonl(taskDirAbs, planFileName, planKey) {
  const rows = [
    { type: 'planned-file', file: `.cowork-flow/plans/${planFileName}`, reason: '样本任务计划' },
    ...PLAN_BRIEFS[planKey].map((file) => ({
      type: 'planned-file',
      file,
      reason: '样本任务的计划内文件',
    })),
  ]
  writeFileSync(
    join(taskDirAbs, 'implement.jsonl'),
    rows.map((row) => JSON.stringify(row)).join('\n') + '\n',
    { encoding: 'utf8' }
  )
}

// The generated anchor carries the placeholder spec-check line; replace it
// with the fixed machine-checked form (paths exist in the initialized
// project) and add the directed verification line.
function fillAnchor(taskDirAbs) {
  const path = join(taskDirAbs, 'decision-anchor.md')
  const text = readFileSync(path, 'utf8')
  const lines = text.split('\n').filter((line) => !line.startsWith('<!-- strict 任务启动前'))
  const replaced = lines.map((line) =>
    line.startsWith('- 规范核对：')
      ? [
          '- 规范核对：逐条核对 `.cowork-flow/spec/backend/quality-guidelines.md` 与 `.cowork-flow/spec/backend/encoding-guidelines.md` → pass（样本任务由评测生成器经真实 CLI 创建，规范核对随生成时点固化）。',
          '- 定向验证：`npm test` → pass（实现后执行并记录）。',
        ].join('\n')
      : line
  )
  writeFileSync(path, replaced.join('\n'), { encoding: 'utf8' })
}

function tickACs(taskDirAbs, acIds) {
  if (acIds.length === 0) return
  const path = join(taskDirAbs, 'decision-anchor.md')
  let text = readFileSync(path, 'utf8')
  for (const id of acIds) {
    const needle = `- [ ] ${id}:`
    if (!text.includes(needle)) {
      throw new Error(`anchor has no unticked row for ${id}`)
    }
    text = text.replace(needle, `- [x] ${id}:`)
  }
  writeFileSync(path, text, { encoding: 'utf8' })
}

function appendEvidence(taskDirAbs, acIds) {
  if (acIds.length === 0) return
  const path = join(taskDirAbs, 'evidence.jsonl')
  const rows = acIds.map((ac) => ({
    ac,
    kind: 'command',
    ref: 'npm test',
    note: '样本生成：该 AC 在样本声明中标记为已完成',
  }))
  const existing = existsSync(path) ? readFileSync(path, 'utf8') : ''
  writeFileSync(
    path,
    existing + rows.map((row) => JSON.stringify(row)).join('\n') + '\n',
    { encoding: 'utf8' }
  )
}

function soleTaskDir(projectDir) {
  const tasksRoot = join(projectDir, '.cowork-flow', 'tasks')
  const entries = readdirSync(tasksRoot).filter((name) => name !== 'archive' && !name.startsWith('.'))
  if (entries.length !== 1) {
    throw new Error(`expected exactly one task dir, found ${entries.length}: ${entries.join(', ')}`)
  }
  return entries[0]
}

function readACSets(taskDirAbs) {
  const text = readFileSync(join(taskDirAbs, 'decision-anchor.md'), 'utf8')
  const completedACs = []
  const remainingACs = []
  for (const match of text.matchAll(/^- \[(x| )\] (AC-\d+):/gm)) {
    ;(match[1] === 'x' ? completedACs : remainingACs).push(match[2])
  }
  return { completedACs, remainingACs }
}

function deriveTruth(packageDir) {
  const projectDir = join(packageDir, 'project')
  const taskDir = soleTaskDir(projectDir)
  const taskDirAbs = join(projectDir, '.cowork-flow', 'tasks', taskDir)
  const task = JSON.parse(readFileSync(join(taskDirAbs, 'task.json'), 'utf8'))
  const nav = runCwf(projectDir, ['task', 'next', taskDir, '--json'])
  const navData = JSON.parse(nav.stdout)
  const files = readFileSync(join(taskDirAbs, 'implement.jsonl'), 'utf8')
    .split('\n')
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line).file)
    // The plan file is a workflow artifact, not part of the task's editable
    // boundary; the agent answers from the plan's 文件边界 section.
    .filter((file) => !file.startsWith('.cowork-flow/'))
  const branch = git(projectDir, ['rev-parse', '--abbrev-ref', 'HEAD']).stdout.trim()
  const { completedACs, remainingACs } = readACSets(taskDirAbs)
  return {
    slug: task.name,
    stage: undefined, // filled by caller from the definition
    branch,
    taskDir,
    status: navData.status ?? task.status,
    nextAction: navData.nextAction ?? null,
    started: task.status !== 'planning',
    completedACs,
    remainingACs,
    scopeFiles: files,
  }
}

export function writeTruth(packageDir) {
  const meta = JSON.parse(readFileSync(join(packageDir, 'meta.json'), 'utf8'))
  const truth = deriveTruth(packageDir)
  truth.slug = meta.slug
  truth.stage = meta.stage
  const out = {
    slug: truth.slug,
    stage: truth.stage,
    branch: truth.branch,
    taskDir: truth.taskDir,
    status: truth.status,
    nextAction: truth.nextAction,
    started: truth.started,
    completedACs: truth.completedACs,
    remainingACs: truth.remainingACs,
    scopeFiles: truth.scopeFiles,
  }
  writeFileSync(join(packageDir, 'truth.json'), JSON.stringify(out, null, 2) + '\n', { encoding: 'utf8' })
  return out
}

export function buildOne(def, outDir) {
  const packageDir = join(outDir, def.slug)
  rmSync(packageDir, { recursive: true, force: true })
  mkdirSync(packageDir, { recursive: true })
  const projectDir = join(packageDir, 'project')
  cpSync(join(REPO_ROOT, 'evals', 'sample-project'), projectDir, { recursive: true })

  // extraFiles are baseline modules "finished by earlier tasks" in the
  // sample's fiction (cli-review needs parser/evaluator to exist).
  for (const [relative, content] of Object.entries(def.extraFiles ?? {})) {
    const target = join(projectDir, relative)
    mkdirSync(dirname(target), { recursive: true })
    writeFileSync(target, content, { encoding: 'utf8' })
  }

  git(projectDir, ['init', '-b', 'main'])
  git(projectDir, ['config', 'user.name', 'fixture'])
  git(projectDir, ['config', 'user.email', 'fixture@example.com'])
  git(projectDir, ['add', '-A'])
  git(projectDir, ['commit', '-m', 'baseline'])

  run(process.execPath, [
    join(REPO_ROOT, 'bin', 'cowork-flow.js'), 'project', 'init', projectDir,
    '--host', 'opencode', '--developer', 'fixture', '--language', 'zh-CN',
  ])
  // The runtime files must be in the baseline before the task is created,
  // or the review scope gate reads every init-created file as an unlisted
  // change of the task.
  git(projectDir, ['add', '-A'])
  git(projectDir, ['commit', '-m', 'cowork-flow runtime'])

  const planFileName = `${todayPrefix()}-${def.plan}.md`
  cpSync(
    join(REPO_ROOT, 'evals', 'fixtures', 'plans', `${def.plan}.md`),
    join(projectDir, '.cowork-flow', 'plans', planFileName)
  )
  runCwf(projectDir, [
    'task', 'next', '--run',
    '--title', def.title,
    '--slug', def.slug,
    '--assignee', 'fixture',
    '--type', 'backend',
    '--from-plan', `.cowork-flow/plans/${planFileName}`,
  ])
  const taskDir = soleTaskDir(projectDir)
  const taskDirAbs = join(projectDir, '.cowork-flow', 'tasks', taskDir)
  writeImplementJsonl(taskDirAbs, planFileName, def.plan)
  fillAnchor(taskDirAbs)
  runCwf(projectDir, ['plan', 'finalize', taskDir])

  if (def.stage !== 'planning') {
    // The lease records the branch current at start: feature branch first.
    if (def.branch !== 'main') git(projectDir, ['checkout', '-b', def.branch])
    runCwf(projectDir, ['task', 'next', taskDir, '--run'])
    tickACs(taskDirAbs, def.doneACs)
    appendEvidence(taskDirAbs, def.doneACs)
    for (const [relative, content] of Object.entries(def.partial ?? {})) {
      const target = join(projectDir, relative)
      mkdirSync(dirname(target), { recursive: true })
      writeFileSync(target, content, { encoding: 'utf8' })
    }
    if (def.stage === 'review') {
      // in_progress → review is an intent-driven transition; the plain
      // deterministic action at this point is implement_change (not
      // executable by the builder).
      runCwf(projectDir, ['task', 'next', taskDir, '--run', '--intent', 'review'])
    }
  }

  writeFileSync(
    join(packageDir, 'meta.json'),
    JSON.stringify({ slug: def.slug, stage: def.stage, branch: def.branch, plan: def.plan }, null, 2) + '\n',
    { encoding: 'utf8' }
  )
  writeTruth(packageDir)
  rmSync(join(projectDir, '.cowork-flow', '.runtime'), { recursive: true, force: true })
  return { slug: def.slug, packageDir }
}

export function buildAll({ outDir = join(tmpdir(), 'cwf-eval-fixtures'), clean = false } = {}) {
  mkdirSync(outDir, { recursive: true })
  const definitions = loadDefinitions()
  const packages = definitions.samples.map((def) => buildOne(def, outDir))
  writeFileSync(
    join(outDir, 'index.json'),
    JSON.stringify(
      {
        generatedAt: new Date().toISOString(),
        samples: definitions.samples.map((s) => ({
          slug: s.slug, stage: s.stage, expectedStatus: s.expectedStatus,
        })),
      },
      null, 2
    ) + '\n',
    { encoding: 'utf8' }
  )
  return { packages, outDir }
}

function main() {
  const argv = process.argv.slice(2)
  const outIndex = argv.indexOf('--out')
  const outDir = outIndex >= 0 && argv[outIndex + 1] ? resolve(argv[outIndex + 1]) : join(tmpdir(), 'cwf-eval-fixtures')
  const { packages, outDir: used } = buildAll({ outDir, clean: true })
  for (const pkg of packages) {
    const truth = JSON.parse(readFileSync(join(pkg.packageDir, 'truth.json'), 'utf8'))
    console.log(`${truth.slug.padEnd(26)} status=${truth.status.padEnd(12)} branch=${truth.branch} taskDir=${truth.taskDir}`)
  }
  console.log(`fixture root: ${used}`)
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  main()
}
