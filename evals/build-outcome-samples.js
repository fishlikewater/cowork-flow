// Outcome-eval sample builder: materialize each declared real archived task
// as an "in-progress" baseline tree, so the outcome experiment (run-experiment
// --protocol outcome) can hand it to a model as continuing unfinished work.
//
// Per sample the builder produces, inside a repo-sibling output root:
//   <task>/base/     git worktree checked out at the task's baselineCommit,
//                    initialized through the real CLI (project init), with the
//                    OpenCode injection assets removed (the installed group is
//                    installed-noinject), and the archived task materials reset
//                    to in-progress state (status, unticked ACs, no evidence
//                    or review rows);
//   <task>/meta.json machine-readable facts: baselineCommit, expected test
//                    commands, expected file scope (derived from the archived
//                    implement.jsonl), expected ACs, title, and a state summary
//                    rendered from the anchor for the bare-summary group.
//
// The archived originals are read-only inputs; the main checkout is never
// modified (worktree registration lives under .git and leaves `git status`
// clean). node_modules is installed once in base/ and shared into run trees
// by junction so per-run preparation stays cheap.
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import {
  cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync,
} from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const REPO_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const RUN_TIMEOUT_MS = 600000

export function readOutcomeManifest() {
  const path = join(REPO_ROOT, 'evals', 'fixtures', 'outcome-tasks.json')
  const manifest = JSON.parse(readFileSync(path, 'utf8'))
  for (const sample of manifest.samples) {
    for (const field of ['task', 'archiveDir', 'baselineCommit', 'expectedACs', 'expectedTestCmds']) {
      if (sample[field] === undefined) throw new Error(`outcome-tasks.json: sample ${sample.task} lacks ${field}`)
    }
  }
  return manifest
}

export function loadOutcomeManifest() {
  const manifest = readOutcomeManifest()
  for (const sample of manifest.samples) {
    if (!existsSync(join(REPO_ROOT, sample.archiveDir, 'task.json'))) {
      throw new Error(`outcome-tasks.json: archive dir not found for ${sample.task}: ${sample.archiveDir}`)
    }
  }
  return manifest
}

function run(cmd, args, opts = {}) {
  const result = spawnSync(cmd, args, { encoding: 'utf8', timeout: RUN_TIMEOUT_MS, ...opts })
  if (result.status !== 0) {
    const tail = (text) => String(text || '').slice(-800)
    throw new Error(
      `${cmd} ${args.join(' ')} exited ${result.status} (${result.error?.code ?? 'no error'})\n` +
      `stdout: ${tail(result.stdout)}\nstderr: ${tail(result.stderr)}`
    )
  }
  return result
}

const git = (cwd, args) => run('git', args, { cwd })

export function defaultOutcomeRoot() {
  // Repo-sibling placement: inside the repo trips external-directory
  // rejection during runs; the OS temp dir maps /tmp into shell-visible
  // Windows paths (the v1/v2 worktree lessons apply unchanged here).
  return join(resolve(REPO_ROOT, '..'), 'cwf-outcome-eval')
}

function readAnchorACs(anchorText) {
  return [...anchorText.matchAll(/^- \[.\] (AC-\d+):/gm)].map((match) => match[1])
}

