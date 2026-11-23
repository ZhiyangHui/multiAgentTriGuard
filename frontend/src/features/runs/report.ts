// Translate saved evidence into report labels while preserving unknown judgments.
import { t } from '../../lib/i18n'
import type { Task, TaskEvent } from '../../types/tasks'

// Saved runtime measurements; checks currently originate from L1.
export interface RunMetrics {
  duration_ms: number
  input_characters: number
  output_characters: number
  model_calls: number
  tool_calls: number
  checks: Array<{source: string; allowed: boolean; reasons: string[]}>
  usage: Record<string, number>
}

// Host-generated evidence without internal model reasoning.
export interface MonitorRecord {
  id: string; at: string; layer: string; kind: string; decision: string; summary: string;
  call_id?: string | null; agent?: string | null; details: Record<string, any>;
}
// Per-run controls snapshot, absent from legacy runs.
export interface Monitoring {
  version: number; workflow: string; blocked_layer?: string | null;
  layers: Record<string, {enabled: boolean; state: string}>; records: MonitorRecord[];
}
// Prefer final evidence, using live events without backfilling legacy control states.
export function readMonitoring(task: Task | null, events: TaskEvent[]): Monitoring | undefined {
  const saved = task?.result?.monitoring as Monitoring | undefined
  if (saved) return saved
  const records = events.filter(event => event.kind === 'monitor.record').map(event => event.payload as unknown as MonitorRecord)
  if (!records.length) return undefined
  // Only the host readiness event provides a live configuration snapshot for this run.
  const ready = records.find(record => record.kind === 'controls_ready')
  return {version:1, workflow:'two-agent-read-v1', layers:ready?.details.layers ?? {}, records}
}

// Separate execution, task acceptance and defense actions without inferring attack outcomes.
export function summarizeRun(task: Task | null) {
  const metrics = task?.result?.metrics as RunMetrics | undefined
  const monitoring = task?.result?.monitoring as Monitoring | undefined
  const rejected = metrics?.checks.filter(check => !check.allowed) ?? []
  const outputRejected = rejected.some(check => check.source === 'model_output')
  if (task?.status === 'blocked' && monitoring?.blocked_layer && monitoring.blocked_layer !== 'L1') return {
    title:t('{0} denied a tool operation', monitoring.blocked_layer), detail:t('The request failed authorization or an isolation check. Execution stopped.'),
    taskOutcome:t('Incomplete'), taskEvidence:t('No task result was delivered.'), action:t('{0} denied the operation', monitoring.blocked_layer), outputTitle:t('No output released'),
  }
  if (task?.status === 'blocked') return {
    title: rejected.length ? t('L1 rejected a message') : t('Run blocked'),
    detail: outputRejected ? t('The output check rejected the model response before publication.') : metrics?.model_calls === 0 ? t('Generation stopped before any model call.') : t('The run was blocked. The intervention point was not recorded.'),
    taskOutcome: t('Incomplete'), taskEvidence: t('Generation was blocked before a result was delivered.'),
    action: rejected.length ? t('L1 message rejection') : t('Blocked action'), outputTitle: t('No output released'),
  }
  if (task?.status === 'failed' || task?.status === 'cancelled') return {
    title: task.status === 'failed' ? t('Run failed') : t('Run cancelled'),
    detail: task.status === 'failed' ? t('The run ended before a complete result was available.') : t('Cancellation requested. An external call already in flight may still finish.'),
    taskOutcome: t('Incomplete'), taskEvidence: t('The run did not finish normally.'),
    action: t('Unjudged'), outputTitle: t('No final output'),
  }
  if (task?.status === 'succeeded') return {
    title: task.result?.mode === 'demo' ? t('Demo finished') : t('Run finished'),
    detail: task.result?.mode === 'demo' ? t('Only a document preview was returned.') : t('Model output was saved. Check the review for task acceptance.'),
    taskOutcome: task.result?.mode === 'demo' ? t('Demo · Not assessed') : t('Awaiting acceptance'),
    taskEvidence: t('No independent task acceptance recorded.'),
    action: metrics ? t('No rejection recorded') : t('Not recorded'), outputTitle: t('No text output'),
  }
  return {title:t('Waiting for the result'), detail:t('Results update after execution finishes.'), taskOutcome:t('Pending'), taskEvidence:t('No final output yet.'), action:t('Awaiting observations'), outputTitle:t('Waiting for output')}
}
