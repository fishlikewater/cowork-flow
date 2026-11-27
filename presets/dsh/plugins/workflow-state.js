// cowork-flow DSH workflow-state hook.
//
// DSH-native equivalent of the Codex/Claude hooks:
// registers ONE system-prompt section, rendered last
// (order 1000, after identity/persona/tool guidance),
// whose text is the `<workflow-state>` block produced by
// the SAME Python protocol the other hosts use
// (adapters/host/workflow_state_hook.py), so the injected
// content is structurally identical across hosts.
//
// Refreshed per user message (`agent/created` on 0.2.x, its former name
// `agent/session-start` on 0.1.x, `agent/inbox/claimed` for each new one)
// and after lifecycle commands settle (`tools/result`), then cached
// per agent; each prompt assembly re-renders the cached
// value in place, with replace semantics and no
// accumulation across turns or steps. Between refreshes
// the text is byte-stable, so the static prompt prefix
// stays cacheable.
//
// The session working directory comes from `agent.session.header.cwd`: a
// live DSH Agent exposes its Session, not a top-level `cwd` property.
//
// It also carries the editor-phase scope advisory on the finished tool
// result (`tools/post-execute`): one line when an edited file is outside
// the active task's declared scope, silent otherwise. The tool already
// ran, so the notice only decorates the next request and never blocks.
//
// Degradation is silent: no `.cowork-flow` root, a missing
// Python, a broken runtime, or the `COWORK_FLOW_HOOKS=0` /
// `COWORK_FLOW_DISABLE_HOOKS=1` switches all yield an
// empty section. The workspace AGENTS.md gate then falls
// back to running the navigator manually.

import { execFile } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { stat } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';

export const name = 'workflow-state-hook';
export const inject = ['systemPrompt'];

const SECTION_NAME = 'cowork-flow-workflow-state';
const SECTION_ORDER = 1000;
const REFRESH_TIMEOUT_MS = 15000;
const EXEC_OPTIONS = {
  timeout: REFRESH_TIMEOUT_MS,
  windowsHide: true,
  maxBuffer: 1024 * 1024,
};
const NO_ROOT_MARKER = '__COWORK_FLOW_NO_ROOT__';
// How long a "no .cowork-flow root" verdict is trusted for
// one cwd. Bounded on purpose: a project that installs
// cowork-flow mid-session becomes visible after at most
// one TTL, at the cost of at most one interpreter probe.
const NO_ROOT_TTL_MS = 30_000;
const noRootCache = new Map();

// Python 3.10+ protocol reused from the host hook adapters.
// It resolves the `.cowork-flow` root from the given cwd,
// loads the shared workflow_state_hook module, and prints
// the full hook context block. The version guard runs first
// and exits 3 so the caller can tell "interpreter below the
// floor" (try the next candidate) apart from "the runtime
// failed" (contribute nothing).
const PYTHON_PROTOCOL = `\
import sys

if sys.version_info < (3, 10):
    raise SystemExit(3)

from pathlib import Path

# The block carries CJK copy, so stdout must be UTF-8 whatever the console
# codepage says: on a cp1252 console (the CI runner's default) print()
# raises, and the caller reads the traceback as "interpreter ran, protocol
# failed" and injects nothing. newline="" keeps the payload bytes identical
# across platforms, like the edit-scope protocol below.
sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="")

cwd = sys.argv[1]
full_digest = len(sys.argv) > 2 and sys.argv[2] != "0"
current = Path(cwd).resolve()
root = None
while True:
    if (current / ".cowork-flow").is_dir():
        root = current
        break
    if current == current.parent:
        break
    current = current.parent
if root is None:
    print(${JSON.stringify(NO_ROOT_MARKER)})
    raise SystemExit(0)
scripts_dir = root / ".cowork-flow" / "scripts"
sys.path.insert(0, str(scripts_dir))
from adapters.host.workflow_state_hook import build_hook_context
print(build_hook_context(
    root,
    {"cwd": cwd},
    host="dsh",
    adapter="dsh.preset.systemPrompt",
    preamble=(
        "<dsh-runtime>\\n"
        "injection: agent-preset workflow-state section, refreshed per user message\\n"
        "runtime_context_identity: formal subagent sessions bind before workflow-state injection\\n"
        "</dsh-runtime>",
    ),
    session_start=full_digest,
))
`;

