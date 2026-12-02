// Keep the summary, evidence entry and detail sections consistent for both experiment types.
import { createSSRApp, h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { describe, expect, it } from 'vitest'

import type { ExperimentKind } from '../../app/experimentRoutes'
import { t } from '../../lib/i18n'
import ExperimentReport, { type ComparisonGroup } from './ExperimentReport.vue'

// Render with the parent route so the single-record link can be checked as well as its label.
async function renderReport(kind: ExperimentKind, groups: ComparisonGroup[]) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/experiments/:kind/:id', component: ExperimentReport },
      { path: '/experiments/:kind/:experimentId/records/:id', name: 'execution-record', component: {} },
    ],
  })

  await router.push('/experiments/' + kind + '/parent')

  const app = createSSRApp({
    render: () => h(ExperimentReport, { name: 'Meeting room', groups }, {
      export: () => 'Download',
      evaluation: () => 'Evidence',
      statistics: () => 'Model calls',
    }),
  })

  app.use(router)
  return renderToString(app)
}

describe('experiment result layout', () => {
  it('keeps the same reading order and evidence entry for verdicts and aggregate counts', async () => {
    const single: ComparisonGroup = {
      key: 'single', heading: 'Result', settings: 'L2', deniedRead: false,
      counts: [{ label: 'Completed' }, { label: 'Blocked' }, { label: 'Unjudged' }],
      records: [{ id: 'first', label: 'First run' }],
    }
    const batch: ComparisonGroup = {
      ...single,
      counts: [
        { yes: 1, known: 1, unknown: 1 },
        { yes: 0, known: 2, unknown: 0 },
        { yes: 0, known: 0, unknown: 2 },
      ],
      records: [...single.records, { id: 'second', label: 'Second run' }],
    }

    const direct = await renderReport('single', [single])
    const multiple = await renderReport('batch', [batch])

    for (const html of [direct, multiple]) {
      let previous = -1
      for (const label of [
        'Run outcomes', 'View execution records', 'Task completions', 'Runs with blocks',
        'Runs with violations', 'Run configuration', 'Export', 'Detailed metrics', 'Run statistics',
      ]) {
        const current = html.indexOf(t(label))
        expect(current, label).toBeGreaterThan(previous)
        previous = current
      }
    }

    // Unknown outcomes retain their own counts. A single saved verdict needs no denominator.
    expect(direct).toContain('/experiments/single/parent/records/first')
    expect(direct).toContain('Completed')
    expect(multiple).toContain('aria-expanded="false"')
    expect(multiple).toContain(t('{0} unjudged', 2))
  })
})
