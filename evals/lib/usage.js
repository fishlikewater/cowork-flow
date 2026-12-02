// Parse model usage out of an OpenCode `run --format json` event stream.
//
// Verified against OpenCode 1.1.53 (2026-12-01 probe): every line is one JSON
// object with top-level keys `type`/`timestamp`/`sessionID`/`part`; per-step
// usage rides on `step_finish` events at `part.tokens` (with `part.tokens.cache`)
// and money at `part.cost`; every tool invocation emits one `tool_use` event.
// Injection never appears in this stream, so this module is only about cost.
//
// `promptTokens` is the billing-facing prompt size (`input + cache.read +
// cache.write`); summing bare `input` across steps of one run double-counts
// the growing conversation.

export function parseUsage(jsonlText) {
  let steps = 0
  let toolCalls = 0
  let inputTokens = 0
  let outputTokens = 0
  let reasoningTokens = 0
  let cacheReadTokens = 0
  let cacheWriteTokens = 0
  let cost = 0

  for (const line of String(jsonlText).split('\n')) {
    const trimmed = line.trim()
    if (!trimmed) continue
    let event
    try {
      event = JSON.parse(trimmed)
    } catch {
      continue
    }
    if (!event || typeof event !== 'object') continue
    const part = event.part && typeof event.part === 'object' ? event.part : {}
    if (event.type === 'tool_use') {
      toolCalls += 1
      continue
    }
    if (event.type !== 'step_finish' || !part.tokens || typeof part.tokens !== 'object') {
      continue
    }
    steps += 1
    inputTokens += numberOrZero(part.tokens.input)
    outputTokens += numberOrZero(part.tokens.output)
    reasoningTokens += numberOrZero(part.tokens.reasoning)
    const cache = part.tokens.cache && typeof part.tokens.cache === 'object' ? part.tokens.cache : {}
    cacheReadTokens += numberOrZero(cache.read)
    cacheWriteTokens += numberOrZero(cache.write)
    cost += numberOrZero(part.cost)
  }

  if (steps === 0) {
    throw new Error('parseUsage: no step_finish event with tokens found in the stream')
  }

  return {
    steps,
    toolCalls,
    inputTokens,
    outputTokens,
    reasoningTokens,
    cacheReadTokens,
    cacheWriteTokens,
    promptTokens: inputTokens + cacheReadTokens + cacheWriteTokens,
    cost,
  }
}

function numberOrZero(value) {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}
