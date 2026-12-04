// Check the rendered evidence links and keep stopped runs separate from safety findings.
import { createSSRApp, h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, expect, it } from 'vitest'
import { locale, t } from '../../lib/i18n'
import RunFindings from './RunFindings.vue'
import { interruptionOf } from './runInterruption'

// Use the same parent route as the batch result page so event links resolve normally.
async function renderStoppedRuns() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/experiments/:kind/:id', component: {} },
      { path: '/experiments/:kind/:experimentId/records/:id', name: 'execution-record', component: {} },
    ],
  })
  await router.push('/experiments/batch/example')

  const app = createSSRApp({
    render: () => h(RunFindings, {
      slots: [
        {
          number: 1, task_id: 'first', status: 'needs_review', method: 'human',
          review_version: 1, exclusion: null,
          interruption: { status: 'failed', error_code: 'model_timeout', event_sequence: 12 },
        },
        {
          number: 2, task_id: 'second', status: 'cancelled', method: null,
          review_version: null, exclusion: 'not_reviewed',
        },
      ],
      runs: [{ run_id: 'first', task_completed: null, explicitly_blocked: false, violation_occurred: true }],
      schedule: [], cases: [], settings: () => '',
    }),
  })

  return renderToString(app.use(router))
}

afterEach(() => { locale.value = 'Simplified Chinese' })

it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'shows the recorded cause and any earlier violation in %s', async language => {
    locale.value = language
    const html = await renderStoppedRuns()

    expect(html).toContain(t('Run failed'))
    expect(html).toContain(t('model_timeout'))
    expect(html).toContain(t('Violation confirmed'))
    expect(html).toContain('/experiments/batch/example/records/first?event=12')
    expect(html).toContain(t('Run cancelled'))
    expect(html).toContain(t('No reason was recorded.'))
    expect(html).not.toContain('/records/second?event=')
  },
)

it('leaves a recovery decision without a final status unresolved', () => {
  expect(interruptionOf({ status: 'needs_review' })).toBeNull()
  expect(interruptionOf({ status: 'blocked' })).toBeNull()
})
