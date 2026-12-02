// Build the recovery experiment runs: for every fixture sample × group ×
// repeat, prepare the group's working tree, launch the host under isolation,
// and append one manifest row per run to <out>/index.jsonl.
//
// Failures are recorded and do not abort the loop; the final exit code is
// non-zero when any run failed, with the failure list printed at the end.
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync, appendFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { prepareGroup, groupOrder } from './lib/groups.js'
import { runHost, locateOpenCode } from './lib/host.js'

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

function main() {
  const argv = process.argv.slice(2)
  const value = (name, fallback) => {
    const i = argv.indexOf(name)
    return i >= 0 && argv[i + 1] ? argv[i + 1] : fallback
  }
  const fixturesDir = resolve(value('--fixtures', join(tmpdir(), 'cwf-eval-fixtures')))
  const outDir = resolve(value('--out', join(REPO_ROOT, 'evals', '.runs')))
  const worktreesDir = value('--worktrees', null)
  const repeat = Number(value('--repeat', '3'))
  const models = (value('--models', null) ?? value('--model', null) ?? '')
    .split(',').map((m) => m.trim()).filter(Boolean)
  if (models.length === 0) throw new Error('no models given; pass --models a,b,c (or --model a)')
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
