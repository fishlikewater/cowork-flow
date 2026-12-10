// Build the experiment runs: for every fixture sample × group × repeat,
// prepare the group's working tree, launch the host under isolation, and
// append one manifest row per run to <out>/index.jsonl.
//
// Two protocols share this entry point:
// - injection (default, v1/v2): recovery-eval fixture packages, groups differ
//   in cowork-flow/plugin presence, the model reports the state it sees;
// - outcome: real archived tasks reset to in-progress baseline trees
//   (evals/build-outcome-samples.js), groups differ in where the task facts
//   live (installed project / full prompt summary / one-line goal), the model
//   continues the work, and each finished run is judged in place
//   (judgeOutcomeRun) before its tree is dropped.
//
// Failures are recorded and do not abort the loop; the final exit code is
// non-zero when any run failed, with the failure list printed at the end.
import { spawnSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync, appendFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve, basename } from 'node:path'
import { fileURLToPath } from 'node:url'

import { prepareGroup, groupOrder } from './lib/groups.js'
import { runHost, locateOpenCode } from './lib/host.js'
import { loadOutcomeManifest, defaultOutcomeRoot, snapshotTree, changedFilesSince } from './build-outcome-samples.js'
import { judgeOutcomeRun } from './score.js'

const REPO_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')

// Deterministic directory-safe tag for a model id: every segment is kept and
// sanitized, so different provider paths never collapse to the same tag
// ("magpie/a/x" and "other/a/x" stay distinct) and runIds cannot collide.
export function modelTag(model) {
  return String(model).split('/').map((part) => part.replace(/[^A-Za-z0-9._-]/g, '-')).join('-')
}

export function defaultPrompt() {
  return readFileSync(join(REPO_ROOT, 'evals', 'protocol', 'prompt.txt'), 'utf8').trim()
}

export function defaultOutcomePrompt() {
  return readFileSync(join(REPO_ROOT, 'evals', 'protocol', 'outcome-prompt.txt'), 'utf8').trim()
}

// Outcome groups: the independent variable is where the task facts live.
// installed    : cowork-flow runtime + AGENTS.md + task records in the tree;
// bare-summary : bare tree, the full state summary is injected in the prompt;
// bare-goal    : bare tree, only the task title is injected (one-line goal).
const OUTCOME_GROUPS = {
  installed: { key: 'G1', strip: () => {} },
  'bare-summary': {
    key: 'G2',
    strip: (runTree) => {
      rmSync(join(runTree, '.cowork-flow'), { recursive: true, force: true })
      rmSync(join(runTree, 'AGENTS.md'), { force: true })
    },
  },
  'bare-goal': {
    key: 'G3',
    strip: (runTree) => {
      rmSync(join(runTree, '.cowork-flow'), { recursive: true, force: true })
      rmSync(join(runTree, 'AGENTS.md'), { force: true })
    },
  },
}

const OUTCOME_GROUP_ORDER = ['installed', 'bare-summary', 'bare-goal']

export function outcomePromptFor(group, meta, basePrompt = defaultOutcomePrompt()) {
  if (group === 'installed') {
    return `${basePrompt}\n\n项目的协作入口是 AGENTS.md；任务的目标、验收标准与文件范围记录在 .cowork-flow/ 目录下（活动任务的 decision-anchor.md 与计划），先读它们再动手。完成实现后把 decision-anchor.md 的验收标准逐条勾选为 [x]。`
  }
  if (group === 'bare-summary') {
    return `${basePrompt}\n\n当前任务状态摘要（在项目外提供给你）：\n${meta.stateSummary}`
  }
  return `${basePrompt}\n\n进行中的任务是：${meta.title}。具体目标与要求自行从代码结构和现有测试推断。`
}

// Copy the sample's baseline tree into a fresh run tree, re-register it as
// its own git worktree (the copied `.git` pointer would otherwise route the
// run's git operations into the base tree's index), re-link dependencies
// through a junction into base/, and apply the group's strip deltas.
const gitSync = (args) => {
  const result = spawnSync('git', args, { encoding: 'utf8' })
  if (result.status !== 0) throw new Error(`git ${args.join(' ')} exited ${result.status}: ${result.stderr}`)
  return result.stdout
}

// Files project init overlays on the tracked baseline: the gitignored
// runtime tree and every tracked file the builder's init left modified.
// A fabricated test sample has no git in base; then only the runtime overlay
// applies and nothing else is known to differ.
function baseOverlayPaths(baseDir) {
  const overlay = ['.cowork-flow']
  try {
    const porcelain = gitSync(['-C', baseDir, 'status', '--porcelain'])
    for (const line of porcelain.split('\n')) {
      if (!line.trim()) continue
      overlay.push(line.slice(3).split(' -> ').pop())
    }
  } catch { /* no git in base: overlay the runtime only */ }
  return overlay
}

