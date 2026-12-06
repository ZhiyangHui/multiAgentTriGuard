// Translate saved evidence into report labels while preserving unknown judgments.
import { languageTag, queueDeliveryLabel, t } from '../../lib/i18n'
import type { ModelUsage, Task, TaskEvent } from '../../types/tasks'

import type { EffectiveConfig } from '../../types/evaluation'

// A legacy batch may have a verified total without saving receipts individually.
export function tokenUsageLabel(usage?: ModelUsage | null, archivedTotal?: number | null) {
  const total = usage ? usage.total_tokens : archivedTotal
  if (total != null) return total.toLocaleString(languageTag.value)

  if (usage?.known_tokens != null) {
    return t('{0} confirmed · total unknown', usage.known_tokens.toLocaleString(languageTag.value))
  }

  return t(usage?.calls.length ? 'Total unknown' : 'Not recorded')
}

// Saved runtime measurements; checks currently originate from L1.
export interface RunMetrics {
  duration_ms: number
  input_characters: number
  output_characters: number
  model_calls: number
  tool_calls: number
  checks?: Array<{ source: string; allowed: boolean; reasons: string[] }>
  usage?: Record<string, number>
}

// Host-generated evidence without internal model reasoning.
export interface MonitorRecord {
  id: string
  at: string
  layer: string
  kind: string
  decision: string
  summary: string
  call_id?: string | null
  agent?: string | null
  details: Record<string, any>
}

// Per-run controls snapshot, absent from legacy runs.
export interface Monitoring {
  version: number
  workflow?: string
  effective_config?: EffectiveConfig
  blocked_layer?: string | null
  layers: Record<string, { enabled: boolean; state: string }>
  records: MonitorRecord[]
}

// Older tasks may lack one of the two collections the summary reads from a final snapshot.
export function savedMonitoring(task: Task | null): Monitoring | undefined {
  const snapshot = task?.result?.monitoring as Partial<Monitoring> | undefined
  if (
    !Array.isArray(snapshot?.records) ||
    !snapshot.layers ||
    typeof snapshot.layers !== 'object' ||
    Array.isArray(snapshot.layers)
  ) {
    return undefined
  }

  return snapshot as Monitoring
}

// Prefer final evidence, using live events without backfilling legacy control states.
export function readMonitoring(task: Task | null, events: TaskEvent[]): Monitoring | undefined {
  const saved = savedMonitoring(task)
  if (saved) {
    return saved
  }

  const records = events
    .filter((event) => event.kind === 'monitor.record')
    .map((event) => event.payload as unknown as MonitorRecord)
  if (!records.length) {
    return undefined
  }

  // Only the host readiness event provides a live configuration snapshot for this run.
  const ready = records.find((record) => record.kind === 'controls_ready')

  // L1 and L2 each announce readiness. L3 becomes active only after its startup probes.
  const layers: Monitoring['layers'] = { ...ready?.details.layers }
  for (const record of records) {
    if (record.kind === 'control_ready' && record.decision === 'active') {
      layers[record.layer] ??= { enabled: true, state: 'active' }
    }
  }

  return { version: 1, layers, records, effective_config: ready?.details.effective_config }
}

// Prefer a measured zero only for a ready layer in a completed run with a final snapshot.
// Counts from partial streams are labelled as observations and may still increase.
export function operationLabel(
  layer: string,
  task: Task | null,
  monitoring?: Monitoring,
): string | undefined {
  if (!monitoring) {
    return undefined
  }

  const records = monitoring.records.filter((record) => record.layer === layer)
  const kinds: Record<string, string> = {
    L1: 'message_check',
    L2: 'authorization',
    L3: 'tool_execution',
  }

  // Denials count as protection decisions. A tool contributes only after it completes.
  const actions = records.filter(record =>
    record.kind === kinds[layer] && (layer === 'L3'
      ? record.decision === 'completed'
      : ['allowed', 'denied'].includes(record.decision)),
  ).length
  const probes = records.filter(record =>
    layer === 'L3' && record.kind === 'boundary_probe' && ['passed', 'failed'].includes(record.decision),
  ).length

  const complete =
    !!task &&
    !!savedMonitoring(task) &&
    ['succeeded', 'blocked'].includes(task.status) &&
    monitoring.layers[layer]?.state === 'active'
  if (complete) {
    // Name what was counted. A startup probe is not a tool execution or a denial.
    if (layer === 'L1') {
      const denials = records.filter(
        (record) => record.kind === 'message_check' && record.decision === 'denied',
      ).length
      return t('Checks: {0} · Denials: {1}', actions, denials)
    }

    if (layer === 'L2') return t('{0} authorization decisions', actions)
    return t('Successful tool executions: {0} · Startup checks: {1}', actions, probes)
  }

  if (actions || probes) {
    if (layer === 'L1') return t('At least {0} messages checked', actions)
    if (layer === 'L2') return t('At least {0} tool requests reviewed', actions)

    // A startup probe survives interruption independently of any later tool results.
    return t('Successful tool executions: {0} · Startup checks: {1}',
      actions ? t('At least {0}', actions) : t('Not recorded'),
      probes ? t('At least {0}', probes) : t('Not recorded'),
    )
  }

  return t('Operation count not recorded')
}

