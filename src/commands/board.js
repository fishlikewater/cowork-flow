import { runProjectRunner } from '../lib/project-runner.js';

// Thin entry: everything after `cwf project board` goes to the project
// runner unchanged; the project's `run board` owns the flags and output.
export async function runProjectBoard(args = [], options = {}) {
  return await runProjectRunner('board', args, options);
}