// The edit path sits on the finished tool result, so it
// gets a short leash: a slow checker is dropped rather
// than delaying the edit the model already made.
const EDIT_TIMEOUT_MS = 2500;
const EDIT_EXEC_OPTIONS = {
  timeout: EDIT_TIMEOUT_MS,
  windowsHide: true,
  maxBuffer: 1024 * 1024,
};

// Editor-phase scope protocol: same root discovery, then the shared
// edit-scope entry the other hosts reach through their PostToolUse
// hook, so DSH sessions get the identical single-line advisory. Prints
// at most one line; exits 0 either way. The version guard exits 3 (an
// interpreter below the floor, not a runtime verdict), which the
// caller treats like a missing binary: try the next candidate.
const PYTHON_EDIT_SCOPE_PROTOCOL = `\
import sys

if sys.version_info < (3, 10):
    raise SystemExit(3)

from pathlib import Path

# The advisory line starts with a character outside the Windows ANSI
# codepage (the warning sign), so stdout must be UTF-8 regardless of the
# console: otherwise the print raises and the warning is swallowed.
sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="")

cwd = sys.argv[1]
file_path = sys.argv[2]
current = Path(cwd).resolve()
root = None
while True:
    if (current / ".cowork-flow").is_dir():
        root = current
        break
    if current == current.parent:
        break
    current = current.parent
if root is None:
    raise SystemExit(0)
sys.path.insert(0, str(root / ".cowork-flow" / "scripts"))
try:
    from adapters.host.edit_scope import edit_scope_warning
    print(edit_scope_warning(root, {
        "cwd": cwd,
        "hook_event_name": "PostToolUse",
        "tool_name": "Write",
        "tool_input": {"file_path": file_path},
    }))
except Exception:
    pass
`;

// The first interpreter that ran the protocol
// successfully; a missing one is dropped so a later
// refresh can rediscover it after a PATH change.
let workingPython = null;

