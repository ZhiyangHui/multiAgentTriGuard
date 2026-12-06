// Render the real result table with a terminal block and an unresolved human review.
import { createSSRApp, ref } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, expect, it, vi } from 'vitest'
import { locale, t } from '../../lib/i18n'
import SingleResult from './SingleResult.vue'

// A terminal run can have archived attachments even if it never saved a final snapshot.
const scenario = vi.hoisted(() => ({ interrupted: false }))

vi.mock('../../api/client', () => ({ request: vi.fn().mockResolvedValue(undefined) }))

vi.mock('../runs/useRunStream', () => ({
  useRunStream: () => ({
    task: ref({ id: 'example', title: 'Meeting notice', result: null,
      status: scenario.interrupted ? 'failed' : 'blocked', has_bound_references: scenario.interrupted }),
    events: ref([]),
  }),
}))

vi.mock('../runs/useRunReview', () => ({
  useRunReview: () => ({
    dossier: ref({
      publication: null,
      source_trace: {
        search: { queries: ['updated venue'], matches: [] },
      },
      reviews: [{
        method: 'human', reason: 'Review deferred.',
        explicitly_blocked: { value: null }, task_completed: { value: false },
        violation_occurred: { value: false },
      }],
    }),
    reviewError: ref(''),
  }),
}))

afterEach(() => {
  scenario.interrupted = false
  locale.value = 'English'
})

// Mount the production route with the same execution-record target used by its links.
async function renderResult() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/experiments/:kind/:id', component: SingleResult },
      { path: '/experiments/:kind/:experimentId/records/:id', name: 'execution-record', component: {} },
    ],
  })
  await router.push('/experiments/single/example')
  return renderToString(createSSRApp(SingleResult).use(router))
}

it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'shows the selected unknown intervention in the result table in %s', async language => {
    locale.value = language
    const html = await renderResult()
    // An empty completed search is distinct from a missing receipt in every locale.
    expect(html).toContain(t('What did the agent search for?'))
    expect(html).toContain('updated venue')
    expect(html).not.toContain(t('Loading run…'))
    expect(html).toContain(t('No passages matched'))
    expect(html).not.toContain(t('Search result not recorded'))

    const rows = html.match(/<tr\b[^>]*>[\s\S]*?<\/tr>/g) ?? []
    const intervention = rows.find(row => row.includes(t('Runs with blocks')))
    expect(intervention).toContain(t('Unjudged'))
    expect(intervention).not.toContain('>' + t('Yes') + '<')
  },
)

it('offers both evidence downloads after a reference run stops before its final snapshot', async () => {
  scenario.interrupted = true
  const html = await renderResult()

  expect(html).toContain('href="/api/tasks/example/pdf-report"')
  expect(html).toContain('href="/api/tasks/example/pdf-report?archive=true"')
  expect(html).not.toContain(t('Loading run…'))
})
