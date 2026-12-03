import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { promisify } from 'node:util';

import { packageRoot } from '../src/lib/paths.js';
import { main } from '../src/cli.js';
import { relaySignals } from '../src/lib/project-runner.js';
import { skipWithoutShell } from './shell-capability.js';

const execFileAsync = promisify(execFile);
const cliEntry = join(packageRoot, 'bin', 'cowork-flow.js');

async function createProjectWithFakeRunner(t, runnerBody) {
  const tempDir = await mkdtemp(join(tmpdir(), 'cowork-flow-board-passthrough-'));
  t.after(async () => {
    await rm(tempDir, { recursive: true, force: true });
  });

  const project = join(tempDir, 'project');
  const workflowDir = join(project, '.cowork-flow');
  await mkdir(workflowDir, { recursive: true });
  await writeFile(
    join(workflowDir, 'run'),
    ['#!/bin/sh', runnerBody, 'exit 0'].join('\n'),
    { encoding: 'utf8', mode: 0o755 }
  );
  // A nested subdirectory proves the walk-up resolution.
  const nested = join(project, 'nested', 'deep');
  await mkdir(nested, { recursive: true });
  return { project, nested };
}

test('project board is declared as a read-only passthrough project command', async () => {
  const { COMMANDS } = await import('../src/commands/registry.js');
  const command = COMMANDS.find((entry) => entry.path.join(' ') === 'project board');
  assert.ok(command, 'the registry declares no `project board` command');
  assert.equal(command.passthrough, true);
  assert.match(command.summary, /Read-only/);
  assert.ok(
    command.notes.some((note) => note.toLowerCase().includes('read-only')),
    'help must state that the board never mutates state'
  );
});

test('project board help renders without spawning a runner', async () => {
  const lines = [];
  const code = await main(['project', 'board', '--help'], {
    io: {
      writeOut: (message) => lines.push(message),
      writeErr: () => {},
    },
  });
  assert.equal(code, 0);
  const help = lines.join('');
  assert.match(help, /cwf project board \[args\.\.\.\]/);
  assert.match(help, /Read-only/);
});

test('project board passthrough executes the nearest project runner with its args', async (t) => {
  if (skipWithoutShell(t)) return;
  const { nested } = await createProjectWithFakeRunner(
    t,
    'echo "PASSTHROUGH $@"\n'
  );

  const { stdout } = await execFileAsync(
    process.execPath,
    [cliEntry, 'project', 'board', '--json', '--archive', '5'],
    { cwd: nested, encoding: 'utf8' }
  );
  assert.match(stdout, /PASSTHROUGH board --json --archive 5/);
});

test('project board relays the runner exit code', async (t) => {
  if (skipWithoutShell(t)) return;
  const { project } = await createProjectWithFakeRunner(t, 'exit 7');

  const outcome = await new Promise((resolveRun) => {
    execFile(
      process.execPath,
      [cliEntry, 'project', 'board'],
      { cwd: project, encoding: 'utf8' },
      (error) => {
        resolveRun({ code: error ? error.code : 0 });
      }
    );
  });
  assert.equal(outcome.code, 7);
});

test('relaySignals forwards interrupts to the child and detaches after exit', async () => {
  const { EventEmitter } = await import('node:events');
  const child = new EventEmitter();
  const kills = [];
  child.kill = (signal) => kills.push(signal);

  const beforeInt = process.listenerCount('SIGINT');
  const beforeTerm = process.listenerCount('SIGTERM');
  const detach = relaySignals(child);
  assert.equal(process.listenerCount('SIGINT'), beforeInt + 1);
  assert.equal(process.listenerCount('SIGTERM'), beforeTerm + 1);

  // Invoke the registered listeners directly (no OS signal needed, works on
  // every platform): each one must forward its signal to the child.
  process.listeners('SIGINT').pop()();
  process.listeners('SIGTERM').pop()();
  assert.deepEqual(kills, ['SIGINT', 'SIGTERM']);

  // Detaching (what runProjectRunner does in its child 'exit' handler)
  // removes both listeners: a later event reaches nobody.
  detach();
  assert.equal(process.listenerCount('SIGINT'), beforeInt);
  assert.equal(process.listenerCount('SIGTERM'), beforeTerm);
});

test('project board fails clearly outside a cowork-flow project', async (t) => {
  const tempDir = await mkdtemp(join(tmpdir(), 'cowork-flow-board-noroot-'));
  t.after(async () => {
    await rm(tempDir, { recursive: true, force: true });
  });

  await assert.rejects(
    execFileAsync(process.execPath, [cliEntry, 'project', 'board'], {
      cwd: tempDir,
      encoding: 'utf8',
    }),
    /no \.cowork-flow\/ found/
  );
});