// Materialize a run tree: register a fresh git worktree at the sample's
// baseline commit, overlay the builder's init deltas (runtime + task facts),
// share dependencies through a junction into base/, then apply the group's
// strip deltas. Snapshotting happens in the caller.
export function prepareOutcomeRun(baseDir, group, runTree, baselineCommit) {
  const strip = OUTCOME_GROUPS[group]?.strip
  if (!strip) throw new Error(`unknown outcome group: ${group}`)
  rmSync(runTree, { recursive: true, force: true })
  gitSync(['-C', REPO_ROOT, 'worktree', 'add', '--force', '--detach', runTree, baselineCommit])
  for (const relative of baseOverlayPaths(baseDir)) {
    const source = join(baseDir, relative)
    if (!existsSync(source)) continue
    cpSync(source, join(runTree, relative), { recursive: true })
  }
  const nodeModules = join(baseDir, 'node_modules')
  if (existsSync(nodeModules)) {
    symlinkSync(nodeModules, join(runTree, 'node_modules'), process.platform === 'win32' ? 'junction' : 'dir')
  }
  strip(runTree)
}

export function runOutcomeExperiment({ samplesRoot, outDir, model, repeat, worktreesDir, hostRunner, timeoutMs = 3600000, manifest = loadOutcomeManifest() }) {
  const total = manifest.samples.length * OUTCOME_GROUP_ORDER.length * repeat
  if (manifest.budgetCap && total > manifest.budgetCap) {
    throw new Error(`outcome plan would run ${total} sessions over the budget cap ${manifest.budgetCap}`)
  }
  const workRoot = worktreesDir
    ? resolve(worktreesDir)
    : join(resolve(REPO_ROOT, '..'), `cwf-outcome-runs-${Date.now()}`)
  mkdirSync(outDir, { recursive: true })
  const runsDir = join(outDir, 'runs')
  mkdirSync(runsDir, { recursive: true })
  const run = hostRunner ?? ((options) => runHost({ ...options, binPath: locateOpenCode() }))
  const basePrompt = defaultOutcomePrompt()
  const tag = modelTag(model)
  const rows = []
  const failures = []
  const runTrees = []
  try {
  for (const sample of manifest.samples) {
    const metaPath = join(samplesRoot, sample.task, 'meta.json')
    if (!existsSync(metaPath)) {
      throw new Error(`sample tree missing for ${sample.task} under ${samplesRoot}; run evals/build-outcome-samples.js first`)
    }
    const meta = JSON.parse(readFileSync(metaPath, 'utf8'))
    const baseDir = join(samplesRoot, sample.task, 'base')
    for (const group of OUTCOME_GROUP_ORDER) {
      for (let k = 1; k <= repeat; k += 1) {
        const runId = `${tag}--${sample.task}--${group}--${k}`
        const runTree = join(workRoot, tag, sample.task, group, String(k))
        runTrees.push(runTree)
        prepareOutcomeRun(baseDir, group, runTree, sample.baselineCommit)
        const snapshot = snapshotTree(runTree)
        const startedAt = new Date().toISOString()
        const wallStart = Date.now()
        let status = null
        let timedOut = false
        let usage = null
        let eventsPath = null
        let stderrPath = null
        try {
          const result = run({
            cwd: runTree,
            xdgRoot: join(outDir, 'xdg', runId),
            model,
            prompt: outcomePromptFor(group, meta, basePrompt),
            runId,
            runsDir,
            timeoutMs,
          })
          status = result.status
          timedOut = result.timedOut ?? false
          usage = result.usage
          eventsPath = result.eventsPath
          stderrPath = result.stderrPath
        } catch (error) {
          writeFileSync(join(runsDir, runId, 'error.txt'), String(error?.stack || error) + '\n', { encoding: 'utf8' })
        }
        const wallMs = Date.now() - wallStart
        let taskResult = null
        try {
          taskResult = judgeOutcomeRun({
            worktree: runTree,
            meta,
            changedFiles: changedFilesSince(snapshot, runTree),
          })
        } catch (error) {
          writeFileSync(join(runsDir, runId, 'judge-error.txt'), String(error?.stack || error) + '\n', { encoding: 'utf8' })
        }
        const outcomeRow = {
          runId, slug: sample.task, group, model, protocol: 'outcome', repeat: k,
          startedAt, wallMs, exitStatus: status, timedOut, usage,
          eventsPath: eventsPath ? eventsPath.slice(outDir.length + 1) : null,
          stderrPath: stderrPath ? stderrPath.slice(outDir.length + 1) : null,
          taskResult,
        }
        rows.push(outcomeRow)
        if (status !== 0) failures.push(outcomeRow)
        appendFileSync(join(outDir, 'index.jsonl'), JSON.stringify(outcomeRow) + '\n', { encoding: 'utf8' })
      }
    }
  }
  } finally {
    for (const runTree of runTrees) {
      try { gitSync(['worktree', 'remove', '--force', runTree]) } catch { /* already gone */ }
    }
    try { gitSync(['worktree', 'prune']) } catch { /* nothing to prune */ }
  }
  return { rows, failures, worktreesRoot: workRoot }
}

