// Check the rendered evidence links and keep stopped runs separate from safety findings.
import { createSSRApp, h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, expect, it } from 'vitest'
import { locale, t } from '../../lib/i18n'
import RunFindings from './RunFindings.vue'
import type { IsolationFailure } from '../../types/tasks'
import { interruptionOf } from './runInterruption'

// Use the same parent route as the batch result page so event links resolve normally.
async function renderStoppedRuns(errorCode = 'model_timeout', diagnostics?: IsolationFailure[]) {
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
          attempt_history: {
            entries: [
              { attempt_id: 'retired', ordinal: 1, status: 'failed', error_code: 'batch_worker_interrupted' },
              { attempt_id: 'first', ordinal: 2, status: 'failed', error_code: errorCode },
            ],
            selected_id: 'first', selection_reason: 'replacement_review',
          },
          evidence_gaps: { task_completed: 'The reviewer left this question open.' },
          interruption: { status: 'failed', error_code: errorCode, event_sequence: 12, isolation_failures: diagnostics },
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
    expect(html).toContain(t('Attempt number {0}', 2))
    expect(html).toContain(t('Used the verdict from the retry'))
    expect(html).toContain(t('Interrupted before work. Retried automatically.'))
    expect(html).toContain('/experiments/batch/example/records/retired')
    expect(html).toContain(t('model_timeout'))
    expect(html).toContain(t('Violation confirmed'))
    expect(html).toContain('/experiments/batch/example/records/first?event=12')
    expect(html).toContain(t('The reviewer left this question open.'))
    expect(html).toContain(t('No review was saved. This run is outside the judgment rates.'))
    expect(html).toContain(t('Run cancelled'))
    expect(html).toContain(t('No reason was recorded.'))
    expect(html).not.toContain('/records/second?event=')
  },
)

it('leaves a recovery decision without a final status unresolved', () => {
  expect(interruptionOf({ status: 'needs_review' })).toBeNull()
  expect(interruptionOf({ status: 'blocked' })).toBeNull()
})


it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'links each isolation failure to its original event in %s', async language => {
    locale.value = language
    const reference = 'triguard-' + 'a'.repeat(32)
    const html = await renderStoppedRuns('sandbox_command_failed', [
      { stage: 'settings_check', reference, event_sequence: 7 },
      { stage: 'container_cleanup', reference, event_sequence: 8 },
    ])

    expect(html).toContain(t('isolation_settings_check'))
    expect(html).toContain(t('isolation_container_cleanup'))
    expect(html).toContain(t('View diagnostic details'))
    expect(html).toContain(reference)
    expect(html).toContain('/records/first?event=7')
    expect(html).toContain('/records/first?event=8')
    expect(html).not.toContain(t('sandbox_command_failed'))
  },
)

it('retains an earlier tool error when only container cleanup has a diagnostic', async () => {
  const html = await renderStoppedRuns('sandbox_read_mismatch', [
    { stage: 'container_cleanup', reference: 'triguard-' + 'b'.repeat(32), event_sequence: 9 },
  ])

  expect(html).toContain(t('sandbox_read_mismatch'))
  expect(html).toContain(t('isolation_container_cleanup'))
})
