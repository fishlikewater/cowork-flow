import { runProjectRunner } from '../lib/project-runner.js';

export async function runMcpState(args, options = {}) {
  return await runProjectRunner('mcp-state', args, options);
}
