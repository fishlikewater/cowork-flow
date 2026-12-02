// Fake host for offline runner tests: dumps what it received (argv tail, the
// isolated XDG config home, and whether identity vars leaked) to the file in
// CWF_FAKE_OUT, then echoes the canned event stream from CWF_FAKE_EVENTS.
// Exits 1 when the prompt contains FAIL_ME.
import { appendFileSync, existsSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const outPath = process.env.CWF_FAKE_OUT
const eventsPath = process.env.CWF_FAKE_EVENTS
const prompt = process.argv[process.argv.length - 1]

if (outPath) {
  writeFileSync(outPath, JSON.stringify({
    argvTail: process.argv.slice(-3),
    modelArg: process.argv[process.argv.indexOf('--model') + 1] ?? null,
    formatArg: process.argv[process.argv.indexOf('--format') + 1] ?? null,
    xdg: {
      XDG_CONFIG_HOME: process.env.XDG_CONFIG_HOME ?? null,
      XDG_DATA_HOME: process.env.XDG_DATA_HOME ?? null,
      XDG_CACHE_HOME: process.env.XDG_CACHE_HOME ?? null,
      XDG_STATE_HOME: process.env.XDG_STATE_HOME ?? null,
    },
    xdgConfigHome: process.env.XDG_CONFIG_HOME ?? null,
    xdgDataHome: process.env.XDG_DATA_HOME ?? null,
    configSeen: Boolean(process.env.XDG_CONFIG_HOME && existsSync(join(process.env.XDG_CONFIG_HOME, 'opencode', 'opencode.json'))),
    identityWatch: [
      'ZCODE_SESSION_ID', 'CLAUDE_SESSION_ID', 'CLAUDE_CODE_SESSION_ID',
      'ZCODE_PROJECT_DIR', 'CLAUDE_PROJECT_DIR', 'ZCODE_PROCESS_LABEL',
      'COWORK_FLOW_CONTEXT_ID', 'COWORK_FLOW_SESSION_ID',
      'COWORK_FLOW_RUNTIME_CONTEXT_ID', 'COWORK_FLOW_HOST_CONTEXT_KEY',
    ],
    identityLeak: [
      'ZCODE_SESSION_ID', 'CLAUDE_SESSION_ID', 'CLAUDE_CODE_SESSION_ID',
      'ZCODE_PROJECT_DIR', 'CLAUDE_PROJECT_DIR', 'ZCODE_PROCESS_LABEL',
      'COWORK_FLOW_CONTEXT_ID', 'COWORK_FLOW_SESSION_ID',
      'COWORK_FLOW_RUNTIME_CONTEXT_ID', 'COWORK_FLOW_HOST_CONTEXT_KEY',
    ].filter((key) => process.env[key] !== undefined),
    prompt,
  }, null, 2) + '\n', { encoding: 'utf8' })
}

if (prompt.includes('FAIL_ME')) {
  appendFileSync(outPath ?? 'fake-host.err', 'boom\n', { encoding: 'utf8' })
  process.exit(1)
}

process.stdout.write(readFileSync(eventsPath, 'utf8'))
