import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { mkdtemp, readdir, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { test } from 'node:test';
import { promisify } from 'node:util';

import { npmCommandOptions } from '../src/lib/package-info.js';
import { loadHostAssetManifest } from '../src/lib/host-assets.js';
import { packageRoot } from '../src/lib/paths.js';

const execFileAsync = promisify(execFile);

test('npm package includes cli source and template assets', async (t) => {
  const npmCache = await mkdtemp(join(tmpdir(), 'cowork-flow-npm-cache-'));
  t.after(async () => {
    await rm(npmCache, { recursive: true, force: true });
  });

  const result = await execFileAsync('npm', ['pack', '--dry-run', '--json'], {
    cwd: packageRoot,
    encoding: 'utf8',
    ...npmCommandOptions(),
    env: {
      ...process.env,
      npm_config_cache: npmCache
    }
  });
  const [pack] = JSON.parse(result.stdout);
  const files = new Set(pack.files.map((file) => file.path));

  assert.equal(files.has('bin/cowork-flow.js'), true);
  assert.equal(files.has('src/cli.js'), true);
  assert.equal(files.has('CHANGELOG.md'), true);
  assert.equal(files.has('template/AGENTS.md'), true);
  assert.equal(files.has('template/CLAUDE.md'), true);
  assert.equal(files.has('template/.cowork-flow/run'), true);
  assert.equal(files.has('template/.cowork-flow/run.cmd'), true);
  assert.equal(files.has('template/.cowork-flow/scripts/run.py'), true);
  assert.equal(files.has('template/.cowork-flow/scripts/adapters/cli/change.py'), false);
  assert.equal(files.has('template/.cowork-flow/scripts/common/entry_classifier.py'), false);
  assert.equal(files.has('template/.cowork-flow/scripts/infra/git_snapshot.py'), true);
  assert.equal(files.has('template/.cowork-flow/scripts/services/lifecycle_checks.py'), true);
  assert.equal(files.has('template/.cowork-flow/scripts/kernel/task_state.py'), true);
  assert.equal(files.has('template/.cowork-flow/scripts/adapters/review/test_intent.py'), true);
  assert.equal(files.has('template/.cowork-flow/scripts/common/gates/coding_standards.py'), false);
  assert.equal(files.has('template/.cowork-flow/scripts/common/gates/gates.py'), false);
  assert.equal(files.has('template/.cowork-flow/scripts/common/gates/tdd_evidence.py'), false);
  assert.equal(files.has('template/.cowork-flow/scripts/common/gates/test_intent.py'), false);
  assert.equal(files.has('template/.cowork-flow/scripts/common/gates/spec_validator.py'), false);
  assert.equal(files.has('template/.cowork-flow/scripts/common/gates/validate_jsonl.py'), false);
  assert.equal(files.has('template/.cowork-flow/scripts/common/gates/validate_coding_standards.py'), false);
  assert.equal(files.has('template/.cowork-flow/spec/runtime/rules.json'), false);
  assert.equal(files.has('template/.cowork-flow/spec/schemas/rules.schema.json'), false);
  assert.equal(files.has('template/.cowork-flow/spec/contracts/workflow-state-templates.md'), true);
  assert.equal(files.has('template/.cowork-flow/templates/plan-template.md'), true);
  assert.equal(files.has('template/locales/en-US/.cowork-flow/templates/plan-template.md'), true);
  assert.equal(
    files.has('template/locales/en-US/.cowork-flow/spec/contracts/decision-anchor.md'),
    true
  );
  assert.equal(files.has('template/.cowork-flow/adapters/claude-code/adapter.yaml'), true);
  assert.equal(files.has('template/.cowork-flow/adapters/dsh/adapter.yaml'), true);
  assert.equal(files.has('template/.cowork-flow/adapters/zcode/adapter.yaml'), true);
  assert.equal(files.has('template/.dsh/README.md'), true);
  assert.equal(files.has('presets/dsh/agent.cordis.yml'), true);
  assert.equal(files.has('presets/dsh/preset.yml'), true);
  assert.equal(files.has('presets/dsh/plugins/workflow-state.js'), true);
  assert.equal(files.has('presets/kimi-code/hooks/cowork-flow-inject.mjs'), true);
  assert.equal(files.has('template/.codex/config.toml'), true);
  assert.equal(files.has('template/.codex/hooks.json'), true);
  assert.equal(files.has('template/.codex/hooks/inject-workflow-state.py'), true);
  assert.equal(files.has('template/.claude/agents/cowork-implement.md'), true);
  assert.equal(files.has('template/.claude/commands/cowork-implement.md'), true);
  assert.equal(files.has('template/.claude/settings.json'), true);
  assert.equal(files.has('template/.claude/hooks/inject-workflow-state.py'), true);
  assert.equal(files.has('template/.cowork-flow/adapters/qoder/adapter.yaml'), true);
  assert.equal(files.has('template/.cowork-flow/adapters/pi/adapter.yaml'), true);
  // `cwf host add pi` copies this file byte-for-byte; without it in the
  // tarball the installer fails on every user machine.
  assert.equal(files.has('template/.pi/extensions/cowork-flow.ts'), true);
  assert.equal(files.has('presets/qoder/.qoder-plugin/plugin.json'), true);
  assert.equal(files.has('presets/qoder/hooks/hooks.json'), true);
  assert.equal(files.has('presets/qoder/hooks/inject-context.mjs'), true);
  assert.equal(files.has('presets/qoder/agents/cowork-implement.md'), true);
  assert.equal(files.has('presets/plugin-meta.json'), true);
  assert.equal(files.has('presets/codex/.codex-plugin/plugin.json'), true);
  assert.equal(files.has('presets/codex/skills/cowork-flow-bootstrap/SKILL.md'), true);
  assert.equal(files.has('presets/kimi-code/.kimi-plugin/plugin.json'), true);
  assert.equal(files.has('presets/kimi-code/skills/cowork-flow-bootstrap/SKILL.md'), true);
  assert.equal(files.has('presets/opencode/plugins/cowork-flow.js'), true);
  assert.equal(files.has('presets/opencode/cowork-flow/plugin-core.js'), true);
  assert.equal(files.has('presets/opencode/cowork-flow/skills/cowork-flow-bootstrap/SKILL.md'), true);
  assert.equal(files.has('presets/claude-code/.claude-plugin/plugin.json'), true);
  assert.equal(files.has('presets/claude-code/skills/cowork-flow-bootstrap/SKILL.md'), true);
  // codex resolves interface.logo relative to the plugin root, so the mark has
  // to be inside the payload the host copies — not merely somewhere in the repo.
  assert.equal(files.has('presets/codex/assets/logo.svg'), true);
  assert.equal(files.has('template/.claude/skills/start/SKILL.md'), false);
  assert.equal(files.has('template/.claude/skills/' + 'entry' + '-boundary/SKILL.md'), false);
  assert.equal(files.has('template/.opencode/agents/cowork-implement.md'), true);
  assert.equal(files.has('template/.opencode/commands/cowork-implement.md'), true);
  assert.equal(files.has('template/.opencode/plugins/cowork-flow.js'), true);
  assert.equal(files.has('template/skills/start/SKILL.md'), false);
  assert.equal(files.has('template/skills/before-dev/SKILL.md'), false);
  assert.equal(files.has('template/skills/continue/SKILL.md'), false);
  assert.equal(files.has('template/skills/finish-work/SKILL.md'), false);
  assert.equal(files.has('template/skills/using-cowork-flow/SKILL.md'), false);
  assert.equal(files.has('template/skills/check/SKILL.md'), false);
  assert.equal(files.has('template/skills/test-first/SKILL.md'), true);
  assert.equal(files.has('template/skills/update-spec/SKILL.md'), false);
  assert.equal(files.has('template/skills/adversarial-review/SKILL.md'), true);
  assert.equal(files.has('template/skills/batch-execution/manifest.json'), true);
  assert.equal(files.has('template/skills/brainstorming/manifest.json'), true);
  assert.equal(files.has('template/skills/cowork-flow/manifest.json'), true);
  assert.equal(files.has('template/skills/party-mode/SKILL.md'), true);
  assert.equal(files.has('template/skills/party-mode/manifest.json'), true);
  assert.equal(files.has('template/skills/party-mode/scripts/party_mode_v2.py'), true);
  assert.equal(files.has('template/skills/runtime-health/SKILL.md'), true);
  assert.equal(files.has('template/skills/runtime-health/manifest.json'), true);
  assert.equal(files.has('template/skills/runtime-health/scripts/doctor.py'), true);
  assert.equal(files.has('template/.cowork-flow/scripts/commands/party_mode_v2.py'), false);
  assert.equal(files.has('template/.cowork-flow/scripts/commands/doctor.py'), false);
  assert.equal(files.has('template/skills/party-mode-v2/SKILL.md'), false);
  assert.equal(files.has('template/.cowork-flow/spec/protocols/tdd.md'), false);
  assert.equal(files.has('template/.cowork-flow/spec/protocols/review.md'), false);
  assert.equal(files.has('template/.cowork-flow/spec/protocols/decision-review.md'), false);
  assert.equal(files.has('template/.cowork-flow/spec/protocols/spec-maintenance.md'), false);
  assert.equal(files.has('template/skills/spec-sync/SKILL.md'), true);
  assert.equal(files.has('template/skills/cowork-flow-maintenance/SKILL.md'), true);
  assert.equal(files.has('template/skills/python-runtime-design/SKILL.md'), true);
  assert.equal([...files].some((file) => file.startsWith('template/.superpowers/')), false);
  assert.equal(
    [...files].some((file) => file.includes('__pycache__') || file.endsWith('.pyc')),
    false
  );
});

test('package metadata exposes release script and synchronized lockfile version', async () => {
  const packageInfo = JSON.parse(await readFile(join(packageRoot, 'package.json'), 'utf8'));
  const packageLock = JSON.parse(await readFile(join(packageRoot, 'package-lock.json'), 'utf8'));

  assert.equal(packageInfo.scripts.release, 'sh scripts/release.sh');
  // release:check is the suite run plus the gates no suite can express: the
  // self-instance drift check and doctor. Pinning the composition here keeps a
  // later edit from quietly dropping the non-suite half.
  assert.match(
    packageInfo.scripts['release:check'],
    /^npm run test:all && node scripts\/release-gates\.js$/
  );
  // The Windows job is the PR buckets plus the suites only test:node:full
  // would otherwise reach; which files those are is asserted by the CI-bucket
  // test below, so this pins the composition and not a copy of the list.
  const windowsCore = packageInfo.scripts['test:windows:core'];
  assert.match(windowsCore, /^npm run test:fast && npm run test:integration && node --test /);
  assert.match(windowsCore, / && npm run pack:check && npm run test:template$/);
  assert.match(packageInfo.scripts['test:all'], /npm run test:node:full/);
  assert.match(packageInfo.scripts['test:all'], /npm run test:template:full/);
  assert.match(packageInfo.scripts['test:all'], /python -m pytest -q/);
  assert.match(packageInfo.scripts['test:all'], /npm run pack:check/);
  // Both names are the same entry point, so whichever one a user types runs
  // the same CLI. The path carries no leading "./": npm rewrites a "./" bin at
  // publish time and warns about it, so the tarball would ship a package.json
  // that differs from this one.
  assert.deepEqual(packageInfo.bin, {
    cwf: 'bin/cowork-flow.js',
    'cowork-flow': 'bin/cowork-flow.js'
  });
  assert.equal(packageInfo.scripts['source:refresh'], 'node bin/cowork-flow.js dev refresh');
  assert.equal(packageInfo.scripts['source:refresh:dry-run'], 'node bin/cowork-flow.js dev refresh --dry-run');
  assert.equal(packageLock.version, packageInfo.version);
  assert.equal(packageLock.packages[''].version, packageInfo.version);
  // The lockfile records the package identity npm resolves from, and it had
  // drifted: Batch 3 added the `cwf` binary and only package.json learned about
  // it. `npm ci` tolerates the disagreement, so nothing failed and nothing
  // reported it — this assertion is the only thing that keeps the two in step.
  const rootPackage = packageLock.packages[''];
  assert.equal(packageLock.name, packageInfo.name);
  assert.equal(rootPackage.name, packageInfo.name);
  assert.equal(rootPackage.license, packageInfo.license);
  assert.deepEqual(rootPackage.engines, packageInfo.engines);
  assert.deepEqual(
    rootPackage.bin,
    Object.fromEntries(
      Object.entries(packageInfo.bin).map(([name, target]) => [name, target.replace(/^\.\//, '')])
    )
  );
  // Derived from the host asset manifest: the declaration is the single source
  // for which payloads exist and what their manifests are called, so a renamed
  // or added payload cannot leave the release stamping behind.
  const pluginManifests = loadHostAssetManifest()
    .platforms
    .filter((platform) => platform.payload?.manifest)
    .map((platform) => [
      `${platform.payload.source}/${platform.payload.manifest}`,
      platform.id
    ]);
  assert.deepEqual(
    pluginManifests.map(([, host]) => host),
    ['codex', 'claude-code', 'zcode', 'kimi-code', 'qoder']
  );
  const releaseScript = await readFile(join(packageRoot, 'scripts', 'release.sh'), 'utf8');
  for (const [relativePath, host] of pluginManifests) {
    const manifest = JSON.parse(
      await readFile(join(packageRoot, ...relativePath.split('/')), 'utf8')
    );
    assert.equal(
      manifest.version,
      packageInfo.version,
      `${host} plugin version must track the package version`
    );
    assert.ok(
      releaseScript.includes(relativePath),
      `scripts/release.sh must bump the ${host} plugin manifest at ${relativePath}`
    );
  }
  assert.doesNotMatch(
    releaseScript,
    /ZCODE_PLUGIN_JSON=/,
    'bumping must be one rule over every shipped manifest, not one variable per host'
  );
});


test('changelog carries a Keep a Changelog entry for the current package version', async () => {
  const packageInfo = JSON.parse(await readFile(join(packageRoot, 'package.json'), 'utf8'));
  const changelog = await readFile(join(packageRoot, 'CHANGELOG.md'), 'utf8');
  const releaseScript = await readFile(join(packageRoot, 'scripts', 'release.sh'), 'utf8');
  // Versions are dotted digits; escape dots for the anchored section header.
  const escaped = packageInfo.version.split('.').join('\.');
  assert.match(
    changelog,
    new RegExp('^## \\[' + escaped + '\\] ', 'm'),
    'CHANGELOG.md must start a bracketed section for the current version (Keep a Changelog)'
  );

  // release.sh greps that same heading before it commits. Bracket one side only
  // and the gate matches nothing while still exiting 0, so take the pattern
  // from the script and run it against the real changelog instead of writing
  // the format out twice.
  const gate = releaseScript.match(/grep -q "([^"]+)" CHANGELOG\.md/);
  assert.ok(gate, 'release.sh must grep CHANGELOG.md for the version heading');
  assert.match(
    changelog,
    new RegExp(gate[1].replace('${PACKAGE_VERSION}', escaped), 'm'),
    `CHANGELOG.md must carry a heading the release gate (${gate[1]}) can find`
  );
});


test('line ending contract keeps javascript sources LF on every checkout', async () => {
  const attributes = await readFile(join(packageRoot, '.gitattributes'), 'utf8');
  // Without this pin a Windows checkout materializes CRLF copies, and the
  // breakage only shows up as a shebang assertion failure on that checkout.
  assert.match(attributes, /^\*\.js text eol=lf$/m);
  assert.match(attributes, /^\*\.mjs text eol=lf$/m);
  // The POSIX runner needs a root-anchored line per copy: a pattern containing
  // "/" is resolved against this file's directory, so `.cowork-flow/run` never
  // matched the template copy that init writes into projects.
  assert.match(attributes, /^\.cowork-flow\/run text eol=lf$/m);
  assert.match(attributes, /^template\/\.cowork-flow\/run text eol=lf$/m);
});


function normalizeWorkflow(text) {
  return text.replaceAll('\r\n', '\n');
}


function workflowJobBlock(workflow, jobName) {
  const marker = `  ${jobName}:\n`;
  const start = workflow.indexOf(marker);
  assert.notEqual(start, -1, `missing workflow job: ${jobName}`);
  const remainder = workflow.slice(start + marker.length);
  const nextJob = remainder.search(/^  [A-Za-z0-9_-]+:\n/m);
  return nextJob === -1 ? remainder : remainder.slice(0, nextJob);
}


function workflowJobSteps(jobBlock) {
  const marker = '    steps:\n';
  const start = jobBlock.indexOf(marker);
  assert.notEqual(start, -1, 'workflow job must define steps');
  return jobBlock
    .slice(start + marker.length)
    .split(/\n(?=      - )/)
    .map((step) => step.replace(/\n+$/, ''))
    .filter((step) => step.trim().length > 0);
}


function stepRunText(step) {
  const lines = step.split('\n');
  const blockStart = lines.findIndex((line) => line === '        run: |');
  if (blockStart !== -1) {
    const body = [];
    for (let index = blockStart + 1; index < lines.length; index += 1) {
      const line = lines[index];
      if (line === '') {
        body.push('');
        continue;
      }
      if (!line.startsWith('          ')) break;
      body.push(line.slice(10));
    }
    return body.join('\n').trimEnd();
  }
  return lines.find((line) => line.startsWith('        run: '))?.slice('        run: '.length) ?? '';
}


function jobTimeoutBeforeSteps(block) {
  const timeout = block.indexOf('timeout-minutes:');
  const steps = block.indexOf('    steps:');
  return timeout !== -1 && (steps === -1 || timeout < steps);
}


async function workflowBash() {
  const candidates = [];
  if (process.platform === 'win32') {
    try {
      const { stdout } = await execFileAsync('git', ['--exec-path'], { encoding: 'utf8' });
      const gitExecPath = stdout.trim();
      if (gitExecPath !== '') {
        candidates.push(resolve(gitExecPath, '../../..', 'bin', 'bash.exe'));
        candidates.push(resolve(gitExecPath, '../../..', 'usr', 'bin', 'bash.exe'));
      }
    } catch {
      // Fall back to shells already on PATH.
    }
  }
  candidates.push('bash', 'sh');
  for (const candidate of candidates) {
    try {
      await execFileAsync(candidate, ['-c', 'set -o pipefail'], { encoding: 'utf8' });
      return candidate;
    } catch {
      // Try the next candidate without changing the process PATH.
    }
  }
  throw new Error('CI verification contract needs a Bash shell with pipefail support');
}


async function runWorkflowScript(bash, script, env) {
  try {
    const result = await execFileAsync(bash, ['-c', script], {
      cwd: packageRoot,
      encoding: 'utf8',
      env
    });
    return { code: 0, stdout: result.stdout, stderr: result.stderr };
  } catch (error) {
    if (typeof error.code !== 'number') throw error;
    return { code: error.code, stdout: error.stdout ?? '', stderr: error.stderr ?? '' };
  }
}


test('CI runs three independent Ubuntu verification jobs with failure diagnostics', async () => {
  const ci = normalizeWorkflow(
    await readFile(join(packageRoot, '.github/workflows/ci.yml'), 'utf8')
  );
  assert.match(ci, /^on:\n  push:\n  pull_request:\n/m);

  const contracts = [
    {
      job: 'ubuntu-node',
      suite: 'npm run test:node:full',
      commands: ['npm run test:node:full', 'npm run pack:check', 'node scripts/release-gates.js']
    },
    {
      job: 'ubuntu-template',
      suite: 'npm run test:template:full',
      commands: ['npm run test:template:full', 'npm run pack:check']
    },
    {
      job: 'ubuntu-pytest',
      suite: 'python -m pytest -q',
      commands: ['python -m pytest -q', 'npm run pack:check']
    }
  ];

  for (const { job, suite, commands } of contracts) {
    const block = workflowJobBlock(ci, job);
    assert.match(block, /^    runs-on: ubuntu-latest$/m);
    assert.match(block, /^    timeout-minutes: 45$/m);
    assert.ok(jobTimeoutBeforeSteps(block), `${job} must set its timeout at job level`);
    assert.doesNotMatch(block, /^\s*needs:/m, `${job} must not depend on another Ubuntu route`);
    assert.doesNotMatch(block, /continue-on-error/);

    const steps = workflowJobSteps(block);
    const executionSteps = steps
      .map((step, index) => ({ step, index, run: stepRunText(step) }))
      .filter(({ run }) => run.includes(suite));
    assert.equal(
      executionSteps.length,
      1,
      `${job} must have exactly one verification step running ${suite}`
    );
    const execution = executionSteps[0];
    assert.doesNotMatch(execution.step, /^\s+if:/m, `${job} main step must not be conditional`);
    assert.match(execution.step, /^        shell: bash -e -o pipefail \{0\}$/m);
    assert.match(execution.step, /^        run: \|$/m);

    const script = execution.run;
    assert.match(script, /^set -euo pipefail$/m);
    assert.match(script, /FAILED_COMMAND:/);
    assert.ok(script.includes(`| tee ${job}.log`), `${job} must capture its complete log with tee`);
    const invoked = script
      .split('\n')
      .map((line) => line.trim())
      .filter((line) => line.startsWith('run_step '))
      .map((line) => line.slice('run_step '.length));
    assert.deepEqual(invoked, commands, `${job} must run its suite, then pack and release gates`);
    assert.doesNotMatch(script, /npm run release:check/, `${job} must not fall back to the serial gate`);

    const checkoutIndex = steps.findIndex((step) =>
      step.includes('uses: actions/checkout@v7')
    );
    const setupNodeIndex = steps.findIndex((step) =>
      step.includes('uses: actions/setup-node@v7')
    );
    const setupPythonIndex = steps.findIndex((step) =>
      step.includes('uses: actions/setup-python@v7')
    );
    const npmInstallIndex = steps.findIndex((step) => stepRunText(step) === 'npm ci');
    const pytestInstallIndex = steps.findIndex(
      (step) => stepRunText(step) === 'pip install "pytest>=8"'
    );
    for (const [label, index] of [
      ['checkout', checkoutIndex],
      ['npm ci', npmInstallIndex],
      ['Node setup', setupNodeIndex],
      ['Python setup', setupPythonIndex],
      ['pytest install', pytestInstallIndex]
    ]) {
      assert.ok(
        index !== -1 && index < execution.index,
        `${job} must run ${label} before its verification step`
      );
    }
    assert.match(steps[setupNodeIndex], /node-version: 20/);
    assert.match(steps[setupNodeIndex], /cache: npm/);
    assert.match(steps[setupPythonIndex], /python-version: "3\.10"/);

    const reporters = steps
      .map((step, index) => ({ step, index, run: stepRunText(step) }))
      .filter(({ step }) => /^\s+if: failure\(\)$/m.test(step));
    assert.equal(
      reporters.length,
      4,
      `${job} must keep matched-line reporting and three segmented tail annotations`
    );
    assert.ok(
      reporters.every(({ index }) => index > execution.index),
      `${job} diagnostics must run after the verification step fails`
    );
    const reporterScripts = reporters.map(({ run }) => run);
    assert.ok(
      reporterScripts.some(
        (report) =>
          report.includes('grep -nE "^FAILED_COMMAND:') &&
          report.includes(` ${job}.log`) &&
          report.includes('| head -10 > failing-lines.txt || true') &&
          report.includes('echo "::error::$line"')
      ),
      `${job} must annotate the failed command and matching output lines`
    );
    for (const tail of [
      `tail -30 ${job}.log | head -10`,
      `tail -20 ${job}.log | head -10`,
      `tail -10 ${job}.log`
    ]) {
      assert.ok(
        reporterScripts.some(
          (report) => report.includes(tail) && report.includes('echo "::error::$line"')
        ),
        `${job} must annotate ${tail}`
      );
    }
  }
});


test('CI test job passes only when all three Ubuntu verification results succeed', async () => {
  const ci = normalizeWorkflow(
    await readFile(join(packageRoot, '.github/workflows/ci.yml'), 'utf8')
  );
  const aggregator = workflowJobBlock(ci, 'test');
  assert.match(aggregator, /^    if: always\(\)$/m);
  assert.match(
    aggregator,
    /^    needs: \[ubuntu-node, ubuntu-template, ubuntu-pytest\]$/m
  );
  assert.doesNotMatch(aggregator, /continue-on-error/);
  assert.doesNotMatch(
    aggregator,
    /npm run (?:test:|pack:check)|python -m pytest|scripts\/release-gates\.js/
  );

  const resultVariables = {
    'ubuntu-node': 'UBUNTU_NODE_RESULT',
    'ubuntu-template': 'UBUNTU_TEMPLATE_RESULT',
    'ubuntu-pytest': 'UBUNTU_PYTEST_RESULT'
  };
  const envLines = new Set(aggregator.split('\n').map((line) => line.trim()));
  for (const [job, variable] of Object.entries(resultVariables)) {
    assert.ok(
      envLines.has(variable + ': ${{ needs.' + job + '.result }}'),
      `test must compare needs.${job}.result explicitly`
    );
  }

  const summarySteps = workflowJobSteps(aggregator)
    .map((step) => ({ step, run: stepRunText(step) }))
    .filter(({ run }) => run.includes('UBUNTU_NODE_RESULT'));
  assert.equal(summarySteps.length, 1, 'test must contain one executable summary step');
  const summary = summarySteps[0];
  assert.doesNotMatch(summary.step, /^\s+if:/m, 'the summary step itself must not be conditional');
  assert.match(summary.run, /^set -euo pipefail$/m);

  const bash = await workflowBash();
  const jobs = Object.keys(resultVariables);
  const allSuccess = Object.fromEntries(jobs.map((job) => [job, 'success']));
  const runSummary = async (results) => {
    const env = { ...process.env };
    for (const variable of Object.values(resultVariables)) delete env[variable];
    for (const [job, result] of Object.entries(results)) {
      if (result !== undefined) env[resultVariables[job]] = result;
    }
    return runWorkflowScript(bash, summary.run, env);
  };

  const accepted = await runSummary(allSuccess);
  assert.equal(
    accepted.code,
    0,
    `all-success results must pass: ${accepted.stdout}${accepted.stderr}`
  );
  assert.match(accepted.stdout, /All required Ubuntu verification jobs succeeded/);
  assert.doesNotMatch(`${accepted.stdout}${accepted.stderr}`, /::error::/);

  for (const result of ['failure', 'cancelled', 'skipped', undefined]) {
    const label = result ?? 'missing';
    for (const job of jobs) {
      const rejected = await runSummary({ ...allSuccess, [job]: result });
      assert.notEqual(rejected.code, 0, `${job}=${label} must be rejected`);
      assert.match(rejected.stdout, /::error::/);
      assert.ok(
        rejected.stdout.includes(
          `required Ubuntu job ${job} did not succeed (result: ${label})`
        ),
        `${job}=${label} must be identified: ${rejected.stdout}${rejected.stderr}`
      );
    }
  }
});


test('CI and publish workflows preserve Windows, compatibility, and release gates', async () => {
  const ci = normalizeWorkflow(
    await readFile(join(packageRoot, '.github/workflows/ci.yml'), 'utf8')
  );
  const publish = normalizeWorkflow(
    await readFile(join(packageRoot, '.github/workflows/publish.yml'), 'utf8')
  );

  assert.match(ci, /runs-on: windows-latest/);
  assert.match(ci, /run: npm run test:windows:core/);

  const ciWindows = workflowJobBlock(ci, 'windows-core');
  const ciCompatNode = workflowJobBlock(ci, 'compat-node');
  const ciCompatPython = workflowJobBlock(ci, 'compat-python');

  // Windows keeps its own pytest step and a job-level timeout.
  assert.match(ciWindows, /run: npm run test:windows:core/);
  assert.match(ciWindows, /python -m pytest -q/);
  assert.match(ciWindows, /timeout-minutes: 45/);
  assert.ok(jobTimeoutBeforeSteps(ciWindows));

  // Compatibility jobs only run the lightweight suites, on the newest
  // runtimes, with their own job-level timeouts.
  assert.match(ciCompatNode, /node-version: 24/);
  assert.match(ciCompatNode, /run: npm run test:fast/);
  assert.doesNotMatch(ciCompatNode, /release:check/);
  assert.match(ciCompatNode, /timeout-minutes: 20/);
  assert.ok(jobTimeoutBeforeSteps(ciCompatNode));

  assert.match(ciCompatPython, /python-version: "3.13"/);
  assert.match(ciCompatPython, /python -m pytest -q/);
  assert.doesNotMatch(ciCompatPython, /release:check/);
  assert.match(ciCompatPython, /timeout-minutes: 20/);
  assert.ok(jobTimeoutBeforeSteps(ciCompatPython));

  const ubuntuVerify = workflowJobBlock(publish, 'verify-ubuntu');
  const windowsVerify = workflowJobBlock(publish, 'verify-windows');
  const publishJob = workflowJobBlock(publish, 'publish');
  assert.match(ubuntuVerify, /run: npm run release:check/);
  assert.match(windowsVerify, /run: npm run release:check/);
  // test:all runs pytest, and a runner only has what the job installs. Without
  // this step both verify jobs fail before publish on a clean runner.
  for (const [name, block] of [['verify-ubuntu', ubuntuVerify], ['verify-windows', windowsVerify]]) {
    const install = block.indexOf('pip install "pytest>=8"');
    const gate = block.indexOf('run: npm run release:check');
    assert.ok(
      install !== -1 && install < gate,
      `${name} must install pytest before it runs release:check`
    );
  }
  assert.match(publishJob, /needs: \[verify-ubuntu, verify-windows\]/);

  // Publishing runs on Trusted Publishing: the runner presents a GitHub OIDC
  // token and npm mints a short-lived credential. That needs id-token: write on
  // the job and an npm CLI that knows the exchange (npm >= 11.5.1). Node 20
  // carries npm 10, so the publish job — and only it — runs on Node 24; pinning
  // it back to 20 would silently disable the OIDC path and fall back to a
  // long-lived secret whose 2FA account cannot publish unattended (EOTP).
  assert.match(publishJob, /id-token: write/);
  assert.match(publishJob, /node-version: 24/);
  // setup-node's registry-url is what puts the registry in .npmrc, which npm
  // requires before it will attempt the exchange at all — drop it and the
  // publish dies ENEEDAUTH without ever reaching the token endpoint.
  assert.match(publishJob, /registry-url: https:\/\/registry\.npmjs\.org/);
  // The credential itself is never supplied: the ${NODE_AUTH_TOKEN} placeholder
  // setup-node writes stays unresolved, so npm tries the exchange first and only
  // falls back to an empty token if the exchange is refused. Match the env
  // wiring rather than the prose — these comments legitimately name the
  // variable to explain why it must be absent.
  assert.doesNotMatch(publishJob, /^\s*NODE_AUTH_TOKEN:/m);
  assert.doesNotMatch(ubuntuVerify, /node-version: 24|id-token|NPM_TOKEN/);
  assert.doesNotMatch(windowsVerify, /node-version: 24|id-token|NPM_TOKEN/);
});


// A tag push now only starts CI; npm publish waits for that CI run to finish
// green. The workflow must not listen to `push` itself, and every job gate
// must reject a push event — otherwise a red CI could still publish.
test('publish workflow runs only after a successful CI run for a version tag', async () => {
  const publish = normalizeWorkflow(
    await readFile(join(packageRoot, '.github', 'workflows', 'publish.yml'), 'utf8')
  );

  assert.match(
    publish,
    /workflow_run:\n\s+workflows: \["CI"\]\n\s+types:\n\s+- completed/,
    'publish must be triggered by the CI workflow finishing'
  );
  assert.doesNotMatch(publish, /^\s*push:/m, 'a tag push must not start the publish workflow');
  for (const jobName of ['verify-ubuntu', 'verify-windows', 'publish']) {
    const condition = workflowJobBlock(publish, jobName).match(/^\s*if: (.+)$/m)?.[1] ?? '';
    assert.doesNotMatch(
      condition,
      /github\.event_name == 'push'/,
      `${jobName} must not run for a push event`
    );
    assert.match(condition, /github\.event\.workflow_run\.conclusion == 'success'/);
    assert.match(condition, /startsWith\(github\.event\.workflow_run\.head_branch, 'v'\)/);
  }
  const releaseJob = workflowJobBlock(publish, 'github-release');
  assert.match(releaseJob, /github\.event_name == 'workflow_run'/);
  assert.match(releaseJob, /github\.event_name == 'workflow_dispatch'/);
  assert.match(releaseJob, /inputs\.ref != ''/);
  assert.match(releaseJob, /github\.event\.workflow_run\.conclusion == 'success'/);
  assert.match(releaseJob, /github\.event\.workflow_run\.event == 'push'/);
  // The checkout and the release tag resolve the same way. A single
  // workflow_run source leaves the manual dispatch path checking out or
  // tagging the wrong ref, so both lines must select by event.
  assert.match(releaseJob, /^\s*ref:.*github\.event_name == 'workflow_run'.*inputs\.ref/m);
  assert.match(releaseJob, /^\s*RELEASE_TAG:.*github\.event_name == 'workflow_run'.*inputs\.ref/m);
  assert.match(releaseJob, /RELEASE_TAG#refs\/tags\//);
  // Creating a Release fires release: published, which re-runs this workflow.
  // The job must stay out of that event and skip an existing Release, or the
  // second run tries to create the same Release again.
  assert.doesNotMatch(releaseJob, /github\.event_name == 'release'/);
  assert.match(releaseJob, /gh release view "\$tag"/);
});


// `test:node:full` runs everything, so an unlisted file still runs on ubuntu
// through release:check. The Windows PR job is the hole: it runs test:fast +
// test:integration, so a suite nobody names loses Windows coverage until
// publish time. This gate keeps every suite named by some bucket, or exempted
// with a reason.
//
// It does NOT claim per-case coverage for the patterned bucket:
// test:integration carries --test-name-pattern (2 of the 43 cases in
// init.test.js + sync.test.js). test:windows:core runs those two files in
// full, so the remaining 41 cases cover Windows as well, and the
// patterned-bucket assertion below keeps a second partial bucket from
// spreading.
test('publish workflow binds checkout and package version to an explicit release ref', async () => {
  const publish = (await readFile(join(packageRoot, '.github', 'workflows', 'publish.yml'), 'utf8'))
    .replaceAll('\r\n', '\n');

  assert.match(publish, /workflow_dispatch:\n\s+inputs:/);
  assert.match(publish, /ref:\n\s+description:.*tag/s);
  assert.match(publish, /github\.event\.release\.tag_name/);
  assert.match(publish, /refs\/tags\/v/);
  assert.match(publish, /package\.json/);
  assert.match(publish, /git status --porcelain/);
  assert.match(publish, /npm publish/);
});

test('every node test suite is assigned to a CI bucket', async () => {
  const packageInfo = JSON.parse(await readFile(join(packageRoot, 'package.json'), 'utf8'));

  // Suites, not every module under test/: helpers/ and fixtures/ are support
  // code that node loads without defining tests. Walked recursively so a nested
  // suite cannot hide, and across the extensions node collects.
  const SUITE = /\.test\.(?:js|mjs|cjs)$/;
  const files = [];
  const walk = async (dir, prefix) => {
    for (const entry of await readdir(dir, { withFileTypes: true })) {
      if (entry.isDirectory()) {
        if (entry.name === 'helpers' || entry.name === 'fixtures') continue;
        await walk(join(dir, entry.name), `${prefix}${entry.name}/`);
      } else if (SUITE.test(entry.name)) {
        files.push(`test/${prefix}${entry.name}`);
      }
    }
  };
  await walk(join(packageRoot, 'test'), '');
  assert.ok(files.length > 0, 'test/ must still hold node suites');

  const scriptFiles = (script) =>
    packageInfo.scripts[script].match(/test\/[\w./-]+\.test\.(?:js|mjs|cjs)/g) ?? [];

  // Exemptions need a reason on the line, so widening this list is a decision
  // rather than a quiet edit. Every entry below skips on Windows by
  // construction; the full run's skip count is what shows that.
  const POSIX_ONLY = new Map([
    ['test/release.test.js', 'drives scripts/release.sh; its cases skip without a POSIX shell runner']
  ]);
  // Windows-sensitive suites: they exercise host installers and spawn-based
  // plumbing, which is where Windows breakage actually shows up.
  const WINDOWS_EXTRAS = [
    'test/dsh-home-patch.test.js',
    'test/dsh-hook.test.js',
    'test/dsh-preset.test.js',
    'test/dsh-preset-bundle.test.js',
    'test/mcp-client-matrix.test.js',
    'test/mcp-state-command.test.js',
    'test/tarball-install.test.js'
  ];

  const fast = scriptFiles('test:fast');
  const integration = scriptFiles('test:integration');
  const windowsCore = scriptFiles('test:windows:core');
  const buckets = [...fast, ...integration, ...windowsCore];
  const assigned = new Set(buckets);

  assert.deepEqual(
    windowsCore.filter((file) => !fast.includes(file) && !integration.includes(file)),
    WINDOWS_EXTRAS,
    'the Windows job must not shrink back to the two PR buckets'
  );
  // A renamed file leaves a dangling entry that nothing else reports.
  assert.deepEqual(
    buckets.filter((file) => !files.includes(file)),
    [],
    'every test suite named in an npm script must exist'
  );
  assert.deepEqual(
    [...POSIX_ONLY.keys()].filter((file) => !files.includes(file)),
    [],
    'every POSIX-only exemption must name a suite that exists'
  );
  assert.deepEqual(
    [...POSIX_ONLY.values()].filter((reason) => reason.trim().length === 0),
    [],
    'every POSIX-only exemption needs a reason'
  );
  assert.deepEqual(
    files.filter((file) => !assigned.has(file) && !POSIX_ONLY.has(file)),
    [],
    'assign each test suite to test:fast, test:integration or test:windows:core'
  );
  assert.deepEqual(
    [...POSIX_ONLY.keys()].filter((file) => assigned.has(file)),
    [],
    'a POSIX-only suite must not also claim a Windows bucket'
  );
  // A second patterned bucket would mean another set of cases silently dropped
  // out of the Windows PR path.
  assert.deepEqual(
    ['test:fast', 'test:integration', 'test:windows:core']
      .filter((script) => packageInfo.scripts[script].includes('--test-name-pattern')),
    ['test:integration'],
    'test:integration is the only bucket allowed to run a name-pattern subset'
  );
});
