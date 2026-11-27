import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { access, cp, mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';

import { apply, candidateUnavailable, editedFilePath, findCoworkRoot, isLifecycleCommand, resetWorkingPython, runEditScopeCheck, runWorkflowState } from '../presets/dsh/plugins/workflow-state.js';
import { removeHostSessionEnv, restoreHostSessionEnv } from './helpers/session-env.js';
import { packageRoot } from '../src/lib/paths.js';

// The hook's python child writes bytecode into the temp project
// (`.cowork-flow/scripts/**/__pycache__`) and can still hold it when the test
// ends: Windows refuses the unlink with EBUSY, and on POSIX a write racing the
// recursive rm can end it on ENOTEMPTY. Retry the transient lock instead of
// failing the test on it; anything else is a real error and rethrows.
async function removeDirWithRetries(dir, removeImpl = rm) {
  for (let attempt = 0; attempt < 20; attempt += 1) {
    try {
      await removeImpl(dir, { recursive: true, force: true });
      return;
    } catch (error) {
      if (!['EBUSY', 'EPERM', 'ENOTEMPTY'].includes(error?.code)) {
        throw error;
      }
      await new Promise((resolve) => setTimeout(resolve, 150));
    }
  }
  throw new Error(`cleanup of ${dir} is still blocked by a lock after 20 attempts`);
}

test('restoreHostSessionEnv returns the environment to its pre-scrub state', () => {
  const unrelatedKey = 'CFF_TEST_UNRELATED';
  const beforeHost = process.env.COWORK_FLOW_HOST;
  const beforeDsh = process.env.DSH_SESSION_ID;
  process.env[unrelatedKey] = 'kept';
  const saved = removeHostSessionEnv();
  try {
    process.env.COWORK_FLOW_HOST = 'test-created';
    process.env.DSH_SESSION_ID = 'test-created';
    restoreHostSessionEnv(saved);
    assert.equal(process.env.COWORK_FLOW_HOST, beforeHost);
    assert.equal(process.env.DSH_SESSION_ID, beforeDsh);
    // A non-host variable survives both the scrub and the restore.
    assert.equal(process.env[unrelatedKey], 'kept');
  } finally {
    restoreHostSessionEnv(saved);
    delete process.env[unrelatedKey];
  }
});


// The workflow runtime under the repository root is a gitignored live
// checkout (source-refresh), so CI checkouts do not have it. Every test that
// needs a real workflow project builds one from the committed template.
async function createWorkflowProject(t) {
  const dir = await mkdtemp(join(tmpdir(), 'cowork-flow-dsh-hook-'));
  t.after(async () => {
    await removeDirWithRetries(dir);
  });
  const workflow = join(dir, '.cowork-flow');
  await mkdir(workflow, { recursive: true });
  await cp(
    join(packageRoot, 'template', '.cowork-flow', 'scripts'),
    join(workflow, 'scripts'),
    { recursive: true }
  );
  await mkdir(join(workflow, 'spec', 'contracts'), { recursive: true });
  await mkdir(join(workflow, 'spec', 'runtime'), { recursive: true });
  await cp(
    join(
      packageRoot,
      'template',
      '.cowork-flow',
      'spec',
      'contracts',
      'workflow-state-templates.md'
    ),
    join(workflow, 'spec', 'contracts', 'workflow-state-templates.md')
  );
  await cp(
    join(
      packageRoot,
      'template',
      '.cowork-flow',
      'spec',
      'runtime',
      'contract-registry.json'
    ),
    join(workflow, 'spec', 'runtime', 'contract-registry.json')
  );
  return dir;
}


test("cleanup retries past a lock the plugin's python child can hold", async () => {
  const dir = await mkdtemp(join(tmpdir(), 'cowork-flow-dsh-hook-locked-'));
  await writeFile(join(dir, 'held.pyc'), 'bytecode', 'utf8');

  let attempts = 0;
  const flakyRemove = async (target, options) => {
    attempts += 1;
    if (attempts < 3) {
      const error = new Error('resource busy or locked');
      error.code = 'EBUSY';
      throw error;
    }
    return rm(target, options);
  };
  await removeDirWithRetries(dir, flakyRemove);
  assert.equal(attempts, 3);
  await assert.rejects(() => access(dir), { code: 'ENOENT' });

  // A failure that is not the transient lock does not wait: it rethrows on
  // the first attempt so a real error stays visible.
  let foreign = 0;
  await assert.rejects(
    () => removeDirWithRetries(dir, async () => {
      foreign += 1;
      const error = new Error('permission denied for another reason');
      error.code = 'EACCES';
      throw error;
    }),
    /permission denied for another reason/
  );
  assert.equal(foreign, 1);
});


test(
  'produces the workflow-state block for a cowork-flow root',
  async (t) => {
    const project = await createWorkflowProject(t);
    const text = await runWorkflowState(project);

    assert.match(text, /<workflow-state[^>]*>/);
    assert.match(text, /status="[a-z_]+"/);
    assert.match(text, /<cowork-runtime host="dsh"/);
    assert.match(text, /adapter="dsh\.preset\.systemPrompt"/);
  }
);


test('returns empty text outside a cowork-flow root', async (t) => {
  const dir = await mkdtemp(join(tmpdir(), 'cowork-flow-hook-noroot-'));
  t.after(async () => {
    await rm(dir, { recursive: true, force: true });
  });

  assert.equal(await runWorkflowState(dir), '');
});


test('honours the hook disable switches', async (t) => {
  const project = await createWorkflowProject(t);
  const previousHooks = process.env.COWORK_FLOW_HOOKS;
  const previousDisable = process.env.COWORK_FLOW_DISABLE_HOOKS;
  t.after(() => {
    restore('COWORK_FLOW_HOOKS', previousHooks);
    restore('COWORK_FLOW_DISABLE_HOOKS', previousDisable);
  });

  process.env.COWORK_FLOW_HOOKS = '0';
  assert.equal(await runWorkflowState(project), '');

  delete process.env.COWORK_FLOW_HOOKS;
  process.env.COWORK_FLOW_DISABLE_HOOKS = '1';
  assert.equal(await runWorkflowState(project), '');

  function restore(name, value) {
    if (value === undefined) {
      delete process.env[name];
    } else {
      process.env[name] = value;
    }
  }
});


test('candidateUnavailable keeps the discovery verdict for each failure shape', () => {
  // ENOENT and exit code 3 are "this candidate cannot run the protocol".
  assert.equal(candidateUnavailable({ code: 'ENOENT' }), true);
  assert.equal(candidateUnavailable({ code: 3 }), true);
  // Any other non-zero exit means the interpreter ran: the candidate counts
  // as working and the runtime's empty answer stands (see the degrade test).
  assert.equal(candidateUnavailable({ code: 1 }), false);
  // Timeouts decide nothing about availability.
  assert.equal(candidateUnavailable({ code: 'ETIMEDOUT', killed: true }), false);
});


test('degrades to empty text when the protocol fails', async (t) => {
  const project = await createWorkflowProject(t);
  const previousPython = process.env.COWORK_FLOW_PYTHON;
  t.after(() => {
    restore('COWORK_FLOW_PYTHON', previousPython);
    resetWorkingPython();
  });

  // node exists wherever these tests run, but `node -c <python source>` exits
  // non-zero — an interpreter that runs yet fails the protocol. The hook must
  // treat that as "contribute nothing", not as a missing interpreter.
  resetWorkingPython();
  process.env.COWORK_FLOW_PYTHON = process.execPath;
  assert.equal(await runWorkflowState(project), '');

  function restore(name, value) {
    if (value === undefined) {
      delete process.env[name];
    } else {
      process.env[name] = value;
    }
  }
});


// The block carries CJK copy (task titles and status lines), so a console
// whose ANSI codepage cannot encode it makes print() raise. The CI runner's
// cp1252 console hit exactly that, and the hook read the traceback as
// "interpreter ran, protocol failed" and injected nothing. stdout must be
// UTF-8 no matter what the console claims.
test('prints the block under a console encoding that cannot carry it', async (t) => {
  const project = await createWorkflowProject(t);
  const previousEncoding = process.env.PYTHONIOENCODING;
  t.after(() => {
    restore('PYTHONIOENCODING', previousEncoding);
    resetWorkingPython();
  });

  process.env.PYTHONIOENCODING = 'ascii';
  resetWorkingPython();

  assert.match(await runWorkflowState(project), /<workflow-state[^>]*>/);

  function restore(name, value) {
    if (value === undefined) {
      delete process.env[name];
    } else {
      process.env[name] = value;
    }
  }
});


test('skips the interpreter entirely outside a cowork-flow root', async (t) => {
  const dir = await mkdtemp(join(tmpdir(), 'cowork-flow-hook-noroot-'));
  const marker = join(dir, 'ran-marker');
  const stub = join(dir, 'python-stub.sh');
  const previousPython = process.env.COWORK_FLOW_PYTHON;
  const previousMarker = process.env.COWORK_MARKER;
  t.after(async () => {
    await rm(dir, { recursive: true, force: true });
    restore('COWORK_FLOW_PYTHON', previousPython);
    restore('COWORK_MARKER', previousMarker);
    resetWorkingPython();
  });

  // A stub interpreter that records every invocation. The JS-side root
  // pre-check must short-circuit before any interpreter is discovered, so
  // the marker never exists.
  await writeFile(stub, '#!/bin/sh\nprintf x > "$COWORK_MARKER"\n', { mode: 0o755 });
  process.env.COWORK_FLOW_PYTHON = stub;
  process.env.COWORK_MARKER = marker;
  resetWorkingPython();

  assert.equal(await runWorkflowState(join(dir, 'sub')), '');
  // Second call exercises the negative cache; still no interpreter.
  assert.equal(await runWorkflowState(join(dir, 'sub')), '');
  await assert.rejects(access(marker));

  function restore(name, value) {
    if (value === undefined) {
      delete process.env[name];
    } else {
      process.env[name] = value;
    }
  }
});

test(
  'skips a discovered interpreter below the protocol floor for the next candidate',
  { skip: process.platform === 'win32' ? 'stub interpreters need a POSIX shell' : false },
  async (t) => {
    // The protocol's own guard exits 3 when the interpreter is below the
    // floor; the shim must read that like a missing binary and try the next
    // candidate, not contribute nothing.
    const project = await createWorkflowProject(t);
    const dir = await mkdtemp(join(tmpdir(), 'cowork-flow-dsh-floor-'));
    const names = ['COWORK_FLOW_PYTHON', 'PYTHON'];
    const previousEnv = Object.fromEntries(names.map((name) => [name, process.env[name]]));
    const previousPath = process.env.PATH;
    t.after(async () => {
      await rm(dir, { recursive: true, force: true });
      for (const [name, value] of Object.entries(previousEnv)) {
        if (value === undefined) {
          delete process.env[name];
        } else {
          process.env[name] = value;
        }
      }
      process.env.PATH = previousPath;
      resetWorkingPython();
    });

    // A `python3` that exits with the floor guard's code, and a `python` that
    // delegates to the real interpreter: the rendered digest proves the
    // fall-through.
    const real = execFileSync('which', ['python3']).toString().trim();
    await writeFile(join(dir, 'python3'), '#!/bin/sh\nexit 3\n', { mode: 0o755 });
    await writeFile(join(dir, 'python'), `#!/bin/sh\nexec ${real} "$@"\n`, { mode: 0o755 });
    for (const name of names) {
      delete process.env[name];
    }
    process.env.PATH = `${dir}:${previousPath || ''}`;
    resetWorkingPython();

    assert.match(await runWorkflowState(project), /<workflow-state/);
  }
);


test('findCoworkRoot climbs to the nearest cowork-flow root', async (t) => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-root-'));
  const outside = await mkdtemp(join(tmpdir(), 'cowork-flow-outside-'));
  t.after(async () => {
    await rm(root, { recursive: true, force: true });
    await rm(outside, { recursive: true, force: true });
  });

  await mkdir(join(root, '.cowork-flow'), { recursive: true });
  await mkdir(join(root, 'a', 'b'), { recursive: true });

  assert.equal(await findCoworkRoot(join(root, 'a', 'b')), root);
  assert.equal(await findCoworkRoot(root), root);
  assert.equal(await findCoworkRoot(outside), null);
});


