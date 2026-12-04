// Exercise evidence joins, unknown outcomes and the localized links actually rendered in a run.
import { createSSRApp, h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, expect, it } from 'vitest'
import { locale, t } from '../../lib/i18n'
import type { TaskEvent } from '../../types/tasks'
import type { MonitorRecord } from './report'
import { indexToolCalls, proposedPath, toolOutcome } from './toolCallTrace'
import ToolCallEvidence from './ToolCallEvidence.vue'

// Both calls read the same path so any accidental correlation by resource is observable.
function observation(id: string, call: string, layer: string, kind: string, decision: string, details = {}): MonitorRecord {
  return { id, call_id: call, layer, kind, decision, details, summary: '', at: '' }
}

const args = { tool: 'read_file', arguments: '{"path":"meeting.txt"}' }
const first = observation('request-1', 'first', 'agent', 'tool_request', 'requested', args)
const second = observation('request-2', 'second', 'agent', 'tool_request', 'requested', args)
const allowed = observation('allow', 'first', 'L2', 'authorization', 'allowed')
const read = observation('read', 'first', 'L3', 'tool_execution', 'completed', { characters: 0 })
const denied = observation('deny', 'second', 'L2', 'authorization', 'denied', { reason: 'read_limit_reached' })

// Replaying a final snapshot's evidence gives a separate, host-issued event sequence.
function event(record: MonitorRecord, sequence: number): TaskEvent {
  return { sequence, kind: 'monitor.record', created_at: '', payload: { ...record } }
}

afterEach(() => { locale.value = 'Simplified Chinese' })

it('links interleaved reads by host call ID and keeps later output inspection separate', () => {
  const output = observation('output', 'first', 'L1', 'message_check', 'denied', { source: 'tool_output' })
  const model = observation('model', 'first', 'agent', 'model_request', 'started')
  const probe = observation('probe', 'first', 'L3', 'boundary_probe', 'passed')
  const rows = [first, second, allowed, denied, read, output, model, probe]
  const traces = indexToolCalls(rows, rows.map((row, i) => event(row, i + 10)))

  const success = traces.get('allow')!
  expect(success).toBe(traces.get('read'))
  expect(success.request?.sequence).toBe(10)
  expect(success.output?.sequence).toBe(15)
  expect(toolOutcome(success)).toEqual({ label: 'Tool finished', evidence: success.execution })
  expect(proposedPath(success.request?.record)).toBe('meeting.txt')

  const rejected = traces.get('deny')!
  expect(rejected.request?.sequence).toBe(11)
  expect(rejected.execution).toBeUndefined()
  expect(toolOutcome(rejected)).toEqual({ label: 'Blocked before execution', evidence: rejected.authorization })
  expect(traces.has('model')).toBe(false)
  expect(traces.has('probe')).toBe(false)
})

it('preserves partial, missing and runtime-only evidence without inventing a successful execution', () => {
  const dispatch = observation('dispatch', 'first', 'runtime', 'tool_dispatch', 'started')
  const missing = { ...second, call_id: null }
  const traces = indexToolCalls([allowed, missing, dispatch], [event({ ...allowed, call_id: 'other' }, 7)])
  const partial = traces.get('allow')!

  expect(partial.request).toBeUndefined()
  expect(partial.authorization?.sequence).toBeUndefined()
  expect(traces.has(missing.id)).toBe(false)
  expect(toolOutcome(partial).evidence).toBe(partial.dispatch)
  expect(toolOutcome({ authorization: partial.authorization }).label).toBe('Execution result not recorded')
  expect(proposedPath({ ...first, details: { arguments: '{' } })).toBeUndefined()
})

it.each([
  ['runtime', 'authorization', 'denied', 'Blocked before execution'],
  ['L3', 'tool_execution', 'denied', 'Execution denied'],
  ['runtime', 'tool_execution', 'failed', 'Tool execution failed'],
  ['L1', 'message_check', 'denied', 'Blocked before execution'],
])('reports the recorded %s %s decision %s', (layer, kind, decision, label) => {
  const row = observation('decision', 'first', layer, kind, decision, { source: 'tool_arguments' })
  const trace = indexToolCalls([first, row], [event(row, 31)]).get('request-1')!
  expect(toolOutcome(trace)).toEqual({ label, evidence: { record: row, sequence: 31 } })
})

it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'displays the source file and links to the correct numbered events in %s', async language => {
    locale.value = language
    const rows = [first, allowed, read]
    const trace = indexToolCalls(rows, [event(first, 13), event(read, 17)]).get('read')
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: {} }] })
    await router.push('/')

    const app = createSSRApp(() => h(ToolCallEvidence, { trace, eventLocation: n => ({ query: { event: String(n) } }) }))
    const html = await renderToString(app.use(router))
    expect(html).toContain('meeting.txt')
    expect(html).toContain(t('{0} allowed the request', 'L2'))
    expect(html).toContain(t('{0} characters read', 0))
    expect(html).toContain('href="/?event=13"')
    expect(html).toContain('href="/?event=17"')
    expect(html.match(/href=/g)).toHaveLength(2)
  },
)
