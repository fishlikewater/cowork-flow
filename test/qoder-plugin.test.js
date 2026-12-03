import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { access, cp, mkdir, mkdtemp, readdir, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { test } from 'node:test';

import { runInstallQoderPlugin } from '../src/commands/install-qoder-plugin.js';
import { readPackageInfo } from '../src/lib/package-info.js';
import { templateRoot } from '../src/lib/paths.js';
import { readPluginMetadata } from '../src/lib/plugin-metadata.js';
import { scrubHostSessionEnv } from './helpers/session-env.js';

const PLUGIN_KEY = 'cowork-flow@cowork-flow-local';
const FOREIGN_PLUGIN_KEY = 'someone-else@their-market';

const pluginRoot = join(templateRoot, '..', 'presets', 'qoder');
const SHIM = join(pluginRoot, 'hooks', 'inject-context.mjs');
const FIXED_AGENTS = ['cowork-check', 'cowork-implement', 'cowork-research'];
const USER_AGENT_MARKER = '<!-- cowork-flow-managed: qoder user agent -->';


function userAgentPath(home, name) {
  return join(home, 'agents', `${name}.md`);
}

async function readJson(path) {
  return JSON.parse(await readFile(path, 'utf8'));
}

function runShim(input, cwd, extraEnv = {}) {
  // The current Node binary runs the shim; the shim itself locates a Python
  // interpreter for the project runtime, so the test must not pre-resolve one.
  return spawnSync(process.execPath, [SHIM], {
    cwd,
    input: `${JSON.stringify(input)}\n`,
    encoding: 'utf8',
    env: {
      ...scrubHostSessionEnv(process.env),
      ...extraEnv,
      COWORK_FLOW_CONTEXT_ID: '',
      COWORK_FLOW_RUNTIME_CONTEXT_ID: '',
      QODER_PROJECT_DIR: '',
      QODER_WORKING_DIR: ''
    }
  });
}

async function makeProject(root) {
  await mkdir(join(root, '.cowork-flow'), { recursive: true });
  await cp(join(templateRoot, '.cowork-flow', 'scripts'), join(root, '.cowork-flow', 'scripts'), {
    recursive: true
  });
}

test('qoder hook config runs the plugin shim for every declared event', async () => {
  const hooksConfig = await readJson(join(pluginRoot, 'hooks', 'hooks.json'));

  for (const eventName of ['SessionStart', 'UserPromptSubmit', 'PostToolUse']) {
    const entries = hooksConfig.hooks[eventName];
    assert.ok(Array.isArray(entries) && entries.length >= 1, `${eventName} declared`);
    for (const group of entries) {
      for (const hook of group.hooks) {
        // Exec form (command + args) is the only shape that survives a Windows
        // default shell, where ${VAR} would never be expanded by the shell.
        // `node` matches the zcode plugin shape; the shim locates Python for
        // the project runtime instead of the host resolving `python` itself.
        assert.equal(hook.type, 'command');
        assert.equal(hook.command, 'node');
        assert.deepEqual(hook.args, ['${QODER_PLUGIN_ROOT}/hooks/inject-context.mjs']);
        assert.ok(hook.timeout >= 1 && hook.timeout <= 30, `${eventName} must stay bounded`);
      }
    }
  }
  // The edit-phase scope advisory is matcher-bounded to the tools Qoder
  // exposes; a wider matcher would spawn the shim on unrelated tool calls.
  assert.deepEqual(
    hooksConfig.hooks.PostToolUse.map((entry) => entry.matcher),
    ['Edit|Write']
  );
});

test('qoder plugin manifest declares only components that ship', async () => {
  const manifest = await readJson(join(pluginRoot, '.qoder-plugin', 'plugin.json'));
  const pkg = await readJson(join(templateRoot, '..', 'package.json'));
  const metadata = await readPluginMetadata();

  assert.equal(manifest.name, 'cowork-flow');
  assert.equal(
    manifest.version,
    pkg.version,
    'a stale manifest version makes the installed plugin disagree with its cache directory'
  );
  // The host rejects a path without the "./" prefix, and `agents` takes ".md"
  // file paths only — a directory there fails the manifest parse and the host
  // drops the whole plugin. The agents directory is discovered by convention.
  assert.equal(manifest.hooks, './hooks/hooks.json');
  assert.equal(manifest.agents, undefined);
  // The payload carries bootstrap guidance only; project Skills still ship with
  // the project copy (init/sync). Qoder enumerates the project and payload Skill
  // roots, so payload Skill names must stay disjoint from template/skills/.
  assert.equal(manifest.skills, './skills/');
  // commands/settings are declared by nothing here: no commands/ dir ships, and
  // Qoder ignores every settings key except `agent`.
  assert.equal(manifest.commands, undefined);
  assert.equal(manifest.settings, undefined);
  // Identity fields the qoder manifest schema supports (SDK bundle: name,
  // version, displayName, description, author, homepage, repository, license,
  // keywords). It has no icon field, so none is declared.
  assert.equal(manifest.displayName, metadata.displayName);
  assert.equal(manifest.homepage, metadata.homepage);
  assert.equal(manifest.repository, metadata.repository);
  assert.deepEqual(manifest.keywords, metadata.keywords);
  assert.equal(manifest.icon, undefined);
  assert.equal(manifest.logo, undefined);

  await readFile(join(pluginRoot, 'hooks', 'hooks.json'), 'utf8');
  for (const agent of FIXED_AGENTS) {
    await readFile(join(pluginRoot, 'agents', `${agent}.md`), 'utf8');
  }
});

test('qoder fixed agents bind tools, block nested dispatch, and skip mode claims', async () => {
  for (const agent of FIXED_AGENTS) {
    const text = await readFile(join(pluginRoot, 'agents', `${agent}.md`), 'utf8');

    assert.match(text, new RegExp(`^name: ${agent}$`, 'm'));
    assert.match(text, /^description: \S.{20,}$/m);
    assert.match(text, /^disallowedTools: \[Agent\]$/m);
    assert.match(text, /^background: true$/m);
    assert.doesNotMatch(text, /^tools:.*\bAgent\b.*$/m);
    // A subagent cannot make itself stricter than a permissive parent session,
    // so declaring a mode here would only look like a guarantee.
    assert.doesNotMatch(text, /^permissionMode:/m);
    assert.doesNotMatch(text, /^model:/m);

    for (const [, skillName] of text.matchAll(/\.agents\/skills\/([^/]+)\/SKILL\.md/g)) {
      await readFile(join(templateRoot, 'skills', skillName, 'SKILL.md'), 'utf8');
    }
    assert.match(text, /\.agents\/skills\/agent-dispatch\/SKILL\.md/);
    assert.doesNotMatch(text, /\.cowork-flow\/skills/);
  }
});

test('qoder shim renders the project workflow state through the project runtime', async () => {
  const project = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-hook-'));
  try {
    await makeProject(project);
    const result = runShim(
      { hook_event_name: 'SessionStart', cwd: project, session_id: 's1' },
      project
    );

    assert.equal(result.status, 0, result.stderr);
    assert.equal(result.stderr, '');
    const payload = JSON.parse(result.stdout);
    const envelope = payload.hookSpecificOutput;
    assert.equal(envelope.hookEventName, 'SessionStart');
    assert.match(envelope.additionalContext, /<workflow-state status="no_task"/);
    assert.match(envelope.additionalContext, /host="qoder" adapter="qoder\.hooks"/);
    // The generic `session_id` must resolve through the declared host into the
    // qoder-prefixed context key, which is what the CLI side re-uses to bind.
    assert.match(envelope.additionalContext, /session="qoder_s1"/);
    // Qoder shows a hook's top-level systemMessage to the user; it is the only
    // trace of an injection, since the injected context itself stays silent.
    assert.equal(payload.systemMessage, 'cowork-flow: 工作流状态已注入 · status=no_task');
  } finally {
    await rm(project, { recursive: true, force: true });
  }
});

test('qoder shim skips an interpreter below the Python floor', async () => {
  // The launcher requires Python 3.10+ and the shim reuses that floor: a
  // COWORK_FLOW_PYTHON that starts but cannot run the check (Node here) is
  // skipped like a missing binary, so the next candidate still renders.
  const project = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-floor-'));
  try {
    await makeProject(project);
    const result = runShim(
      { hook_event_name: 'SessionStart', cwd: project, session_id: 's1' },
      project,
      { COWORK_FLOW_PYTHON: process.execPath }
    );

    assert.equal(result.status, 0, result.stderr);
    const envelope = JSON.parse(result.stdout).hookSpecificOutput;
    assert.match(envelope.additionalContext, /<workflow-state status="no_task"/);
  } finally {
    await rm(project, { recursive: true, force: true });
  }
});

test('qoder shim stays silent outside a cowork-flow project', async () => {
  const loose = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-loose-'));
  try {
    const result = runShim(
      { hook_event_name: 'SessionStart', cwd: loose, session_id: 's1' },
      loose
    );

    assert.equal(result.status, 0, result.stderr);
    assert.equal(result.stdout.trim(), '');
  } finally {
    await rm(loose, { recursive: true, force: true });
  }
});

test('qoder shim fails open when the project runtime rejects the host', async () => {
  // A project whose runtime predates the qoder adapter exits 2 on argparse,
  // and Qoder refuses the prompt on a non-zero hook exit. The shim absorbs
  // that: evidence on stderr, exit 0, nothing injected.
  const project = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-stale-'));
  try {
    const hostDir = join(project, '.cowork-flow', 'scripts', 'adapters', 'host');
    await mkdir(hostDir, { recursive: true });
    await writeFile(
      join(hostDir, 'inject.py'),
      [
        'import sys',
        'sys.stderr.write("usage: inject.py [-h] --host {claude-code,codex,dsh,kimi-code,zcode}\\n")',
        'sys.stderr.write("inject.py: error: argument --host: invalid choice: \'qoder\'\\n")',
        'sys.exit(2)',
        ''
      ].join('\n'),
      'utf8'
    );

    const result = runShim(
      { hook_event_name: 'UserPromptSubmit', cwd: project, session_id: 's1' },
      project
    );

    assert.equal(result.status, 0, result.stderr);
    assert.equal(result.stdout.trim(), '');
    assert.match(result.stderr, /invalid choice: 'qoder'/);
    assert.match(result.stderr, /exited 2/);
  } finally {
    await rm(project, { recursive: true, force: true });
  }
});

async function withQoderHome(home, run) {
  // A Qoder CN host exports its own config dir into the shell; clear every
  // explicit Qoder home so this fixture never reaches the real ~/.qoder-cn.
  const keys = [
    'QODER_CONFIG_DIR',
    'QODERCN_CONFIG_DIR',
    'QODER_CONFIG_DIR_NAME',
    'QODERCN_CONFIG_DIR_NAME'
  ];
  const previous = new Map(keys.map((key) => [key, process.env[key]]));
  for (const key of keys) delete process.env[key];
  process.env.QODER_CONFIG_DIR = home;
  try {
    return await run();
  } finally {
    for (const [key, value] of previous) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
  }
}

const QODER_ENV_KEYS = [
  'HOME',
  'USERPROFILE',
  'QODER_CONFIG_DIR',
  'QODERCN_CONFIG_DIR',
  'QODER_CONFIG_DIR_NAME',
  'QODERCN_CONFIG_DIR_NAME'
];

// Discovery reads the user home, so these tests point USERPROFILE/HOME at a
// temp root instead of the developer's real `~/.qoder*` directories.
async function withQoderEnv(overrides, run) {
  const previous = new Map(QODER_ENV_KEYS.map((key) => [key, process.env[key]]));
  for (const key of QODER_ENV_KEYS) delete process.env[key];
  Object.assign(process.env, overrides);
  try {
    return await run();
  } finally {
    for (const [key, value] of previous) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
  }
}

async function seedEditionHome(root, name) {
  const home = join(root, name);
  await mkdir(join(home, 'plugins'), { recursive: true });
  await writeFile(
    join(home, 'settings.json'),
    JSON.stringify({ enabledPlugins: {} }, null, 2) + '\n',
    'utf8'
  );
  return home;
}

async function captureConsole(fn) {
  const lines = [];
  const original = console.log;
  console.log = (...args) => {
    lines.push(args.join(' '));
  };
  try {
    await fn();
  } finally {
    console.log = original;
  }
  return lines.join('\n');
}

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

async function seedQoderHome() {
  const home = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-home-'));
  const foreignInstall = join(home, 'plugins', 'cache', 'their-market', 'someone-else', '1.0.0');
  await mkdir(foreignInstall, { recursive: true });
  await writeFile(
    join(home, 'plugins', 'installed_plugins_v2.json'),
    JSON.stringify({
      version: 2,
      plugins: {
        [FOREIGN_PLUGIN_KEY]: [
          { scope: 'user', installPath: foreignInstall, version: '1.0.0', userVisible: false }
        ]
      },
      futureField: { mustSurvive: true }
    }, null, 2) + '\n',
    'utf8'
  );
  await writeFile(
    join(home, 'settings.json'),
    JSON.stringify({
      enabledPlugins: { [FOREIGN_PLUGIN_KEY]: true },
      mcpServers: { docs: { command: './scripts/docs-mcp' } },
      providers: [{ id: 'keep-me' }]
    }, null, 2) + '\n',
    'utf8'
  );
  return { home, foreignInstall };
}

async function installTargets(home) {
  const { version } = await readPackageInfo();
  const cacheRoot = join(home, 'plugins', 'cache', 'cowork-flow-local', 'cowork-flow');
  return { version, cacheRoot, installPath: join(cacheRoot, version) };
}

test('install-qoder-plugin writes payload, registry entry and enable flag', async () => {
  const { home } = await seedQoderHome();
  try {
    await withQoderHome(home, () => runInstallQoderPlugin([]));
    const { version, installPath } = await installTargets(home);

    assert.equal(
      (await readJson(join(installPath, '.qoder-plugin', 'plugin.json'))).version,
      version,
      'the installed manifest must agree with its cache directory name'
    );
    await readFile(join(installPath, 'hooks', 'hooks.json'), 'utf8');
    for (const agent of FIXED_AGENTS) {
      const userAgent = await readFile(join(home, 'agents', `${agent}.md`), 'utf8');
      assert.match(userAgent, /cowork-flow-managed: qoder user agent/);
      assert.match(userAgent, /^background: true$/m);
    }
    await assert.rejects(
      access(join(installPath, 'agents')),
      'the plugin cache must not expose a namespaced agents directory'
    );
    const payloadSkills = join(installPath, 'skills');
    await readFile(join(payloadSkills, 'cowork-flow-bootstrap', 'SKILL.md'), 'utf8');
    for (const name of await readdir(payloadSkills)) {
      await assert.rejects(
        access(join(templateRoot, 'skills', name)),
        `payload Skill ${name} must not shadow a project Skill`
      );
    }

    const registry = await readJson(join(home, 'plugins', 'installed_plugins_v2.json'));
    const entries = registry.plugins[PLUGIN_KEY];
    assert.equal(entries.length, 1);
    assert.equal(entries[0].installPath, installPath);
    assert.equal(entries[0].version, version);
    assert.equal(entries[0].scope, 'user');

    const settings = await readJson(join(home, 'settings.json'));
    assert.equal(settings.enabledPlugins[PLUGIN_KEY], true);
  } finally {
    await rm(home, { recursive: true, force: true });
  }
});

test('install-qoder-plugin is idempotent and never touches foreign plugin state', async () => {
  const { home } = await seedQoderHome();
  try {
    const registryPath = join(home, 'plugins', 'installed_plugins_v2.json');
    const settingsPath = join(home, 'settings.json');
    const registryBefore = await readFile(registryPath, 'utf8');
    const settingsBefore = await readFile(settingsPath, 'utf8');

    await withQoderHome(home, () => runInstallQoderPlugin([]));
    await withQoderHome(home, () => runInstallQoderPlugin(['--force']));

    const registry = JSON.parse(await readFile(registryPath, 'utf8'));
    const settings = JSON.parse(await readFile(settingsPath, 'utf8'));

    assert.deepEqual(
      registry.plugins[FOREIGN_PLUGIN_KEY],
      JSON.parse(registryBefore).plugins[FOREIGN_PLUGIN_KEY]
    );
    assert.deepEqual(registry.futureField, { mustSurvive: true });
    assert.equal(registry.plugins[PLUGIN_KEY].length, 1, 'no duplicate registry entries');
    assert.deepEqual(settings.enabledPlugins[FOREIGN_PLUGIN_KEY], true);
    assert.deepEqual(settings.mcpServers, { docs: { command: './scripts/docs-mcp' } });
    assert.deepEqual(settings.providers, [{ id: 'keep-me' }]);
    assert.equal(
      JSON.parse(settingsBefore).enabledPlugins[FOREIGN_PLUGIN_KEY],
      settings.enabledPlugins[FOREIGN_PLUGIN_KEY]
    );
  } finally {
    await rm(home, { recursive: true, force: true });
  }
});

test('install-qoder-plugin refuses to overwrite a healthy install without --force', async () => {
  const { home } = await seedQoderHome();
  try {
    await withQoderHome(home, () => runInstallQoderPlugin([]));
    const { installPath } = await installTargets(home);
    const marker = join(installPath, '.qoder-plugin', 'user-edit.md');
    await writeFile(marker, 'user kept\n', 'utf8');

    await withQoderHome(home, () => runInstallQoderPlugin([]));

    assert.equal(await readFile(marker, 'utf8'), 'user kept\n');
    await withQoderHome(home, () => runInstallQoderPlugin(['--force']));
    await assert.rejects(access(marker), 'a forced reinstall must restore the shipped payload');
  } finally {
    await rm(home, { recursive: true, force: true });
  }
});

test('install-qoder-plugin repairs a payload without registry state', async () => {
  const { home } = await seedQoderHome();
  try {
    const { installPath } = await installTargets(home);
    await mkdir(installPath, { recursive: true });
    const staleMarker = join(installPath, 'stale-half-copy.txt');
    await writeFile(staleMarker, 'half copy\n', 'utf8');

    await withQoderHome(home, () => runInstallQoderPlugin([]));

    const registry = await readJson(join(home, 'plugins', 'installed_plugins_v2.json'));
    assert.equal(registry.plugins[PLUGIN_KEY].length, 1);
    assert.equal(registry.plugins[PLUGIN_KEY][0].installPath, installPath);
    const settings = await readJson(join(home, 'settings.json'));
    assert.equal(settings.enabledPlugins[PLUGIN_KEY], true);
    await assert.rejects(access(staleMarker), 'the repaired install must replace the half copy');
    await readFile(join(installPath, '.qoder-plugin', 'plugin.json'), 'utf8');
  } finally {
    await rm(home, { recursive: true, force: true });
  }
});

test('a failed payload copy leaves registry and settings untouched', async () => {
  const home = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-blocked-'));
  try {
    // `plugins` as a regular file makes every payload path underneath
    // uncreatable, which is where an install must stop before advertising it.
    await writeFile(join(home, 'plugins'), 'not a directory', 'utf8');
    await writeFile(join(home, 'settings.json'), '{}', 'utf8');

    await assert.rejects(() => withQoderHome(home, () => runInstallQoderPlugin([])));

    assert.equal(await readFile(join(home, 'settings.json'), 'utf8'), '{}');
    assert.equal(await readFile(join(home, 'plugins'), 'utf8'), 'not a directory');
  } finally {
    await rm(home, { recursive: true, force: true });
  }
});

test('install-qoder-plugin dry-run writes nothing', async () => {
  const { home } = await seedQoderHome();
  try {
    const registryPath = join(home, 'plugins', 'installed_plugins_v2.json');
    const settingsPath = join(home, 'settings.json');
    const registryBefore = await readFile(registryPath, 'utf8');
    const settingsBefore = await readFile(settingsPath, 'utf8');
    const { cacheRoot } = await installTargets(home);

    await withQoderHome(home, () => runInstallQoderPlugin(['--dry-run']));

    assert.equal(await readFile(registryPath, 'utf8'), registryBefore);
    assert.equal(await readFile(settingsPath, 'utf8'), settingsBefore);
    await assert.rejects(access(cacheRoot));
  } finally {
    await rm(home, { recursive: true, force: true });
  }
});

test('install-qoder-plugin uninstall removes only cowork-flow state', async () => {
  const { home } = await seedQoderHome();
  try {
    await withQoderHome(home, () => runInstallQoderPlugin([]));
    const { installPath } = await installTargets(home);

    await withQoderHome(home, () => runInstallQoderPlugin(['--uninstall']));

    const registry = await readJson(join(home, 'plugins', 'installed_plugins_v2.json'));
    const settings = await readJson(join(home, 'settings.json'));
    assert.equal(registry.plugins[PLUGIN_KEY], undefined);
    assert.equal(settings.enabledPlugins[PLUGIN_KEY], undefined);
    await assert.rejects(access(installPath));
    assert.deepEqual(registry.plugins[FOREIGN_PLUGIN_KEY].length, 1);
    assert.deepEqual(settings.mcpServers, { docs: { command: './scripts/docs-mcp' } });
  } finally {
    await rm(home, { recursive: true, force: true });
  }
});

test('install-qoder-plugin covers every present Qoder edition', async () => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-editions-'));
  try {
    const intl = await seedEditionHome(root, '.qoder');
    const cn = await seedEditionHome(root, '.qoder-cn');

    await withQoderEnv({ HOME: root, USERPROFILE: root }, () => runInstallQoderPlugin([]));

    for (const home of [intl, cn]) {
      const { version, installPath } = await installTargets(home);
      assert.equal(
        (await readJson(join(installPath, '.qoder-plugin', 'plugin.json'))).version,
        version,
        `${home} must receive the shipped payload`
      );
      const registry = await readJson(join(home, 'plugins', 'installed_plugins_v2.json'));
      assert.equal(registry.plugins[PLUGIN_KEY][0].installPath, installPath);
      const settings = await readJson(join(home, 'settings.json'));
      assert.equal(settings.enabledPlugins[PLUGIN_KEY], true);
      for (const name of FIXED_AGENTS) {
        const content = await readFile(userAgentPath(home, name), 'utf8');
        assert.ok(content.includes(USER_AGENT_MARKER), `${home}/${name} must be marked as managed`);
      }
      assert.deepEqual(
        (await readdir(join(home, 'agents'))).sort(),
        FIXED_AGENTS.map((name) => `${name}.md`).sort(),
        'user agents must use plain file names without the plugin namespace'
      );
      await assert.rejects(
        access(join(installPath, 'agents')),
        'the plugin cache must not keep a namespaced agents directory'
      );
    }
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('install-qoder-plugin migrates a healthy install to user-level agents', async () => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-migrate-'));
  try {
    const home = await seedEditionHome(root, '.qoder');
    await withQoderEnv({ HOME: root, USERPROFILE: root }, () => runInstallQoderPlugin([]));
    const { installPath } = await installTargets(home);

    // Simulate a payload installed before agents moved out of the plugin:
    // the cache carries agents/ and the user-level copies are absent.
    await rm(join(home, 'agents'), { recursive: true, force: true });
    await mkdir(join(installPath, 'agents'), { recursive: true });
    await writeFile(join(installPath, 'agents', 'legacy.md'), 'legacy\n', 'utf8');
    await writeFile(join(installPath, 'sentinel.txt'), 'kept\n', 'utf8');

    const output = await withQoderEnv(
      { HOME: root, USERPROFILE: root },
      () => captureConsole(() => runInstallQoderPlugin([]))
    );

    assert.match(output, /already installed/);
    assert.equal(await readFile(join(installPath, 'sentinel.txt'), 'utf8'), 'kept\n');
    await assert.rejects(access(join(installPath, 'agents')));
    for (const name of FIXED_AGENTS) {
      assert.match(await readFile(userAgentPath(home, name), 'utf8'), /cowork-flow-managed/);
    }
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('install-qoder-plugin keeps a healthy payload when migration hits an unmanaged agent', async () => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-migrate-conflict-'));
  try {
    const home = await seedEditionHome(root, '.qoder');
    await withQoderEnv({ HOME: root, USERPROFILE: root }, () => runInstallQoderPlugin([]));
    const { installPath } = await installTargets(home);

    // A pre-user-level healthy install: cache agents exist, user copies do
    // not, and the user owns one of the target names without our marker.
    await rm(join(home, 'agents'), { recursive: true, force: true });
    await mkdir(join(installPath, 'agents'), { recursive: true });
    await writeFile(join(installPath, 'agents', 'legacy.md'), 'legacy\n', 'utf8');
    const collision = userAgentPath(home, 'cowork-research');
    await mkdir(dirname(collision), { recursive: true });
    await writeFile(collision, 'user owned\n', 'utf8');

    await assert.rejects(
      () => withQoderEnv({ HOME: root, USERPROFILE: root }, () => runInstallQoderPlugin([])),
      /not managed by cowork-flow/
    );

    assert.equal(await readFile(collision, 'utf8'), 'user owned\n');
    await readFile(join(installPath, 'agents', 'legacy.md'), 'utf8');
    for (const name of ['cowork-check', 'cowork-implement']) {
      await assert.rejects(access(userAgentPath(home, name)));
    }
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('install-qoder-plugin refuses an unmanaged user agent without touching the other edition', async () => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-collision-'));
  try {
    const intl = await seedEditionHome(root, '.qoder');
    const cn = await seedEditionHome(root, '.qoder-cn');
    // The last target exercises the all-targets-first validation: a writer
    // that validates lazily would already have created the earlier agents.
    const collision = userAgentPath(intl, 'cowork-research');
    await mkdir(dirname(collision), { recursive: true });
    await writeFile(collision, 'user owned\n', 'utf8');

    await assert.rejects(
      () => withQoderEnv({ HOME: root, USERPROFILE: root }, () => runInstallQoderPlugin([])),
      (error) => {
        assert.match(error.message, /install failed for 1 edition\(s\): Qoder \(/);
        assert.ok(error.message.includes(collision), error.message);
        assert.ok(!error.message.includes(cn), error.message);
        return true;
      }
    );

    assert.equal(await readFile(collision, 'utf8'), 'user owned\n');
    for (const name of ['cowork-check', 'cowork-implement']) {
      await assert.rejects(
        access(userAgentPath(intl, name)),
        `the failed home must not receive a partial user agent set (${name})`
      );
    }
    await assert.rejects(
      access(join(intl, 'plugins', 'installed_plugins_v2.json')),
      'a failed home must not be registered as installed'
    );
    const cnRegistry = await readJson(join(cn, 'plugins', 'installed_plugins_v2.json'));
    assert.equal(cnRegistry.plugins[PLUGIN_KEY][0].installPath, (await installTargets(cn)).installPath);
    assert.match(await readFile(userAgentPath(cn, 'cowork-check'), 'utf8'), /cowork-flow-managed/);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('install-qoder-plugin targets only the CN edition when it is the only one present', async () => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-cn-only-'));
  try {
    const cn = await seedEditionHome(root, '.qoder-cn');
    const intl = join(root, '.qoder');

    await withQoderEnv({ HOME: root, USERPROFILE: root }, () => runInstallQoderPlugin([]));

    const { installPath } = await installTargets(cn);
    await readFile(join(installPath, '.qoder-plugin', 'plugin.json'), 'utf8');
    await assert.rejects(
      access(join(intl, 'plugins', 'installed_plugins_v2.json')),
      'an absent intl edition must not be created as a side effect'
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('install-qoder-plugin treats an explicit config dir as the only target', async () => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-explicit-'));
  try {
    const intl = await seedEditionHome(root, '.qoder');
    const cn = await seedEditionHome(root, '.qoder-cn');

    await withQoderEnv(
      { HOME: root, USERPROFILE: root, QODER_CONFIG_DIR: intl },
      () => runInstallQoderPlugin([])
    );

    const { installPath } = await installTargets(intl);
    await readFile(join(installPath, '.qoder-plugin', 'plugin.json'), 'utf8');
    await assert.rejects(
      access(join(cn, 'plugins', 'installed_plugins_v2.json')),
      'a second present edition must stay untouched when one home is explicit'
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('install-qoder-plugin covers both editions when both config dirs are explicit', async () => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-explicit-both-'));
  try {
    const intl = await seedEditionHome(root, '.qoder');
    const cn = await seedEditionHome(root, '.qoder-cn');

    await withQoderEnv(
      { QODER_CONFIG_DIR: intl, QODERCN_CONFIG_DIR: cn },
      () => runInstallQoderPlugin([])
    );

    for (const home of [intl, cn]) {
      const { installPath } = await installTargets(home);
      await readFile(join(installPath, '.qoder-plugin', 'plugin.json'), 'utf8');
      const registry = await readJson(join(home, 'plugins', 'installed_plugins_v2.json'));
      assert.equal(registry.plugins[PLUGIN_KEY][0].installPath, installPath);
    }
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('install-qoder-plugin deduplicates two config dirs that resolve to one home', async () => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-dedupe-'));
  try {
    const shared = await seedEditionHome(root, 'shared');

    const output = await withQoderEnv(
      { QODER_CONFIG_DIR: shared, QODERCN_CONFIG_DIR: join(shared, '.') },
      () => captureConsole(() => runInstallQoderPlugin([]))
    );

    assert.doesNotMatch(output, /Qoder CN/, 'the same resolved home must not install twice');
    assert.equal(
      (output.match(/✓ cowork-flow Qoder plugin installed/g) || []).length,
      1
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('install-qoder-plugin dry-run lists every present edition without writing', async () => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-dry-'));
  try {
    const intl = await seedEditionHome(root, '.qoder');
    const cn = await seedEditionHome(root, '.qoder-cn');

    const output = await withQoderEnv(
      { HOME: root, USERPROFILE: root },
      () => captureConsole(() => runInstallQoderPlugin(['--dry-run']))
    );

    assert.match(output, new RegExp(escapeRegExp(intl)));
    assert.match(output, new RegExp(escapeRegExp(cn)));
    assert.match(output, /Would install Qoder user agent: .*cowork-check\.md/);
    for (const home of [intl, cn]) {
      const { cacheRoot } = await installTargets(home);
      await assert.rejects(access(cacheRoot), 'a dry run must not create payload state');
      await assert.rejects(
        access(join(home, 'plugins', 'installed_plugins_v2.json')),
        'a dry run must not register the plugin'
      );
      await assert.rejects(
        access(userAgentPath(home, 'cowork-check')),
        'a dry run must not create user agents'
      );
    }
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('install-qoder-plugin keeps installing after one edition fails', async () => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-partial-'));
  try {
    const broken = join(root, '.qoder');
    await mkdir(broken, { recursive: true });
    // `plugins` as a regular file makes every registry/payload path under the
    // intl home uncreatable; the CN home must still receive its install.
    await writeFile(join(broken, 'plugins'), 'not a directory', 'utf8');
    const healthy = await seedEditionHome(root, '.qoder-cn');

    await assert.rejects(
      () => withQoderEnv({ HOME: root, USERPROFILE: root }, () => runInstallQoderPlugin([])),
      (error) => {
        assert.match(error.message, /install failed for 1 edition\(s\): Qoder \(/);
        assert.ok(error.message.includes(broken), error.message);
        assert.ok(!error.message.includes(healthy), error.message);
        return true;
      }
    );

    const { installPath } = await installTargets(healthy);
    await readFile(join(installPath, '.qoder-plugin', 'plugin.json'), 'utf8');
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('install-qoder-plugin keeps uninstalling after one edition fails', async () => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-remove-partial-'));
  try {
    const healthy = await seedEditionHome(root, '.qoder-cn');
    await withQoderEnv(
      { QODERCN_CONFIG_DIR: healthy },
      () => runInstallQoderPlugin([])
    );
    const broken = join(root, '.qoder');
    await mkdir(broken, { recursive: true });
    // A corrupt settings file makes the intl cleanup fail before it can touch
    // any state; the CN home must still be cleaned.
    await writeFile(join(broken, 'settings.json'), '{ not json\n', 'utf8');

    await assert.rejects(
      () => withQoderEnv(
        { HOME: root, USERPROFILE: root },
        () => runInstallQoderPlugin(['--uninstall'])
      ),
      (error) => {
        assert.match(error.message, /uninstall failed for 1 edition\(s\): Qoder \(/);
        assert.ok(error.message.includes(broken), error.message);
        assert.ok(!error.message.includes(healthy), error.message);
        return true;
      }
    );

    const { installPath } = await installTargets(healthy);
    const registry = await readJson(join(healthy, 'plugins', 'installed_plugins_v2.json'));
    const settings = await readJson(join(healthy, 'settings.json'));
    assert.equal(registry.plugins[PLUGIN_KEY], undefined);
    assert.equal(settings.enabledPlugins[PLUGIN_KEY], undefined);
    await assert.rejects(access(installPath), 'the healthy home must still be cleaned');
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('install-qoder-plugin uninstall removes every present edition', async () => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-remove-both-'));
  try {
    const intl = await seedEditionHome(root, '.qoder');
    const cn = await seedEditionHome(root, '.qoder-cn');
    await withQoderEnv({ HOME: root, USERPROFILE: root }, () => runInstallQoderPlugin([]));

    await withQoderEnv(
      { HOME: root, USERPROFILE: root },
      () => runInstallQoderPlugin(['--uninstall'])
    );

    for (const home of [intl, cn]) {
      const registry = await readJson(join(home, 'plugins', 'installed_plugins_v2.json'));
      const settings = await readJson(join(home, 'settings.json'));
      assert.equal(registry.plugins[PLUGIN_KEY], undefined);
      assert.equal(settings.enabledPlugins[PLUGIN_KEY], undefined);
      const { installPath } = await installTargets(home);
      await assert.rejects(access(installPath));
      for (const name of FIXED_AGENTS) {
        await assert.rejects(access(userAgentPath(home, name)));
      }
    }
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test('install-qoder-plugin uninstall keeps unmanaged user agents', async () => {
  const root = await mkdtemp(join(tmpdir(), 'cowork-flow-qoder-unmanaged-'));
  try {
    const home = await seedEditionHome(root, '.qoder');
    await withQoderEnv({ HOME: root, USERPROFILE: root }, () => runInstallQoderPlugin([]));

    const unmanaged = userAgentPath(home, 'cowork-check');
    const other = join(home, 'agents', 'user-agent.md');
    await writeFile(unmanaged, 'user owned\n', 'utf8');
    await writeFile(other, 'other\n', 'utf8');

    await withQoderEnv(
      { HOME: root, USERPROFILE: root },
      () => runInstallQoderPlugin(['--uninstall'])
    );

    assert.equal(await readFile(unmanaged, 'utf8'), 'user owned\n');
    assert.equal(await readFile(other, 'utf8'), 'other\n');
    await assert.rejects(access(userAgentPath(home, 'cowork-implement')));
    await assert.rejects(access(userAgentPath(home, 'cowork-research')));
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