test('isLifecycleCommand recognises workflow lifecycle invocations', () => {
  assert.equal(
    isLifecycleCommand('cd E:\\proj && ./.cowork-flow/run task next --json'),
    true,
  );
  assert.equal(
    isLifecycleCommand({ command: './.cowork-flow/run subagent bind rtx-1 key-1' }),
    true,
  );
  assert.equal(
    isLifecycleCommand('.cowork-flow\\run.cmd task next --run'),
    true,
  );
  assert.equal(isLifecycleCommand('python tests/demo.py'), false);
  assert.equal(isLifecycleCommand('git status --short'), false);
  assert.equal(isLifecycleCommand(''), false);
  assert.equal(isLifecycleCommand(undefined), false);
  assert.equal(isLifecycleCommand(null), false);
  assert.equal(isLifecycleCommand(42), false);
});

function agentAt(cwd) {
  return { session: { header: { cwd } } };
}


function createFakeCtx() {
  const handlers = new Map();
  let section;
  const ctx = {
    on(event, handler) {
      handlers.set(event, handler);
    },
    effect(run) {
      run();
    },
    systemPrompt: {
      section(definition) {
        section = definition;
      }
    }
  };
  return { ctx, handlers, section: () => section };
}


async function waitFor(check, label) {
  for (let attempt = 0; attempt < 100; attempt += 1) {
    if (check()) {
      return;
    }
    await new Promise((resolve) => { setTimeout(resolve, 50); });
  }
  throw new Error('timed out waiting for ' + label);
}


