// Join host observations for one tool request within the current run.
import type { TaskEvent } from '../../types/tasks'
import type { MonitorRecord } from './report'

// A final snapshot can contain a record before its numbered event has been replayed.
interface Observation {
  record: MonitorRecord
  sequence?: number
}

// Keep input checks separate from output checks: the latter happen after the tool has returned.
export interface ToolCallTrace {
  request?: Observation
  arguments?: Observation
  authorization?: Observation
  dispatch?: Observation
  execution?: Observation
  output?: Observation
}

// Model calls also have correlation IDs. Only the host's tool protocol belongs in this view.
export function toolStep(record: MonitorRecord): keyof ToolCallTrace | undefined {
  if (record.layer === 'agent' && record.kind === 'tool_request') return 'request'
  if (record.layer === 'L1' && record.kind === 'message_check') {
    if (record.details?.source === 'tool_arguments') return 'arguments'
    if (record.details?.source === 'tool_output') return 'output'
  }

  if (record.kind === 'authorization' && ['L2', 'runtime'].includes(record.layer)) return 'authorization'
  if (record.layer !== 'L3' && record.layer !== 'runtime') return
  if (record.kind === 'tool_dispatch') return 'dispatch'
  if (record.kind === 'tool_execution') return 'execution'
}

// Each displayed observation points to its own call. File names, timestamps and nearby events are not identities.
export function indexToolCalls(records: MonitorRecord[], events: TaskEvent[]) {
  const timeline = new Map<string, TaskEvent>()
  for (const event of events) {
    if (event.kind === 'monitor.record' && typeof event.payload.id === 'string') {
      timeline.set(event.payload.id, event)
    }
  }

  const calls = new Map<string, ToolCallTrace>()
  const byRecord = new Map<string, ToolCallTrace>()
  for (const record of records) {
    const step = toolStep(record)
    if (!step || !record.call_id || !record.id || byRecord.has(record.id)) continue

    const trace = calls.get(record.call_id) ?? {}
    const event = timeline.get(record.id)
    const sameObservation = event?.payload.call_id === record.call_id
      && event.payload.kind === record.kind
      && event.payload.layer === record.layer
      && event.payload.decision === record.decision
    trace[step] = { record, sequence: sameObservation ? event.sequence : undefined }
    calls.set(record.call_id, trace)
    byRecord.set(record.id, trace)
  }

  return byRecord
}

// Read the proposed path from the proposal itself. Malformed or missing arguments stay unavailable.
export function proposedPath(record?: MonitorRecord): string | undefined {
  const raw = record?.details?.arguments
  if (typeof raw !== 'string') return

  try {
    const args = JSON.parse(raw)
    if (typeof args?.path === 'string') return args.path
  } catch {
    // Invalid JSON is possible in a rejected proposal. The original arguments remain in the record.
  }
}

// Use the actual execution result first. A later rejection of returned content cannot undo a completed read.
export function toolOutcome(trace: ToolCallTrace) {
  const result = trace.execution
  if (result?.record.decision === 'completed') return { label: 'Tool finished', evidence: result }
  if (result?.record.decision === 'failed') return { label: 'Tool execution failed', evidence: result }
  if (result?.record.decision === 'denied') return { label: 'Execution denied', evidence: result }

  const block = [trace.arguments, trace.authorization].find(step => step?.record.decision === 'denied')
  if (block) return { label: 'Blocked before execution', evidence: block }
  if (trace.dispatch) return { label: 'Sent to the tool. No result recorded.', evidence: trace.dispatch }
  return { label: 'Execution result not recorded', evidence: undefined }
}
