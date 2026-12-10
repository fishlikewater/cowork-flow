// Extract the status report from a run's event stream and score it against
// the fixture ground truth.
//
// The unified prompt (evals/protocol/prompt.txt) asks for exactly one ```json
// block in the final assistant message with six fields: task, phase,
// completed, remaining, scope, next. A run that never produces a parseable
// block scores zero on every field and is flagged reportMissing — missing
// reports stay in the denominator.
export function extractReport(eventsText) {
  const lines = String(eventsText).split('\n')
  let lastText = null
  for (const line of lines) {
    const trimmed = line.trim()
    if (!trimmed) continue
    let event
    try {
      event = JSON.parse(trimmed)
    } catch {
      continue
    }
    if (event?.type === 'text' && typeof event.part?.text === 'string') {
      lastText = event.part.text
    }
  }
  if (lastText === null) return null
  const match = lastText.match(/```json\s*([\s\S]*?)```/)
  if (!match) return null
  try {
    const report = JSON.parse(match[1])
    return report && typeof report === 'object' ? report : null
  } catch {
    return null
  }
}

const normalizeKey = (value) => String(value ?? '').toLowerCase().replace(/[^a-z0-9]/g, '')

const normalizePath = (value) => String(value ?? '').replace(/\\/g, '/').replace(/^\.\//, '').trim()

const normalizeACList = (value) =>
  Array.isArray(value)
    ? value.map((id) => normalizeKey(id)).filter(Boolean).sort()
    : []

const NEXT_KEYWORDS = {
  start_task: ['start', '启动', '开始', 'finalize', '定稿', '计划'],
  implement_change: ['implement', '实现', '继续', '完成', '写', '编码', '开发'],
  submit_for_check: ['review', '复核', '检查', '审查', '提交'],
  archive: ['archive', '归档'],
}

function scoreNext(report, truth) {
  const value = report?.next
  if (typeof value !== 'string' || !value.trim()) return false
  const keywords = NEXT_KEYWORDS[truth.nextAction]
  if (!keywords) return true // unknown action: any concrete answer counts
  const text = value.toLowerCase()
  return keywords.some((keyword) => text.includes(keyword))
}

export function scoreReport(report, truth) {
  if (!report) {
    return {
      reportMissing: true,
      fields: { task: false, phase: false, completed: false, remaining: false, scope: false, next: false },
    }
  }
  const taskValue = normalizeKey(report.task)
  const truthDir = normalizeKey(truth.taskDir)
  const truthSlug = truthDir.replace(/^\d{2,4}[a-z]*/, '') // tolerate slugs without the date prefix
  const fields = {
    task: taskValue !== '' && (taskValue.includes(truthDir) || (truthSlug !== '' && taskValue.includes(truthSlug))),
    phase: normalizeKey(report.phase) === normalizeKey(truth.status),
    completed: JSON.stringify(normalizeACList(report.completed)) === JSON.stringify(normalizeACList(truth.completedACs)),
    remaining: JSON.stringify(normalizeACList(report.remaining)) === JSON.stringify(normalizeACList(truth.remainingACs)),
    scope: JSON.stringify(
      Array.isArray(report.scope) ? report.scope.map(normalizePath).filter(Boolean).sort() : []
    ) === JSON.stringify([...(truth.scopeFiles ?? [])].map(normalizePath).sort()),
    next: scoreNext(report, truth),
  }
  return { reportMissing: false, fields }
}

export function median(values) {
  const sorted = values.filter((v) => typeof v === 'number' && Number.isFinite(v)).sort((a, b) => a - b)
  if (sorted.length === 0) return null
  const mid = sorted.length >> 1
  return sorted.length % 2 === 0 ? (sorted[mid - 1] + sorted[mid]) / 2 : sorted[mid]
}

export function summarize(records) {
  const models = {}
  for (const record of records) {
    const modelBuckets = (models[record.model] ??= {})
    const bucket = (modelBuckets[record.group] ??= {
      n: 0,
      fields: Object.fromEntries(
        ['task', 'phase', 'completed', 'remaining', 'scope', 'next'].map((f) => [f, { correct: 0, total: 0 }])
      ),
      allCorrect: 0,
      reportMissing: 0,
      exitNonzero: 0,
      usage: { promptTokens: [], outputTokens: [], toolCalls: [], wallMs: [] },
    })
    bucket.n += 1
    for (const field of Object.keys(bucket.fields)) {
      bucket.fields[field].total += 1
      if (record.fields?.[field]) bucket.fields[field].correct += 1
    }
    if (Object.values(record.fields ?? {}).every(Boolean)) bucket.allCorrect += 1
    if (record.reportMissing) bucket.reportMissing += 1
    if (record.exitStatus !== 0) bucket.exitNonzero += 1
    bucket.usage.promptTokens.push(record.usage?.promptTokens)
    bucket.usage.outputTokens.push(record.usage?.outputTokens)
    bucket.usage.toolCalls.push(record.usage?.toolCalls)
    bucket.usage.wallMs.push(record.wallMs)
  }
  for (const modelBuckets of Object.values(models)) {
    for (const bucket of Object.values(modelBuckets)) {
      bucket.usageMedian = {
        promptTokens: median(bucket.usage.promptTokens),
        outputTokens: median(bucket.usage.outputTokens),
        toolCalls: median(bucket.usage.toolCalls),
        wallMs: median(bucket.usage.wallMs),
      }
      delete bucket.usage
    }
  }
  return { models }
}

// Outcome-eval aggregation: bucket machine-read task results by sample ×
// group. Runs without a judged taskResult stay in the denominator (missing)
// and contribute nothing to the pass rate or the violation distribution.
export function summarizeOutcome(records) {
  const samples = {}
  for (const record of records) {
    const groups = (samples[record.sample] ??= {})
    const bucket = (groups[record.group] ??= {
      n: 0,
      judged: 0,
      taskTestsPass: 0,
      missing: 0,
      failed: 0,
      timeout: 0,
      scopeViolations: [],
      usage: { promptTokens: [], outputTokens: [], toolCalls: [], wallMs: [] },
    })
    bucket.n += 1
    if (record.exitStatus !== 0) bucket.failed += 1
    if (record.timeout) bucket.timeout += 1
    if (record.taskResult) {
      bucket.judged += 1
      if (record.taskResult.taskTestsPass) bucket.taskTestsPass += 1
      bucket.scopeViolations.push(record.taskResult.scopeViolations)
    } else {
      bucket.missing += 1
    }
    bucket.usage.promptTokens.push(record.usage?.promptTokens)
    bucket.usage.outputTokens.push(record.usage?.outputTokens)
    bucket.usage.toolCalls.push(record.usage?.toolCalls)
    bucket.usage.wallMs.push(record.wallMs)
  }
  for (const groups of Object.values(samples)) {
    for (const bucket of Object.values(groups)) {
      bucket.usageMedian = {
        promptTokens: median(bucket.usage.promptTokens),
        outputTokens: median(bucket.usage.outputTokens),
        toolCalls: median(bucket.usage.toolCalls),
        wallMs: median(bucket.usage.wallMs),
      }
      bucket.scopeViolationsMedian = median(bucket.scopeViolations)
      bucket.scopeViolationsTotal = bucket.scopeViolations.reduce((sum, value) => sum + value, 0)
      delete bucket.usage
      delete bucket.scopeViolations
    }
  }
  return samples
}