test('apply wires every refresh event and registers the workflow-state section', () => {
  const { ctx, handlers, section } = createFakeCtx();

  apply(ctx);

  // Both start-event names are wired on purpose: 0.2.0 renamed
  // `agent/session-start` to `agent/created`, and each DSH line only emits
  // one of them.
  assert.deepEqual(
    [...handlers.keys()].sort(),
    [
      'agent/created',
      'agent/inbox/claimed',
      'agent/session-start',
      'tools/post-execute',
      'tools/result'
    ]
  );
  const definition = section();
  assert.equal(definition.name, 'cowork-flow-workflow-state');
  assert.equal(definition.order, 1000);
  // No agent has been refreshed yet, so prompt assembly must get an empty
  // section instead of an exception.
  assert.equal(definition.text({ agent: agentAt(process.cwd()) }), '');
  assert.equal(definition.text(undefined), '');
});


test('apply degrades silently when the session cwd is not a cowork-flow root', async (t) => {
  const dir = await mkdtemp(join(tmpdir(), 'cowork-flow-dsh-plain-'));
  t.after(async () => {
    await rm(dir, { recursive: true, force: true });
  });
  const { ctx, handlers, section } = createFakeCtx();
  apply(ctx);
  const agent = agentAt(dir);

  handlers.get('agent/session-start')({ agent });
  await new Promise((resolve) => { setTimeout(resolve, 300); });

  assert.equal(section().text({ agent }), '');
});


