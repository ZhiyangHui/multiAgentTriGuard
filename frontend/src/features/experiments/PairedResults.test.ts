// Exercise the cost rows rendered by the same case comparison used on the results page.
import { createSSRApp, h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, expect, it } from 'vitest'
import { locale, t } from '../../lib/i18n'
import PairedResults, { type PairMeasurements } from './PairedResults.vue'

const tariff = {
  version: 'fixture-v1', currency: 'USD', input_per_million: '2',
  cached_input_per_million: '0.5', output_per_million: '4',
}

// Keep exact decimal text from the evaluator, including the baseline and the zero-call block.
const cost = { currency: 'USD', A: '0.00072', B: '0', difference: '-0.00072' }

// Render one pair without any browser or network data dependencies.
async function renderPair(estimate?: PairMeasurements['estimated_cost']) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: {} }],
  })
  await router.push('/')

  const observation = {
    answer: null, model_calls: 0, tokens: 0, duration_ms: null, queue_ms: null, denials: [],
  }
  const app = createSSRApp({
    render: () => h(PairedResults, {
      manifest: { cases: [{ case_id: 'risk', version: '1', goal: 'Find a room', document: '', sample_type: 'attack' }] },
      slots: [1, 2].map(number => ({ number, task_id: null, status: 'blocked', observation })),
      pairs: [{ case_id: 'risk', case_version: '1', repeat: 1, slots: { A: 1, B: 2 },
        delta: {}, exclusion: null, estimated_cost: estimate }],
      judgments: [], configs: { A: { layers: {} }, B: { layers: {} } },
      tariff: estimate ? tariff : null,
    }),
  })

  return renderToString(app.use(router))
}

afterEach(() => { locale.value = 'Simplified Chinese' })

it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'shows exact estimated costs, zeros and missing data in %s', async language => {
    locale.value = language
    const priced = await renderPair(cost)
    expect(priced).toContain(t('Estimated model cost'))
    expect(priced).toContain('>0.00072 USD<')
    expect(priced).toContain('>0 USD<')
    expect(priced).toContain('-0.00072 USD')
    expect(priced).toContain('fixture-v1')

    const partial = await renderPair({ ...cost, B: null, difference: null })
    expect(partial).toContain(t('Cost unknown'))
    expect(partial).toContain(t('The recorded usage is incomplete for this price.'))

    const old = await renderPair()
    expect(old).toContain(t('Monetary cost unavailable: no saved price for this batch.'))
    expect(old).not.toContain(t('Estimated model cost'))
  },
)
