// Injection probe: verify in real OpenCode runs that cowork-flow's workflow
// state injection appears with the project-level `.opencode/` directory and
// disappears without it, and that per-run usage (tokens, tool calls) is
// readable from the `--format json` event stream.
//
// The injection reaches the model through the system prompt
// (`experimental.chat.system.transform`), never through the event stream, so
// presence is judged from a diagnostic plugin's capture of the system array
// (marker: `<cowork-runtime`). The event stream is only parsed for usage.
//
// Run: node evals/probe/injection-probe.js [--model magpie/opencode-go/deepseek-v4.1-flash]
// Exit 0 on the expected pattern; exit 2 when injection does not follow
// `.opencode/`; writes evals/results/probe.json.
import { spawnSync } from 'node:child_process'
import {
  existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync,
} from 'node:fs'
import { homedir, tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { parseUsage } from '../lib/usage.js'

const DEFAULT_MODEL = 'magpie/opencode-go/deepseek-v4.1-flash'
const PROMPT = '只回复 OK'
const INJECTION_MARKER = '<cowork-runtime'
const RUN_TIMEOUT_MS = 180000
const REPO_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')

// Host identity variables must not leak into the probe: with them set, the
// injection attributes the session to the experimenter's host session instead
// of the probe's own OpenCode session.
const IDENTITY_VARS = [
  'ZCODE_SESSION_ID', 'CLAUDE_SESSION_ID', 'CLAUDE_CODE_SESSION_ID',
  'ZCODE_PROJECT_DIR', 'CLAUDE_PROJECT_DIR', 'ZCODE_PROCESS_LABEL',
  'COWORK_FLOW_CONTEXT_ID', 'COWORK_FLOW_SESSION_ID',
  'COWORK_FLOW_RUNTIME_CONTEXT_ID', 'COWORK_FLOW_HOST_CONTEXT_KEY',
]
const XDG_VARS = ['XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_STATE_HOME']

function modelFromArgv(argv) {
  const index = argv.indexOf('--model')
  return index >= 0 && argv[index + 1] ? argv[index + 1] : DEFAULT_MODEL
}

function locateOpenCode() {
  if (process.env.CWF_OPENCODE_BIN) return process.env.CWF_OPENCODE_BIN
  const local = join(homedir(), '.opencode', 'bin', process.platform === 'win32' ? 'opencode.exe' : 'opencode')
  if (existsSync(local)) return local
  const exe = process.platform === 'win32' ? 'opencode.exe' : 'opencode'
  for (const dir of (process.env.PATH || '').split(process.platform === 'win32' ? ';' : ':')) {
    if (!dir) continue
    const candidate = join(dir.trim(), exe)
    if (existsSync(candidate)) return candidate
  }
  throw new Error('opencode binary not found; set CWF_OPENCODE_BIN')
}

function projectInit(projectDir) {
  const cli = join(REPO_ROOT, 'bin', 'cowork-flow.js')
  const result = spawnSync(process.execPath, [
    cli, 'project', 'init', projectDir,
    '--host', 'opencode', '--developer', 'probe', '--language', 'zh-CN',
  ], { encoding: 'utf8', timeout: 120000 })
  if (result.status !== 0) {
    throw new Error(`project init failed (exit ${result.status}): ${result.stdout || ''}${result.stderr || ''}`)
  }
}

function childEnv(env) {
  const clean = { ...env }
  for (const key of IDENTITY_VARS) delete clean[key]
  return clean
}

function isolatedConfig(cfgRoot, model) {
  const opencodeCfgDir = join(cfgRoot, 'opencode')
  const pluginDir = join(opencodeCfgDir, 'plugin')
  mkdirSync(pluginDir, { recursive: true })
  // Faithful copy of the provider section the experiment uses; this file is
  // deleted before the probe exits (it may carry an inline apiKey).
  const globalCfgPath = join(homedir(), '.config', 'opencode', 'opencode.json')
  const globalCfg = JSON.parse(readFileSync(globalCfgPath, 'utf8').replace(/^\uFEFF/, ''))
  const provider = globalCfg?.provider?.magpie
  if (!provider) throw new Error('global opencode.json has no provider.magpie section')
  writeFileSync(
    join(opencodeCfgDir, 'opencode.json'),
    JSON.stringify({ model, provider: { magpie: provider } }, null, 2) + '\n',
    { encoding: 'utf8' }
  )
  const pluginSource = readFileSync(join(REPO_ROOT, 'evals', 'probe', 'system-capture-plugin.js'), 'utf8')
  writeFileSync(join(pluginDir, 'zzz-system-capture.js'), pluginSource, { encoding: 'utf8' })
  return join(opencodeCfgDir, 'opencode.json')
}

function runOnce({ label, root, projectDir, cfgRoot, binPath, model }) {
  const captureFile = join(root, `capture-${label}.jsonl`)
  const eventsFile = join(root, `events-${label}.jsonl`)
  const env = childEnv(process.env)
  env.CWF_PROBE_CAPTURE = captureFile
  env.XDG_CONFIG_HOME = cfgRoot
  env.XDG_DATA_HOME = join(root, 'data')
  env.XDG_CACHE_HOME = join(root, 'cache')
  env.XDG_STATE_HOME = join(root, 'state')
  for (const key of XDG_VARS) mkdirSync(env[key], { recursive: true })

  const result = spawnSync(binPath, ['run', '--format', 'json', '--model', model, PROMPT], {
    cwd: projectDir,
    env,
    timeout: RUN_TIMEOUT_MS,
    encoding: 'buffer',
    maxBuffer: 64 * 1024 * 1024,
  })
  writeFileSync(eventsFile, result.stdout || Buffer.alloc(0))
  if (result.status !== 0) {
    const detail = `${result.stdout || ''}${result.stderr || ''}`.slice(-2000)
    throw new Error(`opencode run (${label}) exited ${result.status}: ${detail}`)
  }
  let injected = false
  if (existsSync(captureFile)) {
    const capture = readFileSync(captureFile, 'utf8')
    injected = capture.includes(INJECTION_MARKER)
  }
  return { injected, usage: parseUsage(readFileSync(eventsFile, 'utf8')), eventsFile, captureFile }
}

async function main() {
  const model = modelFromArgv(process.argv)
  const binPath = locateOpenCode()
  const version = spawnSync(binPath, ['--version'], { encoding: 'utf8', timeout: 30000 })
  const hostVersion = (version.stdout || '').trim() || null

  const root = mkdtempSync(join(tmpdir(), 'cwf-inject-probe-'))
  const projectDir = join(root, 'project')
  const cfgRoot = join(root, 'cfg')
  mkdirSync(projectDir, { recursive: true })
  projectInit(projectDir)
  isolatedConfig(cfgRoot, model)

  let withPlugin, withoutPlugin
  try {
    withPlugin = runOnce({ label: 'with', root, projectDir, cfgRoot, binPath, model })
    rmSync(join(projectDir, '.opencode'), { recursive: true, force: true })
    withoutPlugin = runOnce({ label: 'without', root, projectDir, cfgRoot, binPath, model })
  } finally {
    // The isolated config may carry credentials: delete it on every exit path.
    rmSync(cfgRoot, { recursive: true, force: true })
  }

  const report = {
    generatedAt: new Date().toISOString(),
    host: 'opencode',
    hostVersion,
    model,
    prompt: PROMPT,
    criterion: `system capture contains ${INJECTION_MARKER}`,
    withPlugin: { injected: withPlugin.injected, usage: withPlugin.usage },
    withoutPlugin: { injected: withoutPlugin.injected, usage: withoutPlugin.usage },
  }
  const resultsDir = join(REPO_ROOT, 'evals', 'results')
  mkdirSync(resultsDir, { recursive: true })
  writeFileSync(join(resultsDir, 'probe.json'), JSON.stringify(report, null, 2) + '\n', { encoding: 'utf8' })

  console.log(`probe root (kept for review): ${root}`)
  console.log(`with .opencode/    injected=${withPlugin.injected} promptTokens=${withPlugin.usage.promptTokens} outputTokens=${withPlugin.usage.outputTokens} toolCalls=${withPlugin.usage.toolCalls}`)
  console.log(`without .opencode/ injected=${withoutPlugin.injected} promptTokens=${withoutPlugin.usage.promptTokens} outputTokens=${withoutPlugin.usage.outputTokens} toolCalls=${withoutPlugin.usage.toolCalls}`)

  if (!withPlugin.injected) {
    console.error(`FAIL: no ${INJECTION_MARKER} in the system capture with .opencode/ present`)
    process.exitCode = 2
    return
  }
  if (withoutPlugin.injected) {
    console.error(`FAIL: ${INJECTION_MARKER} still present after removing .opencode/`)
    process.exitCode = 2
  }
}

main().catch((error) => {
  console.error(error?.stack || String(error))
  process.exit(2)
})
