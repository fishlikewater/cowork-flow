// Build the recovery experiment runs: for every fixture sample × group ×
// repeat, prepare the group's working tree, launch the host under isolation,
// and append one manifest row per run to <out>/index.jsonl.
//
// Failures are recorded and do not abort the loop; the final exit code is
// non-zero when any run failed, with the failure list printed at the end.
import { existsSync, mkdirSync, readFileSync, writeFileSync, appendFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { prepareGroup, groupOrder } from './lib/groups.js'
import { runHost, locateOpenCode } from './lib/host.js'

const REPO_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')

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
  model,
  repeat = 3,
  hostRunner,
  prompt = defaultPrompt(),
}) {
  if (!existsSync(join(fixturesDir, 'index.json'))) {
    throw new Error(`fixtures not found at ${fixturesDir}; run evals/build-fixtures.js first`)
  }
  mkdirSync(outDir, { recursive: true })
  const runsDir = join(outDir, 'runs')
  const workRoot = join(outDir, 'worktrees')
  mkdirSync(runsDir, { recursive: true })
  mkdirSync(workRoot, { recursive: true })
  const run = hostRunner ?? ((options) => runHost({ ...options, binPath: locateOpenCode() }))
  const slugs = readFixtureSlugs(fixturesDir)
  const rows = []
  const failures = []
  for (const slug of slugs) {
    const packageDir = join(fixturesDir, slug)
    for (const group of groupOrder()) {
      const worktree = prepareGroup(packageDir, group, join(workRoot, slug))
      for (let k = 1; k <= repeat; k += 1) {
        const runId = `${slug}--${group}--${k}`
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
            model,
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
          runId, slug, group, repeat: k, startedAt, wallMs,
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
  return { rows, failures }
}

function main() {
  const argv = process.argv.slice(2)
  const value = (name, fallback) => {
    const i = argv.indexOf(name)
    return i >= 0 && argv[i + 1] ? argv[i + 1] : fallback
  }
  const fixturesDir = resolve(value('--fixtures', join(tmpdir(), 'cwf-eval-fixtures')))
  const outDir = resolve(value('--out', join(REPO_ROOT, 'evals', '.runs')))
  const model = value('--model', 'magpie/opencode-go/deepseek-v4.1-flash')
  const repeat = Number(value('--repeat', '3'))
  console.log(`fixtures: ${fixturesDir}`)
  console.log(`out: ${outDir} | model: ${model} | repeat: ${repeat}`)
  const { rows, failures } = runExperiment({ fixturesDir, outDir, model, repeat })
  console.log(`runs: ${rows.length} | failures: ${failures.length}`)
  for (const row of failures) {
    console.log(`  FAIL ${row.runId} exit=${row.exitStatus}`)
  }
  if (failures.length > 0) process.exitCode = 1
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  main()
}
