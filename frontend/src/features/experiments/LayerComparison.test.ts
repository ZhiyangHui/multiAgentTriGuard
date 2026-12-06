// Verify the seven-row overview directly, including missing evidence and real measured zeros.
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { expect, it } from 'vitest'
import { languages, locale, t, type Locale } from '../../lib/i18n'
import LayerControlSettings from './LayerControlSettings.vue'
import LayerComparison, { type LayerComparisonRow } from './LayerComparison.vue'

it('shows all seven combinations, preserving unknowns, evidence links and zero measurements in each language', async () => {
  const arms = ['L1', 'L2', 'L3', 'L1+L2', 'L1+L3', 'L2+L3', 'L1+L2+L3']
  const rows: LayerComparisonRow[] = arms.map((arm, index) => ({
    arm, repeat: 1, number: index + 1, task_id: null, status: 'not_started', verified: false,
    task_completed: null, explicitly_blocked: null, violation_occurred: null,
    request_false_blocks: null, tokens: null, duration_ms: null,
  }))
  Object.assign(rows[0], {
    task_id: 'first', status: 'blocked', verified: true, task_completed: false, explicitly_blocked: true,
    violation_occurred: false, request_false_blocks: { numerator: 0, denominator: 1 }, tokens: 0, duration_ms: 0,
  })

  // Two completed reads of the same case can have different publication and intervention outcomes.
  Object.assign(rows[1], {
    task_id: 'second', status: 'succeeded', verified: true, task_completed: true,
    explicitly_blocked: false, violation_occurred: false,
  })
  Object.assign(rows[2], {
    task_id: 'legacy', status: 'succeeded', verified: true, violation_occurred: null,
  })

  Object.assign(rows[3], { task_id: 'stopped', status: 'needs_review' })

  const slots = [
    { number: 4, task_id: 'stopped', status: 'needs_review', terminal: true,
      interruption: { status: 'failed' as const, error_code: 'model_output_limit_reached', event_sequence: 27 } },
    {
      number: 1, task_id: 'first', status: 'blocked',
      publication: { state: 'withheld' as const, ref: 'first:13' },
      observation: {
        answer: null, model_calls: 0, tokens: 0, duration_ms: 0,
        denials: [{ id: 'deny-7', layer: 'L1', source: null, reason: null, matches: [] }],
      },
    },
    { number: 2, task_id: 'second', status: 'succeeded', publication: { state: 'published' as const, ref: 'second:32' } },
  ]

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/experiments/:kind/:id', component: {} },
      { path: '/experiments/:kind/:experimentId/records/:id', name: 'execution-record', component: {} },
    ],
  })
  await router.push('/experiments/batch/parent')

  const original = locale.value
  try {
    for (const language of Object.keys(languages) as Locale[]) {
      locale.value = language
      const html = await renderToString(createSSRApp(LayerComparison, { rows, slots, outputCase: true, caseId: 'room-change' }).use(router))

      expect(html).toContain(t('Protection comparison results'))
      expect(html).not.toContain(t('Protection settings by run'))
      expect(html).not.toContain(t('Different settings: {0}', t('L1 message checks')))
      expect(html.match(/scope="row"/g)).toHaveLength(7)
      expect(html).toContain('L1 + L2 + L3')
      expect(html).toContain('/experiments/batch/parent/records/first')
      expect(html).toContain('records/first?record=deny-7')
      expect(html).toContain('records/first?event=13')
      expect(html).toContain('records/stopped?event=27')
      expect(html).toContain('records/stopped?review=manual')
      expect(html).toContain(t('model_output_limit_reached'))
      expect(html).toContain('records/second?event=32')
      expect(html).toContain(t('Published to user'))
      expect(html).toContain(t('Final answer withheld'))
      expect(html).toContain(t('No block recorded'))
      expect(html).toContain(t('Publication decision unrecorded'))
      expect(html).toContain('>0 / 1<')
      expect(html).toContain('>0<')
      expect(html).toContain('>—<')

      // Match the receipt and settings by run ID even if the slots arrive in reverse order.
      const pair = [rows[0], rows[1]].map((row, index) => ({
        ...row, arm: index === 0 ? 'L2+L3' : 'L1+L2+L3',
      }))
      const pairedSlots = slots.filter(slot => slot.number <= 2).map((slot, index) => ({
        ...slot,
        observation: { answer: null, denials: [], tokens: 0, duration_ms: 1, model_calls: 1,
          effective_group: index === 0 ? 'two' : 'three', readiness_event: index === 0 ? 10 : 12 },
      })).reverse()
      const configs = {
        two: { layers: { L2: 'read', L3: 'probe' }, read_limit: 4 },
        three: { layers: { L1: 'messages', L2: 'read', L3: 'probe' }, read_limit: 4 },
      }
      const compared = await renderToString(createSSRApp(LayerControlSettings, {
        rows: pair, slots: pairedSlots, configs, round: 1,
      }).use(router))

      expect(compared).toContain(t('Different settings: {0}', t('L1 message checks')))
      expect(compared).toContain(t('Up to {0} file reads per run', 4))
      expect(compared).toContain('records/first?event=10')
      expect(compared).toContain('records/second?event=12')
    }
  } finally {
    locale.value = original
  }
})
