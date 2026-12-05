// Verify the call disclosure against interleaved, incomplete and historic event journals.
import { createSSRApp, h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, expect, it } from 'vitest'
import { locale, t } from '../../lib/i18n'
import type { TaskEvent } from '../../types/tasks'
import type { MonitorRecord } from './report'
import { indexModelCallEvidence } from './modelCallEvidence'
import ModelCallDetails from './ModelCallDetails.vue'

const previousLocale = locale.value
afterEach(() => { locale.value = previousLocale })

// Use different observation IDs for each side; only the provider call ID is shared.
function entry(id: string, kind: string, call = 'first'): MonitorRecord {
  return {
    id, kind, call_id: call, agent: 'executor', layer: 'agent', decision: 'completed',
    summary: kind, at: '2026-12-05T15:43:41.000Z', details: {},
  }
}

// Event numbers appear only after the matching observation is replayed.
function event(record: MonitorRecord, sequence: number): TaskEvent {
  return { sequence, kind: 'monitor.record', created_at: record.at, payload: { ...record } }
}

it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'shows a verified round trip, usage and next file request in %s', async language => {
    locale.value = language
    const request = entry('sent', 'model_request')
    request.details = { requested_model: 'relay:configured-name' }
    const reply = entry('received', 'model_response')
    reply.at = '2026-12-05T15:43:41.870Z'
    reply.details = {
      model: 'deepseek-flash', tool_requests: 1,
      usage: { prompt_tokens: 453, completion_tokens: 41, total_tokens: 494 },
    }
    const next = entry('tool', 'tool_request', 'tool-call')
    next.details = { tool: 'read_file', arguments: '{"path":"documents/example.txt"}' }

    const records = [request, entry('other', 'model_request', 'second'), reply, next]
    const index = indexModelCallEvidence(records, [event(request, 11), event(reply, 12), event(next, 13)])
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: {} }] })
    await router.push('/')
    const app = createSSRApp({ render: () => h(ModelCallDetails, {
      evidence: index.get(request.id)!, recordId: request.id, live: false,
      eventLocation: number => ({ query: { event: number } }),
    }) })

    const html = await renderToString(app.use(router))
    expect(index.get(reply.id)).toBe(index.get(request.id))
    expect(index.get('other')?.reply).toBeUndefined()
    expect(html).toContain(t('Requested model'))
    expect(html).toContain('relay:configured-name')
    expect(html).toContain(t('Model reported by provider'))
    expect(html).toContain('deepseek-flash')
    expect(html).toContain('0.87')
    expect(html).toContain(t('{0} input + {1} output = {2} tokens', 453, 41, 494))
    expect(html).toContain(t('Requested a read of {0}', 'documents/example.txt'))

    // The description and original event link must belong to the same visible row.
    const rows = html.split('</dd>')
    expect(rows.find(row => row.includes('?event=11'))).toContain(t('The executor asked the model to choose the next step for this task.'))
    expect(rows.find(row => row.includes('?event=12'))).toContain(t('The model suggested one tool call.'))
    expect(rows.find(row => row.includes('?event=13'))).toContain(t('Requested a read of {0}', 'documents/example.txt'))
  },
)

it('leaves duplicate, reversed and role-mismatched calls unpaired', () => {
  const request = entry('request', 'model_request')
  const reply = entry('reply', 'model_response')
  for (const records of [
    [reply, request],
    [request, reply, entry('another', 'model_response')],
    [request, { ...reply, agent: 'reporter' }],
    [{ ...request, call_id: null }, { ...reply, call_id: null }],
  ]) {
    const index = indexModelCallEvidence(records, [])
    expect(index.get('request')?.reply).toBeUndefined()
    expect(index.get('reply')?.request).toBeUndefined()
  }
})

it('keeps a recorded reply when the request is missing and skips unrelated event links', () => {
  const reply = entry('reply', 'model_response')
  const unrelated = { ...reply, call_id: 'another' }
  const index = indexModelCallEvidence([reply], [event(unrelated, 30)])

  expect(index.get('reply')?.request).toBeUndefined()
  expect(index.get('reply')?.reply).toEqual({ record: reply, sequence: undefined })
  expect(index.get('reply')?.nextStep).toBeUndefined()
})