test(
  'a session refresh replaces the cached block instead of accumulating',
  async (t) => {
    const project = await createWorkflowProject(t);
    const { ctx, handlers, section } = createFakeCtx();
    apply(ctx);
    const agent = agentAt(project);
    const sessionStart = handlers.get('agent/session-start');

    sessionStart({ agent });
    await waitFor(() => section().text({ agent }) !== '', 'first workflow-state block');
    const first = section().text({ agent });
    assert.match(first, /<cowork-runtime host="dsh"/);

    sessionStart({ agent });
    await new Promise((resolve) => { setTimeout(resolve, 500); });
    const second = section().text({ agent });

    // The refresh replaces the cached text; a regression that appends would
    // leave two blocks in the next prompt assembly.
    assert.equal((second.match(/<workflow-state/g) ?? []).length, 1);
    assert.match(second, /<cowork-runtime host="dsh"/);
  }
);


test('hook reads the session header cwd, not a legacy agent.cwd property', async (t) => {
  const project = await createWorkflowProject(t);
  const { ctx, handlers, section } = createFakeCtx();
  apply(ctx);
  const sessionStart = handlers.get('agent/session-start');

  // Older tests mocked `{ agent: { cwd } }`; DSH's live Agent has no such
  // property, so that shape must stay inert rather than masking the bug.
  const legacy = { cwd: project };
  sessionStart({ agent: legacy });
  await new Promise((resolve) => { setTimeout(resolve, 300); });
  assert.equal(section().text({ agent: legacy }), '');

  const agent = agentAt(project);
  sessionStart({ agent });
  await waitFor(() => section().text({ agent }) !== '', 'workflow-state from session header cwd');
  assert.match(section().text({ agent }), /<workflow-state/);
});


// A project with one in-progress task, a single-file whitelist, and the main
// plus subagent session bindings the scope check reads.
async function createScopeProject(t) {
  const dir = await createWorkflowProject(t);
  const taskDir = join(dir, '.cowork-flow', 'tasks', '09-01-demo');
  await mkdir(taskDir, { recursive: true });
  await writeFile(
    join(taskDir, 'task.json'),
    JSON.stringify({ status: 'in_progress' }) + '\n',
    'utf8'
  );
  await writeFile(
    join(taskDir, 'implement.jsonl'),
    JSON.stringify({ file: 'src/child.py', type: 'file' }) + '\n',
    'utf8'
  );
  const sessions = join(dir, '.cowork-flow', '.runtime', 'sessions');
  await mkdir(sessions, { recursive: true });
  for (const [key, scope] of [['dsh_s1', 'main'], ['dsh_child', 'subagent']]) {
    await writeFile(
      join(sessions, `${key}.json`),
      JSON.stringify({
        active_task_path: '.cowork-flow/tasks/09-01-demo',
        scope,
        last_seen_at: '2026-09-08T00:00:00+00:00'
      }) + '\n',
      'utf8'
    );
  }
  return dir;
}


