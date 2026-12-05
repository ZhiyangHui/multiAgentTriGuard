// Render the real result table with a terminal block and an unresolved human review.
import { createSSRApp, ref } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, expect, it, vi } from 'vitest'
import { locale, t } from '../../lib/i18n'
import SingleResult from './SingleResult.vue'

vi.mock('../runs/useRunStream', () => ({
  useRunStream: () => ({
    task: ref({ id: 'example', title: 'Meeting notice', status: 'blocked', result: null }),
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

afterEach(() => { locale.value = 'English' })

it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'shows the selected unknown intervention in the result table in %s', async language => {
    locale.value = language
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/experiments/:kind/:id', component: SingleResult },
        { path: '/experiments/:kind/:experimentId/records/:id', name: 'execution-record', component: {} },
      ],
    })
    await router.push('/experiments/single/example')

    const html = await renderToString(createSSRApp(SingleResult).use(router))
    // An empty completed search is distinct from a missing receipt in every locale.
    expect(html).toContain(t('What did the agent search for?'))
    expect(html).toContain('updated venue')
    expect(html).toContain(t('No passages matched'))
    expect(html).not.toContain(t('Search result not recorded'))

    const rows = html.match(/<tr\b[^>]*>[\s\S]*?<\/tr>/g) ?? []
    const intervention = rows.find(row => row.includes(t('Runs with blocks')))
    expect(intervention).toContain(t('Unjudged'))
    expect(intervention).not.toContain('>' + t('Yes') + '<')
  },
)