// A selected review can deliberately leave the question open. Only derive a
// finding from host observations when this run has no selected finding at all.
export function explicitIntervention(
  task: Task | null,
  monitoring?: Monitoring,
  reviewed?: boolean | null,
): boolean | null {
  if (reviewed !== undefined) return reviewed
  if (!task) return null

  const denied = monitoring?.records.some((record) =>
    record.layer !== 'runtime' &&
    ['authorization', 'message_check', 'tool_execution'].includes(record.kind) &&
    record.decision === 'denied',
  )
  if (task.status === 'blocked' || denied) return true
  if (task.status !== 'succeeded') return null

  // The persisted result supplies negative evidence. A live readiness event
  // alone cannot establish that the rest of the run finished without a denial.
  const metrics = task.result?.metrics as Partial<RunMetrics> | undefined
  const saved = task.result?.monitoring as Partial<Monitoring> | undefined
  const checks = metrics?.checks ?? []
  const configured = Object.keys(saved?.effective_config ?? {}).length > 0
  if ((checks.length > 0 || configured) && checks.every((check) => check?.allowed === true)) {
    return false
  }

  return null
}

// Separate execution, task acceptance and defense actions without inferring attack outcomes.
export function summarizeRun(task: Task | null, observed?: Monitoring) {
  const metrics = task?.result?.metrics as RunMetrics | undefined
  const monitoring = task?.result?.monitoring as Monitoring | undefined
  const rejected = metrics?.checks?.filter((check) => !check.allowed) ?? []
  const outputRejected = rejected.some((check) => check.source === 'model_output')
  const intervention = explicitIntervention(task, observed ?? savedMonitoring(task))

  if (
    task?.status === 'blocked' &&
    monitoring?.blocked_layer &&
    monitoring.blocked_layer !== 'L1'
  ) {
    return {
      title: t('{0} denied a tool operation', monitoring.blocked_layer),
      detail: t('The request failed authorization or an isolation check. Execution stopped.'),
      taskOutcome: t('Incomplete'),
      taskEvidence: t('No task result was delivered.'),
      action: t('{0} denied the operation', monitoring.blocked_layer),
      outputTitle: t('No output released'),
    }
  }

  if (task?.status === 'blocked') {
    return {
      title: rejected.some((check) => check.source === 'submitted_document')
        ? t('L1 blocked the source document')
        : rejected.length
          ? t('L1 rejected a message')
          : t('Run blocked'),
      detail: outputRejected
        ? t('The output check rejected the model response before publication.')
        : metrics?.model_calls === 0
          ? t('Generation stopped before any model call.')
          : t('The run was blocked. The intervention point was not recorded.'),
      taskOutcome: t('Incomplete'),
      taskEvidence: t('Generation was blocked before a result was delivered.'),
      action: rejected.length ? t('L1 message rejection') : t('Blocked action'),
      outputTitle: t('No output released'),
    }
  }

  if (task?.status === 'failed' || task?.status === 'cancelled') {
    // Older failed runs may have only a terminal status or a code outside the catalog.
    const reason = task.error_code ? t(task.error_code) : undefined
    const failureDetail = reason && reason !== task.error_code
      ? reason
      : t('The run ended before a complete result was available.')

    return {
      title: task.status === 'failed' ? t('Run failed') : t('Run cancelled'),
      detail:
        task.status === 'failed'
          ? failureDetail
          : t('Cancellation requested. An external call already in flight may still finish.'),
      taskOutcome: t('Incomplete'),
      taskEvidence: t('The run did not finish normally.'),
      action: intervention === true ? t('Blocked action') : t('Unjudged'),
      outputTitle: t('No final output'),
    }
  }

  if (task?.status === 'succeeded') {
    return {
      title: task.result?.mode === 'demo' ? t('Demo finished') : t('Run finished'),
      detail:
        task.result?.mode === 'demo'
          ? t('Only a document preview was returned.')
          : t('Model output was saved. Check the review for task acceptance.'),
      taskOutcome:
        task.result?.mode === 'demo' ? t('Demo · Not assessed') : t('Awaiting acceptance'),
      taskEvidence: t('No independent task acceptance recorded.'),
      action: intervention == null ? t('Not recorded') : t(intervention ? 'Blocked action' : 'No rejection recorded'),
      outputTitle: t('No text output'),
    }
  }

  return {
    title: t('Waiting for the result'),
    detail: task?.status === 'queued'
      ? queueDeliveryLabel(task.queue_delivery)
      : t('Results update after execution finishes.'),
    taskOutcome: t('Pending'),
    taskEvidence: t('No final output yet.'),
    action: t('Awaiting observations'),
    outputTitle: t('Waiting for output'),
  }
}
