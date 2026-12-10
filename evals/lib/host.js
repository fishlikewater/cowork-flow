// Launch the experiment host (OpenCode, non-interactive) under full
// environment isolation and capture the raw event stream.
//
// Isolation recipe (verified by the probe, see evals/probe):
// - four XDG vars point into a per-run temp root (the host appends
//   `/opencode` itself);
// - the isolated config carries only {model, provider.magpie} copied from the
//   user's global config — no plugins, no MCP;
// - host identity variables are cleared so the injection cannot attribute the
//   the run to the experimenter's own host session.
import { spawnSync } from 'node:child_process'
import {
  existsSync, mkdirSync, readFileSync, rmSync, writeFileSync,
} from 'node:fs'
import { homedir } from 'node:os'
import { join, resolve } from 'node:path'

import { parseUsage } from './usage.js'

export const IDENTITY_VARS = [
  'ZCODE_SESSION_ID', 'CLAUDE_SESSION_ID', 'CLAUDE_CODE_SESSION_ID',
  'ZCODE_PROJECT_DIR', 'CLAUDE_PROJECT_DIR', 'ZCODE_PROCESS_LABEL',
  'COWORK_FLOW_CONTEXT_ID', 'COWORK_FLOW_SESSION_ID',
  'COWORK_FLOW_RUNTIME_CONTEXT_ID', 'COWORK_FLOW_HOST_CONTEXT_KEY',
]

export function cleanEnv(env, { xdgRoot } = {}) {
  const out = { ...env }
  for (const key of IDENTITY_VARS) delete out[key]
  if (xdgRoot) {
    out.XDG_CONFIG_HOME = join(xdgRoot, 'cfg')
    out.XDG_DATA_HOME = join(xdgRoot, 'data')
    out.XDG_CACHE_HOME = join(xdgRoot, 'cache')
    out.XDG_STATE_HOME = join(xdgRoot, 'state')
  }
  return out
}

export function buildIsolatedConfig(cfgRoot, model) {
  const opencodeCfgDir = join(cfgRoot, 'opencode')
  mkdirSync(opencodeCfgDir, { recursive: true })
  const globalCfgPath = join(homedir(), '.config', 'opencode', 'opencode.json')
  const globalCfg = JSON.parse(readFileSync(globalCfgPath, 'utf8').replace(/^\uFEFF/, ''))
  const provider = globalCfg?.provider?.magpie
  if (!provider) throw new Error('global opencode.json has no provider.magpie section')
  writeFileSync(
    join(opencodeCfgDir, 'opencode.json'),
    JSON.stringify({ model, provider: { magpie: provider } }, null, 2) + '\n',
    { encoding: 'utf8' }
  )
  return join(opencodeCfgDir, 'opencode.json')
}

export function locateOpenCode() {
  if (process.env.CWF_OPENCODE_BIN) return process.env.CWF_OPENCODE_BIN
  const exe = process.platform === 'win32' ? 'opencode.exe' : 'opencode'
  const local = join(homedir(), '.opencode', 'bin', exe)
  if (existsSync(local)) return local
  for (const dir of (process.env.PATH || '').split(process.platform === 'win32' ? ';' : ':')) {
    if (!dir) continue
    const candidate = join(dir.trim(), exe)
    if (existsSync(candidate)) return candidate
  }
  throw new Error('opencode binary not found; set CWF_OPENCODE_BIN')
}

export function runHost({ cwd, xdgRoot, model, prompt, binPath, timeoutMs = 180000, runId, runsDir, argsBuilder }) {
  mkdirSync(join(xdgRoot, 'cfg'), { recursive: true })
  const cfgPath = buildIsolatedConfig(join(xdgRoot, 'cfg'), model)
  const env = cleanEnv(process.env, { xdgRoot })
  const args = argsBuilder
    ? argsBuilder(model, prompt)
    : ['run', '--format', 'json', '--model', model, prompt]
  const result = spawnSync(binPath, args, {
    cwd,
    env,
    timeout: timeoutMs,
    encoding: 'buffer',
    maxBuffer: 64 * 1024 * 1024,
  })
  // The isolated config carries the provider apiKey copied from the user's
  // global config; it must not outlive the run. Delete it before anything
  // else can observe or persist it.
  rmSync(cfgPath, { force: true })
  const eventsDir = join(runsDir, runId)
  mkdirSync(eventsDir, { recursive: true })
  writeFileSync(join(eventsDir, 'events.jsonl'), result.stdout || Buffer.alloc(0))
  writeFileSync(join(eventsDir, 'stderr.txt'), result.stderr || Buffer.alloc(0))
  let usage = null
  try {
    usage = parseUsage(result.stdout ? result.stdout.toString('utf8') : '')
  } catch {
    usage = null // a failed run has no usage; the scorer flags it
  }
  return {
    status: result.status,
    timedOut: Boolean(result.error && result.error.code === 'ETIMEDOUT'),
    eventsPath: join(eventsDir, 'events.jsonl'),
    stderrPath: join(eventsDir, 'stderr.txt'),
    usage,
    cfgPath,
  }
}