// Cowork-flow lifecycle commands executed through any
// tool. Matching the command text (not the tool name)
// keeps the trigger stable across tool surface changes.
const LIFECYCLE_COMMAND = /\.cowork-flow[\\/]run(?:\.cmd)?(?:\s+[^\s"']*)?\s+(task|subagent|resume)\b/;


/**
 * True when a tool argument value embeds a cowork-flow
 * lifecycle command. Accepts strings and JSON-serializable
 * structures; never throws.
 */
export function isLifecycleCommand(value) {
  try {
    const text = typeof value === 'string' ? value : JSON.stringify(value);
    return typeof text === 'string' && LIFECYCLE_COMMAND.test(text);
  } catch {
    return false;
  }
}


function hooksDisabled() {
  return (
    process.env.COWORK_FLOW_HOOKS === '0'
    || process.env.COWORK_FLOW_DISABLE_HOOKS === '1'
  );
}


function discoverCandidates() {
  const candidates = [];
  for (const variable of ['COWORK_FLOW_PYTHON', 'PYTHON']) {
    const value = process.env[variable];
    if (value && value.trim()) {
      candidates.push({ command: value.trim(), args: [] });
    }
  }
  candidates.push({ command: 'python3', args: [] });
  candidates.push({ command: 'python', args: [] });
  candidates.push({ command: 'py', args: ['-3'] });
  return candidates;
}


// ENOENT = the interpreter does not exist, exit code 3 = it is older than
// the protocol's floor; both mean "try the next candidate". Any other
// failure — a different non-zero exit or a timeout — means the interpreter
// ran but the protocol failed: the candidate works, the runtime does not,
// so it is not skipped. `attempt`'s edit-scope variant shares this mapping.
export function candidateUnavailable(error) {
  return error.code === 'ENOENT' || error.code === 3;
}


function tryPython(candidate, cwd, full = true) {
  return new Promise((resolve) => {
    execFile(
      candidate.command,
      [...candidate.args, '-c', PYTHON_PROTOCOL, cwd, full ? '1' : '0'],
      EXEC_OPTIONS,
      (error, stdout) => {
        if (error) {
          resolve({ missing: candidateUnavailable(error), output: '' });
          return;
        }
        resolve({ missing: false, output: stdout.trim() });
      },
    );
  });
}


function normalize(output) {
  if (!output || output === NO_ROOT_MARKER) {
    return '';
  }
  return output;
}


/**
 * Test seam: forget the memoized interpreter so the next
 * call rediscovers.
 */
export function resetWorkingPython() {
  workingPython = null;
}


/**
 * Nearest ancestor of `cwd` whose `.cowork-flow` entry is
 * a directory, or `null` when no such ancestor exists.
 * Mirrors the root resolution inside the Python protocol,
 * so a project without cowork-flow never pays for an
 * interpreter spawn at all.
 */
export async function findCoworkRoot(cwd) {
  let current = resolve(cwd);
  for (;;) {
    try {
      const entry = await stat(join(current, '.cowork-flow'));
      if (entry.isDirectory()) {
        return current;
      }
    } catch {
      // Missing or inaccessible — keep walking up.
    }
    const parent = dirname(current);
    if (parent === current) {
      return null;
    }
    current = parent;
  }
}


/**
 * Produce the `<workflow-state>` hook context block for a
 * workspace cwd. `full` selects the digest shape: true
 * (default) for the full contract block on
 * session-start-like refreshes, false for the single
 * fingerprint line on intra-turn refreshes. Empty string
 * means "contribute nothing" (no root, hooks disabled, no
 * usable interpreter, or a broken runtime).
 */
export async function runWorkflowState(cwd, full = true) {
  if (hooksDisabled() || !cwd) {
    return '';
  }
  const resolved = resolve(cwd);
  const cached = noRootCache.get(resolved);
  if (cached !== undefined && cached > Date.now()) {
    return '';
  }
  if ((await findCoworkRoot(resolved)) === null) {
    if (noRootCache.size > 1000) {
      noRootCache.clear();
    }
    noRootCache.set(resolved, Date.now() + NO_ROOT_TTL_MS);
    return '';
  }
  if (workingPython !== null) {
    const result = await tryPython(workingPython, cwd, full);
    if (!result.missing) {
      return normalize(result.output);
    }
    workingPython = null;
  }
  for (const candidate of discoverCandidates()) {
    const result = await tryPython(candidate, cwd, full);
    if (result.missing) {
      continue;
    }
    workingPython = candidate;
    return normalize(result.output);
  }
  // Nothing in the candidate list could run the protocol: contribute
  // nothing, but say why once — a Python below the floor (or none at
  // all) is a misconfiguration the session owner can fix, and total
  // silence hides it.
  process.stderr.write(
    'cowork-flow dsh hook: no Python 3.10+ interpreter found; skipping workflow-state injection\n'
  );
  return '';
}


const EDIT_TOOL_NAMES = new Set(['write', 'edit']);


/**
 * Path of the file a finished tool call edited, or '' for
 * anything else. DSH's fs tools expose `file_path`; other
 * tool surfaces are ignored.
 */
export function editedFilePath(exec) {
  const name = exec && typeof exec.name === 'string' ? exec.name : '';
  if (!EDIT_TOOL_NAMES.has(name)) {
    return '';
  }
  const args = exec && exec.arguments;
  const value = args && typeof args === 'object' ? args.file_path : null;
  return typeof value === 'string' && value.trim() ? value.trim() : '';
}


/**
 * Editor-phase scope check for one edited file. Returns the
 * single-line warning, or '' when there is nothing to say:
 * no root, no interpreter, no active task, a clean run, or
 * a timeout. Never throws.
 */
export async function runEditScopeCheck(cwd, filePath) {
  if (hooksDisabled() || !cwd || !filePath) {
    return '';
  }
  const resolved = resolve(cwd);
  if ((await findCoworkRoot(resolved)) === null) {
    return '';
  }
  const attempt = (candidate) => new Promise((resolvePromise) => {
    execFile(
      candidate.command,
      [...candidate.args, '-c', PYTHON_EDIT_SCOPE_PROTOCOL, cwd, filePath],
      EDIT_EXEC_OPTIONS,
      (error, stdout) => {
        if (error) {
          resolvePromise({ missing: candidateUnavailable(error), output: '' });
          return;
        }
        resolvePromise({ missing: false, output: stdout.trim() });
      },
    );
  });
  if (workingPython !== null) {
    const result = await attempt(workingPython);
    if (!result.missing) {
      return result.output;
    }
    workingPython = null;
  }
  for (const candidate of discoverCandidates()) {
    const result = await attempt(candidate);
    if (result.missing) {
      continue;
    }
    workingPython = candidate;
    return result.output;
  }
  return '';
}


/**
 * One identified user message carrying a plugin notice.
 * DSH's own createUserMessage lives in a package this
 * preset deliberately does not import, so the shape is
 * built here with node's uuid.
 */
function noticeMessage(text) {
  return {
    id: randomUUID(),
    role: 'user',
    content: [{ type: 'text', text }],
    source: {
      kind: 'plugin',
      plugin: 'cowork-flow',
      form: 'notice',
      summary: 'edit-scope',
    },
  };
}


/**
 * The working directory of the session an Agent drives.
 *
 * DSH's Agent exposes its Session, not a top-level `cwd` property: both the
 * 0.1.x and 0.2.x lines keep the directory on `session.header`, and the
 * host's own `{{cwd}}` prompt variable resolves it the same way. Reading
 * `agent.cwd` is always empty on a live Agent.
 */
function sessionCwd(agent) {
  return (agent && agent.session && agent.session.header && agent.session.header.cwd) || '';
}


export function apply(ctx) {
  // One cache entry per agent: { text, inflight, queued,
  // full }. `full` picks the digest shape for the next
  // refresh: true re-injects the contract block, false
  // repeats the fingerprint. Key: the live Agent.
  const states = new WeakMap();

  const refresh = (agent, full = true) => {
    const cwd = sessionCwd(agent);
    if (!cwd) {
      return;
    }
    let entry = states.get(agent);
    if (!entry) {
      entry = { text: '', inflight: false, queued: false };
      states.set(agent, entry);
    }
    entry.full = full;
    if (entry.inflight) {
      // A refresh arrived mid-flight; re-run once after it
      // settles so the latest on-disk state wins.
      entry.queued = true;
      return;
    }
    entry.inflight = true;
    runWorkflowState(cwd, entry.full)
      .then((text) => {
        entry.text = text;
      })
      .catch(() => {
        entry.text = '';
      })
      .finally(() => {
        entry.inflight = false;
        if (entry.queued) {
          entry.queued = false;
          refresh(agent, entry.full);
        }
      });
  };

  // Session-start warm-up. 0.2.0 renamed the event to `agent/created`
  // (payload `{ agent, source, signal? }` — same `payload.agent` shape), so
  // both names are subscribed and each DSH line keeps a warm-up path.
  ctx.on('agent/session-start', (payload) => refresh(payload && payload.agent, true));
  ctx.on('agent/created', (payload) => refresh(payload && payload.agent, true));
  ctx.on('agent/inbox/claimed', (payload) => refresh(payload && payload.agent, true));
  // Intra-turn refresh: a lifecycle command just settled, so
  // the next assembly sees the new state, not the stale
  // block. Only the fingerprint line is repeated.
  ctx.on('tools/result', (exec) => {
    const agent = exec && exec.agent;
    if (!agent || !isLifecycleCommand(exec && exec.arguments)) {
      return;
    }
    refresh(agent, false);
  });

  // Editor-phase scope check: the tool already ran, so this
  // only adds context for the next request and never blocks
  // the call. The waterfall awaits next() first.
  ctx.on('tools/post-execute', async (exec, _result, next) => {
    const downstream = await next();
    const agent = exec && exec.agent;
    const filePath = editedFilePath(exec);
    const cwd = sessionCwd(agent);
    if (!agent || !cwd || !filePath) {
      return downstream;
    }
    let warning = '';
    try {
      warning = await runEditScopeCheck(cwd, filePath);
    } catch {
      warning = '';
    }
    if (!warning) {
      return downstream;
    }
    const contexts = [
      noticeMessage(warning),
      ...((downstream && downstream.additionalContexts) || []),
    ];
    if (downstream && downstream.kind === 'block') {
      return { ...downstream, additionalContexts: contexts };
    }
    return { ...(downstream || { kind: 'accept' }), additionalContexts: contexts };
  });

  ctx.effect(() => ctx.systemPrompt.section({
    name: SECTION_NAME,
    order: SECTION_ORDER,
    text: (assembleContext) => {
      const agent = assembleContext && assembleContext.agent;
      const entry = agent ? states.get(agent) : undefined;
      return entry ? entry.text : '';
    },
  }), 'workflow-state.section()');
}