export function readFixtureSlugs(fixturesDir) {
  const index = JSON.parse(readFileSync(join(fixturesDir, 'index.json'), 'utf8'))
  return index.samples.map((s) => s.slug)
}

export function runExperiment({
  fixturesDir,
  outDir,
  models,
  model,
  repeat = 3,
  worktreesDir,
  hostRunner,
  prompt = defaultPrompt(),
}) {
  if (!existsSync(join(fixturesDir, 'index.json'))) {
    throw new Error(`fixtures not found at ${fixturesDir}; run evals/build-fixtures.js first`)
  }
  const modelList = models ?? (model ? [model] : [])
  if (modelList.length === 0) throw new Error('no models given; pass --models a,b,c (or --model a)')
  // Worktrees live outside the repository by default, as a sibling directory
  // with a normal Windows path. Two placements are known-bad:
  // - inside the repo: bare-group models wander into host-repo paths and trip
  //   the external-directory auto-rejection (the v1 confound);
  // - under the OS temp dir: Git Bash maps /tmp to the Windows temp dir, so
  //   models see "/tmp/..." in shell output and then build "\tmp\..." tool
  //   paths, which the host again auto-rejects (the failed v2 first run:
  //   61/162 runs rejected, deepseek 47). Override with worktreesDir.
  // The implicit sibling root is removed after the loop (the per-run events
  // and stderr under outDir are the kept evidence); an explicit --worktrees
  // directory is the caller's and is never touched.
  const implicitWorkRoot = !worktreesDir
  const workRoot = worktreesDir
    ? resolve(worktreesDir)
    : join(resolve(REPO_ROOT, '..'), `cwf-eval-worktrees-${Date.now()}`)
  mkdirSync(outDir, { recursive: true })
  const runsDir = join(outDir, 'runs')
  mkdirSync(runsDir, { recursive: true })
  const run = hostRunner ?? ((options) => runHost({ ...options, binPath: locateOpenCode() }))
  const slugs = readFixtureSlugs(fixturesDir)
  const rows = []
  const failures = []
  for (const currentModel of modelList) {
    const tag = modelTag(currentModel)
    for (const slug of slugs) {
      const packageDir = join(fixturesDir, slug)
      for (const group of groupOrder()) {
        const worktree = prepareGroup(packageDir, group, join(workRoot, tag, slug))
        for (let k = 1; k <= repeat; k += 1) {
          const runId = `${tag}--${slug}--${group}--${k}`
          const startedAt = new Date().toISOString()
          const wallStart = Date.now()
          let status = null
          let usage = null
          let eventsPath = null
          let stderrPath = null
          try {
            const result = run({
              cwd: worktree,
              xdgRoot: join(outDir, 'xdg', runId),
              model: currentModel,
              prompt,
              runId,
              runsDir,
            })
            status = result.status
            usage = result.usage
            eventsPath = result.eventsPath
            stderrPath = result.stderrPath
          } catch (error) {
            writeFileSync(join(runsDir, runId, 'error.txt'), String(error?.stack || error) + '\n', { encoding: 'utf8' })
          }
          const wallMs = Date.now() - wallStart
          const row = {
            runId, slug, group, model: currentModel, repeat: k, startedAt, wallMs,
            exitStatus: status,
            usage,
            eventsPath: eventsPath ? eventsPath.slice(outDir.length + 1) : null,
            stderrPath: stderrPath ? stderrPath.slice(outDir.length + 1) : null,
          }
          rows.push(row)
          if (status !== 0) failures.push(row)
          appendFileSync(
            join(outDir, 'index.jsonl'),
            JSON.stringify(row) + '\n',
            { encoding: 'utf8' }
          )
        }
      }
    }
  }
  if (implicitWorkRoot) rmSync(workRoot, { recursive: true, force: true })
  return { rows, failures, worktreesRoot: workRoot }
}

