// Read-only diagnostic plugin for the injection probe (evals/probe).
//
// cowork-flow's OpenCode injection reaches the model through the system
// prompt, not through the `--format json` event stream, so the probe needs
// this plugin to observe prompt assembly.
//
// Ordering matters: plugins from the global config directory load BEFORE
// project plugins (verified in host logs), so a naive capture inside
// `experimental.chat.system.transform` serializes the system array before the
// project plugin pushes the injection. Instead, this plugin keeps a live
// reference to the array during each transform and writes the array's final
// contents when the bus reports `session.idle` — strictly after every
// transform of the turn has run.
//
// It appends one JSON line per idle event to the file named by
// CWF_PROBE_CAPTURE, never modifies the prompt and never throws outward:
// observation must not break assembly.
//
// OpenCode calls every export of a plugin module as a factory, so this file
// exports exactly one function.
import { appendFileSync } from 'node:fs'

export const SystemCaptureProbe = async () => {
  const pending = []
  return {
    "experimental.chat.system.transform": async (_input, output) => {
      if (!Array.isArray(output?.system)) return
      pending.push(output.system)
    },
    "event": async ({ event }) => {
      if (!event || event.type !== 'session.idle' || pending.length === 0) return
      const file = process.env.CWF_PROBE_CAPTURE
      if (!file) return
      try {
        appendFileSync(file, JSON.stringify({ systems: pending.splice(0) }) + '\n', { encoding: 'utf8' })
      } catch {
        // Observation only.
      }
    },
  }
}
