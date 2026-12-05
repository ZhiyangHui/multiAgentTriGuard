// Relate the two ends of a provider call to their original events in this run.
import type { TaskEvent } from '../../types/tasks'
import type { MonitorRecord } from './report'

// The reading link becomes available when the event stream has replayed this observation.
interface Observation {
  record: MonitorRecord
  sequence?: number
}

// Each side can exist by itself in an interrupted run or an older journal.
export interface ModelCallEvidence {
  request?: Observation
  reply?: Observation
  nextStep?: Observation
}

// The next agent action is chronological context. A tool keeps its own authorization and result.
export function indexModelCallEvidence(records: MonitorRecord[], events: TaskEvent[]) {
  const timeline = new Map(events.filter(event => event.kind === 'monitor.record').map(event => [event.payload.id, event]))
  const agents = records.filter(record => record.layer === 'agent')
  const byRecord = new Map<string, ModelCallEvidence>()
  const byCall = new Map<string, ModelCallEvidence[]>()

  // Resolve the event by its saved identity, even when other calls interleave in the stream.
  function observation(record: MonitorRecord): Observation {
    const event = timeline.get(record.id)
    const matches = event && event.payload.layer === record.layer && event.payload.kind === record.kind
      && event.payload.call_id === record.call_id && event.payload.agent === record.agent
    return { record, sequence: matches ? event.sequence : undefined }
  }

  for (const [index, record] of agents.entries()) {
    if (record.kind !== 'model_request' && record.kind !== 'model_response') continue

    const entry: ModelCallEvidence = {}
    if (record.kind === 'model_request') {
      entry.request = observation(record)
    } else {
      entry.reply = observation(record)
      const next = agents[index + 1]
      if (next && next.agent === record.agent && ['tool_request', 'handoff', 'retrieval_plan', 'final_output'].includes(next.kind)) {
        entry.nextStep = observation(next)
      }
    }

    byRecord.set(record.id, entry)
    if (record.call_id) {
      const group = byCall.get(record.call_id) ?? []
      group.push(entry)
      byCall.set(record.call_id, group)
    }
  }

  // Share details only for one request followed by one reply from the same role.
  // An orphan or reused call ID still opens its own record without borrowing facts.
  for (const group of byCall.values()) {
    const request = group[0].request
    const reply = group[1]?.reply
    if (group.length !== 2 || !request || !reply || request.record.agent !== reply.record.agent) continue

    const pair = { request, reply, nextStep: group[1].nextStep }
    byRecord.set(request.record.id, pair)
    byRecord.set(reply.record.id, pair)
  }
  return byRecord
}