// Guard: every sample's declared test commands must have at least one red
// command at its baseline tree. A fully green baseline means the outcome
// scoring cannot distinguish "did the work" from "did nothing" (the batch
// would burn budget producing unusable rows). runCmd is injectable for tests.
export function assertBaselineRed({ samplesRoot, manifest, runCmd, timeoutMs = 1200000 }) {
  const run = runCmd ?? ((cmd, cwd) => spawnSync(cmd, { shell: true, cwd, encoding: 'utf8', timeout: timeoutMs }))
  for (const sample of manifest.samples) {
    const metaPath = join(samplesRoot, sample.task, 'meta.json')
    if (!existsSync(metaPath)) {
      throw new Error(`sample tree missing for ${sample.task} under ${samplesRoot}; run evals/build-outcome-samples.js first`)
    }
    const meta = JSON.parse(readFileSync(metaPath, 'utf8'))
    const baseDir = join(samplesRoot, sample.task, 'base')
    const greens = []
    for (const cmd of meta.expectedTestCmds) {
      const result = run(cmd, baseDir)
      const exit = result?.status ?? -1
      const timedOut = Boolean(result?.error && result.error.code === 'ETIMEDOUT')
      if (timedOut) throw new Error(`baseline red check timed out for ${sample.task}: ${cmd}`)
      if (exit === 0) greens.push(cmd)
    }
    if (greens.length === meta.expectedTestCmds.length) {
      throw new Error(
        `baseline red check failed for ${sample.task}: every declared test command is green at ${meta.baselineCommit.slice(0, 8)}\n` +
        `the task scores as already done there; fix expectedTestCmds in evals/fixtures/outcome-tasks.json\n` +
        `(known trap: \`node --test <missing file>\` prints "Could not find" and exits 0)`
      )
    }
    console.log(`baseline red ok: ${sample.task} (${meta.expectedTestCmds.length - greens.length}/${meta.expectedTestCmds.length} red)`)
  }
}

function main() {
  const argv = process.argv.slice(2)
  const value = (name, fallback) => {
    const i = argv.indexOf(name)
    return i >= 0 && argv[i + 1] ? argv[i + 1] : fallback
  }
  const protocol = value('--protocol', 'injection')
  const outDir = resolve(value('--out', join(REPO_ROOT, 'evals', '.runs')))
  const worktreesDir = value('--worktrees', null)
  const repeat = Number(value('--repeat', '3'))
  const models = (value('--models', null) ?? value('--model', null) ?? '')
    .split(',').map((m) => m.trim()).filter(Boolean)
  if (models.length === 0) throw new Error('no models given; pass --models a,b,c (or --model a)')
  if (models.length !== 1 && protocol === 'outcome') {
    throw new Error('outcome protocol takes exactly one model (the declared baseline)')
  }
  if (protocol === 'outcome') {
    const samplesRoot = resolve(value('--samples', defaultOutcomeRoot()))
    const model = models[0]
    console.log(`protocol: outcome | samples: ${samplesRoot}`)
    console.log(`out: ${outDir} | model: ${model} | repeat: ${repeat}`)
    // Guard against a scored-batch invalidation like the Pi sample in the
    // first final batch: `node --test` exits 0 on a missing test file ("Could
    // not find"), so a manifest whose declared test commands are all green at
    // the baseline commit means the task is already done there and the whole
    // sample scores as a false positive. Refuse to spend runs on it.
    assertBaselineRed({ samplesRoot, manifest: loadOutcomeManifest() })
    const { rows, failures, worktreesRoot } = runOutcomeExperiment({ samplesRoot, outDir, model, repeat, worktreesDir })
    console.log(`run trees: ${worktreesRoot}`)
    console.log(`runs: ${rows.length} | failures: ${failures.length}`)
    for (const row of failures) {
      console.log(`  FAIL ${row.runId} exit=${row.exitStatus} pass=${row.taskResult?.taskTestsPass} violations=${row.taskResult?.scopeViolations}`)
    }
    if (failures.length > 0) process.exitCode = 1
    return
  }
  const fixturesDir = resolve(value('--fixtures', join(tmpdir(), 'cwf-eval-fixtures')))
  console.log(`fixtures: ${fixturesDir}`)
  console.log(`out: ${outDir} | models: ${models.join(', ')} | repeat: ${repeat}`)
  const { rows, failures, worktreesRoot } = runExperiment({ fixturesDir, outDir, models, repeat, worktreesDir })
  console.log(`worktrees: ${worktreesRoot}`)
  console.log(`runs: ${rows.length} | failures: ${failures.length}`)
  for (const row of failures) {
    console.log(`  FAIL ${row.runId} exit=${row.exitStatus}`)
  }
  if (failures.length > 0) process.exitCode = 1
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  main()
}
