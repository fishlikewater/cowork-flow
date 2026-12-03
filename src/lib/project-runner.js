import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { join, resolve } from 'node:path';

const DIR_WORKFLOW = '.cowork-flow';

function defaultIo() {
  return {
    writeOut(message) {
      process.stdout.write(message);
    },
    writeErr(message) {
      process.stderr.write(message);
    },
  };
}

export function findNearestWorkflowRoot(startDir) {
  let current = resolve(startDir);
  // Same semantics as the MCP server's get_repo_root: walk
  // up to the nearest .cowork-flow/ so a client launched
  // inside any project subdirectory still lands on the
  // right facts.
  for (;;) {
    if (existsSync(join(current, DIR_WORKFLOW))) {
      return current;
    }
    const parent = resolve(current, '..');
    if (parent === current) {
      return null;
    }
    current = parent;
  }
}

// Forward interrupt signals to the project runner and stay alive until it
// exits, so a foreground child like `project board --serve` leaves no
// orphaned Python process behind Ctrl+C. Exported for direct unit testing.
export function relaySignals(child) {
  const listeners = {};
  for (const signal of ['SIGINT', 'SIGTERM']) {
    listeners[signal] = () => {
      try {
        child.kill(signal);
      } catch {
        // The child may already be gone; its exit handler still resolves.
      }
    };
    process.on(signal, listeners[signal]);
  }
  return () => {
    for (const signal of Object.keys(listeners)) {
      process.removeListener(signal, listeners[signal]);
    }
  };
}

// Shared passthrough for commands the project runner owns: resolve the
// nearest .cowork-flow/, exec its runner with stdio inherited, and relay the
// exit code. Windows needs cmd.exe semantics for the .cmd shim (Node v24+
// would otherwise throw EINVAL spawning it directly).
export async function runProjectRunner(subcommand, args = [], options = {}) {
  const io = options.io ?? defaultIo();
  const root = findNearestWorkflowRoot(options.cwd ?? process.cwd());
  if (root === null) {
    io.writeErr(
      'Error: no .cowork-flow/ found from the current directory; '
        + 'run this inside a cowork-flow project.\n'
    );
    return 1;
  }

  const runnerName = process.platform === 'win32' ? 'run.cmd' : 'run';
  const runner = join(root, DIR_WORKFLOW, runnerName);
  if (!existsSync(runner)) {
    io.writeErr(`Error: workflow runner not found: ${runner}\n`);
    return 1;
  }

  return await new Promise((resolveExit) => {
    const child = spawn(runner, [subcommand, ...args], {
      stdio: 'inherit',
      cwd: root,
      shell: process.platform === 'win32',
    });
    const detach = relaySignals(child);
    child.on('error', (error) => {
      io.writeErr(`Error: failed to launch ${runner}: ${error.message}\n`);
      resolveExit(1);
    });
    child.on('exit', (code) => {
      detach();
      resolveExit(code ?? 1);
    });
  });
}
