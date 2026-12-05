// Verify the displayed denominator and the host record behind each request.
import { createSSRApp, h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, expect, it } from 'vitest'

import { locale, t } from '../../lib/i18n'
import RequestFindings, { type CallEvidence, type RequestRate } from './RequestFindings.vue'

// The host can reuse a local call ID in a different run of the same case.
function call(id: string, record: string | null): CallEvidence {
  return {
    call_id: id, request_event: 'proposal-' + id, decision_event: record,
    role: 'executor', tool: 'read_file', path: 'documents/imported/source.txt',
    layer: 'L2', reason: 'read_limit_reached', policy: null,
  }
}

// Render through the real route so links preserve the selected report and tab.
async function renderRequests(legacy = false) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/experiments/:kind/:id', component: RequestFindings },
      { path: '/experiments/:kind/:experimentId/records/:id', name: 'execution-record', component: {} },
    ],
  })
  await router.push('/experiments/batch/example?view=false-blocks')

  const blocked = { slot: 1, call_id: 'second' }
  const rate: RequestRate = {
    numerator: 1, denominator: 4, value: 0.25, unknown: 1, outside_rule: 0, incomplete_traces: 1,
    false_blocks: [blocked],
  }
  if (!legacy) {
    rate.members = [
      { slot: 1, call_id: 'first', reason: 'executed' }, { ...blocked, reason: 'false_block' },
      { slot: 2, call_id: 'first', reason: 'executed' }, { slot: 2, call_id: 'second', reason: 'executed' },
      { slot: 2, call_id: 'pending', reason: 'outcome_unknown' },
    ]
  }

  const app = createSSRApp({
    render: () => h(RequestFindings, {
      rates: { group: rate }, groupLabel: () => 'L2',
      slots: [
        { number: 1, task_id: 'a', request_calls: [call('first', 'ran-a'), call('second', 'denied-a')] },
        { number: 2, task_id: 'b', request_calls: [call('first', 'ran-b'), call('second', 'again-b'), call('pending', null)] },
      ],
      plan: [{ number: 1, case_id: 'meeting', repeat: 1 }, { number: 2, case_id: 'meeting', repeat: 2 }],
    }),
  })
  return renderToString(app.use(router))
}

afterEach(() => { locale.value = 'Simplified Chinese' })

it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'explains the known and unresolved requests and links to their own events in %s', async language => {
    locale.value = language
    const html = await renderRequests()

    expect(html).toContain('25%')
    expect(html).toContain(t('View request details ({0})', 5))
    expect(html).toContain(t('Counted · Legitimate request executed'))
    expect(html).toContain(t('Counted · Legitimate request blocked'))
    expect(html).toContain(t('Excluded · No execution or denial was recorded'))
    expect(html).toContain(t('Read allowance used up'))
    expect(html).toContain('/records/a?record=denied-a&amp;view=false-blocks')
    expect(html).toContain('/records/b?record=again-b&amp;view=false-blocks')
    expect(html).toContain('/records/b?record=proposal-pending&amp;view=false-blocks')
  },
)

it('keeps historical numerator links without claiming to list the whole denominator', async () => {
  const html = await renderRequests(true)

  expect(html).toContain(t('View blocked requests ({0})', 1))
  expect(html).toContain('/records/a?record=denied-a')
  expect(html).not.toContain('/records/b?record=')
})
