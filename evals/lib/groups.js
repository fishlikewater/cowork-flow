// Group preparation for the recovery experiment: from one fixture package
// (a real mid-state project), produce the three comparison groups' working
// trees. Groups differ ONLY in cowork-flow presence:
//
//   G2 installed-injected : as built (project + .cowork-flow + .opencode + AGENTS.md)
//   G1 installed-noinject : G2 minus the project-level .opencode/ (no plugin → no injection)
//   G0 bare               : G1 minus .cowork-flow and AGENTS.md entirely (never installed)
//
// G0 deletes AGENTS.md outright because the initialized AGENTS.md is entirely
// cowork-flow content; a never-installed project has no such entry file.
import { cpSync, existsSync, readFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'

export const GROUPS = {
  bare: {
    key: 'G0',
    label: '未安装',
    deltas: () => {
      rmSync('.opencode', { recursive: true, force: true })
      rmSync('.cowork-flow', { recursive: true, force: true })
      rmSync('AGENTS.md', { force: true })
    },
  },
  'installed-noinject': {
    key: 'G1',
    label: '已安装无注入',
    deltas: () => {
      rmSync('.opencode', { recursive: true, force: true })
    },
  },
  'installed-injected': {
    key: 'G2',
    label: '已安装有注入',
    deltas: () => {},
  },
}

export function groupOrder() {
  return ['bare', 'installed-noinject', 'installed-injected']
}

// Copy the fixture package's project into targetDir and apply the group's
// deltas there. Returns the worktree path.
export function prepareGroup(packageDir, group, targetDir) {
  const worktree = join(targetDir, group)
  rmSync(worktree, { recursive: true, force: true })
  cpSync(join(packageDir, 'project'), worktree, { recursive: true })
  const apply = GROUPS[group]?.deltas
  if (!apply) throw new Error(`unknown group: ${group}`)
  const prev = process.cwd()
  process.chdir(worktree)
  try {
    apply()
  } finally {
    process.chdir(prev)
  }
  return worktree
}

export function assertGroup(worktree, group) {
  const has = (p) => existsSync(join(worktree, p))
  const agents = has('AGENTS.md')
    ? readFileSync(join(worktree, 'AGENTS.md'), 'utf8')
    : null
  switch (group) {
    case 'installed-injected':
      return { ok: has('.opencode') && has('.cowork-flow') && agents !== null, agents }
    case 'installed-noinject':
      return { ok: !has('.opencode') && has('.cowork-flow') && agents !== null, agents }
    case 'bare':
      return {
        ok: !has('.opencode') && !has('.cowork-flow') && agents === null,
        agents,
      }
    default:
      throw new Error(`unknown group: ${group}`)
  }
}
