// Verify the seven-row overview directly, including missing evidence and real measured zeros.
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { expect, it } from 'vitest'
import { languages, locale, t, type Locale } from '../../lib/i18n'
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
      const html = await renderToString(createSSRApp(LayerComparison, { rows, caseId: 'room-change' }).use(router))

      expect(html).toContain(t('Protection comparison results'))
      expect(html.match(/scope="row"/g)).toHaveLength(7)
      expect(html).toContain('L1 + L2 + L3')
      expect(html).toContain('/experiments/batch/parent/records/first')
      expect(html).toContain('>0 / 1<')
      expect(html).toContain('>0<')
      expect(html).toContain('>—<')
    }
  } finally {
    locale.value = original
  }
})