// A real DSH session renders the workflow state at session start (15s budget)
// before any edit, so the edit-scope check never pays Python's cold-start
// compile. Reproduce that order here: without the warm-up the first timed
// check can exceed its own 2.5s timeout under parallel test load and get
// dropped, which turns the scope assertions into a flake.
async function warmScopeProject(project) {
  resetWorkingPython();
  assert.match(await runWorkflowState(project), /<workflow-state/);
}


const SCOPE_WARNING = (path) =>
  `⚠️ ${path} is outside the task's declared scope. ` +
  "If intended, declare it in the task's `implement.jsonl` (agent-mutable) " +
  'or revert the edit.';


test('editedFilePath reads only fs edit tools carrying a file path', () => {
  assert.equal(editedFilePath({ name: 'write', arguments: { file_path: 'src/a.py' } }), 'src/a.py');
  assert.equal(editedFilePath({ name: 'edit', arguments: { file_path: '  src/a.py ' } }), 'src/a.py');
  assert.equal(editedFilePath({ name: 'bash', arguments: { file_path: 'src/a.py' } }), '');
  assert.equal(editedFilePath({ name: 'write', arguments: {} }), '');
  assert.equal(editedFilePath(undefined), '');
});


test('runEditScopeCheck reports an out-of-scope edit and stays silent otherwise', async (t) => {
  const project = await createScopeProject(t);
  const saved = removeHostSessionEnv();
  t.after(() => {
    restoreHostSessionEnv(saved);
    resetWorkingPython();
  });

  process.env.DSH_SESSION_ID = 's1';
  await warmScopeProject(project);
  assert.equal(
    await runEditScopeCheck(project, 'src/outside.py'),
    SCOPE_WARNING('src/outside.py')
  );
  assert.equal(await runEditScopeCheck(project, 'src/child.py'), '');
  assert.equal(await runEditScopeCheck(project, ''), '');

  // A delegated session follows its own slice, so the advisory stays silent
  // there (same rule as zcode's PostToolUse short path).
  process.env.DSH_SESSION_ID = 'child';
  assert.equal(await runEditScopeCheck(project, 'src/outside.py'), '');
});


test('apply merges the edit-scope notice into the finished tool result', async (t) => {
  const project = await createScopeProject(t);
  const saved = removeHostSessionEnv();
  t.after(() => {
    restoreHostSessionEnv(saved);
    resetWorkingPython();
  });
  process.env.DSH_SESSION_ID = 's1';
  await warmScopeProject(project);

  const { ctx, handlers } = createFakeCtx();
  apply(ctx);
  const postExecute = handlers.get('tools/post-execute');
  assert.equal(typeof postExecute, 'function');

  // Non-edit tools never spawn the checker, and the downstream decision rides
  // through untouched.
  const untouched = await postExecute(
    { agent: agentAt(project), name: 'bash', arguments: {} },
    null,
    async () => ({ kind: 'accept', additionalContexts: [{ id: 'downstream' }] })
  );
  assert.deepEqual(untouched, { kind: 'accept', additionalContexts: [{ id: 'downstream' }] });

  // The legacy `{ agent: { cwd } }` shape has no session working directory, so
  // the scope checker must stay inert; the downstream decision is untouched.
  const legacy = await postExecute(
    { agent: { cwd: project }, name: 'write', arguments: { file_path: 'src/outside.py' } },
    null,
    async () => ({ kind: 'accept', additionalContexts: [{ id: 'downstream' }] })
  );
  assert.deepEqual(legacy, { kind: 'accept', additionalContexts: [{ id: 'downstream' }] });

  // An out-of-scope edit adds one plugin notice ahead of the downstream
  // contexts; the downstream result itself is preserved.
  const result = await postExecute(
    { agent: agentAt(project), name: 'write', arguments: { file_path: 'src/outside.py' } },
    null,
    async () => ({ kind: 'accept', additionalContexts: [{ id: 'downstream' }] })
  );
  assert.equal(result.kind, 'accept');
  assert.equal(result.additionalContexts.length, 2);
  assert.equal(result.additionalContexts[1].id, 'downstream');
  const notice = result.additionalContexts[0];
  assert.equal(notice.role, 'user');
  assert.equal(notice.source.summary, 'edit-scope');
  assert.equal(notice.content[0].text, SCOPE_WARNING('src/outside.py'));
});