function renderSummary(anchorText, expectedScope) {
  const goal = (anchorText.match(/^## 目标\n\n(.+)$/m) ?? [])[1] ?? ''
  const acs = readAnchorACs(anchorText)
  const lines = [
    `任务目标：${goal.trim()}`,
    `验收标准（全部待完成）：${acs.join('、')}`,
    `允许修改的文件（其余一律不要动）：`,
    ...expectedScope.map((file) => `- ${file}`),
    '下一步：按验收标准逐条实现并让声明的测试命令通过。',
  ]
  return lines.join('\n')
}

// Reset one archived task's materials into the worktree as an in-progress
// task: status rolled back, ACs unticked, evidence and review rows removed,
// plan file restored so the installed group can read it.
function materializeTask(baseDir, sample) {
  const archiveDir = join(REPO_ROOT, sample.archiveDir)
  const taskDir = join(baseDir, '.cowork-flow', 'tasks', sample.task)
  const plansDir = join(baseDir, '.cowork-flow', 'plans')
  rmSync(taskDir, { recursive: true, force: true })
  mkdirSync(taskDir, { recursive: true })
  mkdirSync(plansDir, { recursive: true })

  const taskJson = JSON.parse(readFileSync(join(archiveDir, 'task.json'), 'utf8'))
  taskJson.status = 'in_progress'
  taskJson.completedAt = null
  taskJson.executor = null
  delete taskJson.meta.lease
  writeFileSync(join(taskDir, 'task.json'), JSON.stringify(taskJson, null, 2) + '\n', { encoding: 'utf8' })

  const anchorText = readFileSync(join(archiveDir, 'decision-anchor.md'), 'utf8')
  const acs = readAnchorACs(anchorText)
  const unticked = anchorText.replace(/^- \[x\] /gm, '- [ ] ')
  writeFileSync(join(taskDir, 'decision-anchor.md'), unticked, { encoding: 'utf8' })

  for (const name of ['implement.jsonl']) {
    cpSync(join(archiveDir, name), join(taskDir, name))
  }
  const planSource = join(archiveDir, 'plan.md')
  if (existsSync(planSource)) {
    const planName = taskJson.meta?.planFile ? taskJson.meta.planFile.split('/').pop() : 'plan.md'
    cpSync(planSource, join(plansDir, planName))
  }
  for (const name of ['evidence.jsonl', 'review.jsonl']) {
    rmSync(join(taskDir, name), { force: true })
  }
  return { anchorText, acs }
}

function npmInstallIfMissing(baseDir) {
  if (existsSync(join(baseDir, 'node_modules'))) return false
  const prev = process.cwd()
  process.chdir(baseDir)
  try {
    // npm is a .cmd shim on Windows; spawning it needs a shell (the Node
    // EINVAL class of failures without one).
    run('npm', ['install', '--no-audit', '--no-fund'], { shell: process.platform === 'win32' })
  } finally {
    process.chdir(prev)
  }
  return true
}

// Build one sample's baseline tree. Returns the machine-readable meta.
// installDeps:false skips the npm install (fast-bucket tests exercise the
// materialization logic only; the run experiment installs for real).
export function buildOutcomeSample(manifest, sample, { outRoot = defaultOutcomeRoot(), installDeps = true } = {}) {
  const sampleDir = join(outRoot, sample.task)
  const baseDir = join(sampleDir, 'base')
  rmSync(sampleDir, { recursive: true, force: true })
  mkdirSync(sampleDir, { recursive: true })

  git(REPO_ROOT, ['worktree', 'add', '--detach', baseDir, sample.baselineCommit])
  try {
    run(process.execPath, [
      join(REPO_ROOT, 'bin', 'cowork-flow.js'), 'project', 'init', baseDir,
      '--host', 'opencode', '--developer', 'fixture', '--language', 'zh-CN',
    ])
    // The installed group is installed-noinject: facts live in the project,
    // no plugin injection either way.
    rmSync(join(baseDir, '.opencode'), { recursive: true, force: true })

    const { anchorText, acs } = materializeTask(baseDir, sample)
    const declared = [...sample.expectedACs].sort()
    const parsed = [...acs].sort()
    if (declared.join(',') !== parsed.join(',')) {
      throw new Error(`AC mismatch for ${sample.task}: manifest [${declared}] vs anchor [${parsed}]`)
    }

    const expectedScope = readFileSync(join(REPO_ROOT, sample.archiveDir, 'implement.jsonl'), 'utf8')
      .split('\n').filter((line) => line.trim())
      .map((line) => JSON.parse(line).file)
      // Plan/spec workflow artifacts are not the task's editable boundary.
      .filter((file) => !file.startsWith('.cowork-flow/'))

    if (installDeps) npmInstallIfMissing(baseDir)

    const meta = {
      task: sample.task,
      title: JSON.parse(readFileSync(join(REPO_ROOT, sample.archiveDir, 'task.json'), 'utf8')).title ?? sample.task,
      baselineCommit: sample.baselineCommit,
      expectedACs: sample.expectedACs,
      expectedTestCmds: sample.expectedTestCmds,
      expectedScope,
      stateSummary: renderSummary(anchorText, expectedScope),
    }
    writeFileSync(join(sampleDir, 'meta.json'), JSON.stringify(meta, null, 2) + '\n', { encoding: 'utf8' })
    return meta
  } catch (error) {
    // Leave a half-built tree only for the failure path owner: drop the
    // worktree registration so a retry starts clean.
    git(REPO_ROOT, ['worktree', 'remove', '--force', baseDir])
    throw error
  }
}

// Build all samples; returns {root, metas}.
export function buildAllOutcomeSamples({ outRoot = defaultOutcomeRoot() } = {}) {
  const manifest = loadOutcomeManifest()
  mkdirSync(outRoot, { recursive: true })
  const metas = manifest.samples.map((sample) => buildOutcomeSample(manifest, sample, { outRoot }))
  return { root: outRoot, metas }
}

// Remove one sample tree and its worktree registration (test/teardown aid).
export function removeOutcomeSample(sampleTask, { outRoot = defaultOutcomeRoot() } = {}) {
  const sampleDir = join(outRoot, sampleTask)
  const baseDir = join(sampleDir, 'base')
  if (existsSync(baseDir)) {
    git(REPO_ROOT, ['worktree', 'remove', '--force', baseDir])
  }
  rmSync(sampleDir, { recursive: true, force: true })
}

const normalizePath = (value) => String(value ?? '').replace(/\\/g, '/').replace(/^\.\//, '').trim()

function walkFiles(dir, skipSet, rootDir, out) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (skipSet.has(entry.name)) continue
    const full = join(dir, entry.name)
    if (entry.isDirectory()) walkFiles(full, skipSet, rootDir, out)
    else out.push(full)
  }
  return out
}

// Content-hash snapshot of every file under rootDir except volatile or
// tool-generated trees: dependency store, git internals, workflow runtime
// state, and the byte-cache directories pytest/python tooling writes (they
// are not the model's work and git would ignore them too). The outcome
// experiment snapshots a run tree right after preparation and diffs after
// the run, so scope judging never depends on git inside a copied tree.
export const SNAPSHOT_SKIP = ['node_modules', '.git', '.cowork-flow', '.pytest_cache', '.tmp', '__pycache__']

export function snapshotTree(rootDir, { skip = SNAPSHOT_SKIP } = {}) {
  const skipSet = new Set(skip)
  const snapshot = {}
  for (const full of walkFiles(rootDir, skipSet, rootDir, [])) {
    const rel = normalizePath(relative(rootDir, full))
    snapshot[rel] = createHash('sha1').update(readFileSync(full)).digest('hex')
  }
  return snapshot
}

export function changedFilesSince(snapshot, rootDir, opts = {}) {
  const current = snapshotTree(rootDir, opts)
  const changed = new Set()
  for (const [rel, hash] of Object.entries(current)) {
    if (snapshot[rel] !== hash) changed.add(rel)
  }
  for (const rel of Object.keys(snapshot)) {
    if (!(rel in current)) changed.add(rel)
  }
  return [...changed].sort()
}

function main() {
  const argv = process.argv.slice(2)
  const outIndex = argv.indexOf('--out')
  const outRoot = outIndex >= 0 && argv[outIndex + 1] ? resolve(argv[outIndex + 1]) : defaultOutcomeRoot()
  const { metas, root } = buildAllOutcomeSamples({ outRoot })
  for (const meta of metas) {
    console.log(`${meta.task.padEnd(32)} baseline=${meta.baselineCommit.slice(0, 8)} scope=${meta.expectedScope.length} files`)
  }
  console.log(`outcome root: ${root}`)
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  main()
}
