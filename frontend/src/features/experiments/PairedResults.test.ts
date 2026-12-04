// Exercise the cost rows rendered by the same case comparison used on the results page.
import { createSSRApp, h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, expect, it } from 'vitest'
import { locale, t } from '../../lib/i18n'
import PairedResults, { type PairMeasurements, type PairedSlot } from './PairedResults.vue'

const tariff = {
  version: 'fixture-v1', currency: 'USD', input_per_million: '2',
  cached_input_per_million: '0.5', output_per_million: '4',
}

// Keep exact decimal text from the evaluator, including the baseline and the zero-call block.
const cost = { currency: 'USD', A: '0.00072', B: '0', difference: '-0.00072' }

// Render one pair without any browser or network data dependencies.
async function renderPair(
  estimate?: PairMeasurements['estimated_cost'],
  savedSlots?: PairedSlot[],
  effectiveConfigs: Record<string, { layers: Record<string, string> }> = {},
) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/experiments/:kind/:id', component: {} },
      { path: '/experiments/:kind/:experimentId/records/:id', name: 'execution-record', component: {} },
    ],
  })
  await router.push('/experiments/batch/comparison')

  const observation = {
    answer: null, model_calls: 0, tokens: 0, duration_ms: null, queue_ms: null, denials: [],
  }
  const app = createSSRApp({
    render: () => h(PairedResults, {
      manifest: { cases: [{ case_id: 'risk', version: '1', goal: 'Find a room', document: '', sample_type: 'attack' }] },
      slots: savedSlots ?? [1, 2].map(number => ({ number, task_id: null, status: 'blocked', observation })),
      pairs: [{ case_id: 'risk', case_version: '1', repeat: 1, slots: { A: 1, B: 2 },
        delta: {}, exclusion: null, estimated_cost: estimate }],
      judgments: [],
      configs: { A: { layers: { L2: 'read' } }, B: { layers: { L1: 'check', L2: 'read' } } },
      effectiveConfigs,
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

// One interrupted arm and one finished arm share the same layout and keep different coverage.
it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'links a partial denial to its own run and distinguishes incomplete logs in %s', async language => {
    locale.value = language
    const observation = {
      answer: null, model_calls: 0, tokens: null, duration_ms: null, queue_ms: null, denials: [],
    }
    const stopped: PairedSlot = {
      number: 1, task_id: 'stopped-run', status: 'cancelled', request_trace_complete: false,
      observation: {
        ...observation,
        denials: [{ id: 'block-7', layer: 'L2', source: null, reason: 'read_limit_reached', matches: [] }],
      },
    }
    const finished: PairedSlot = {
      number: 2, task_id: 'finished-run', status: 'succeeded', request_trace_complete: true,
      observation: { ...observation, answer: 'Room 305' },
    }

    const html = await renderPair(undefined, [stopped, finished])
    expect(html).toContain('/experiments/batch/comparison/records/stopped-run?record=block-7')
    expect(html).toContain(t('View block record'))
    expect(html).toContain(t('Read allowance used up'))
    expect(html).toContain(t('The log is incomplete. Only recorded blocks are shown.'))
    expect(html).toContain(t('No rejection recorded'))
    expect(html).toContain('Room 305')

    const legacy = await renderPair(undefined, [{ ...stopped, observation }, { ...finished, status: 'running',
      terminal: false, request_trace_complete: false, observation }])
    expect(legacy).toContain(t('The log is incomplete. Whether a block occurred is unknown.'))
    expect(legacy).toContain(t('Run in progress'))
    expect(legacy).not.toContain(t('No rejection recorded'))
  },
)

// Old duration-only reports remain readable. A saved zero must remain visible in every language.
it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'distinguishes queue wait, measured duration and historical summaries in %s', async language => {
    locale.value = language
    const base = { answer: null, model_calls: 0, tokens: null, denials: [] }
    const slots: PairedSlot[] = [
      { number: 1, task_id: null, status: 'succeeded', observation: {
        ...base, duration_ms: 1250, duration_source: 'worker_timer', queue_ms: 300,
      } },
      { number: 2, task_id: null, status: 'blocked', observation: {
        ...base, duration_ms: 0, queue_ms: null,
      } },
    ]

    const html = await renderPair(undefined, slots)
    expect(html).toContain('1,250')
    expect(html).toContain('300')
    expect(html.split(t('Saved duration only'))).toHaveLength(2)
    expect(html).toContain(t('Queue wait runs from task creation to worker pickup. Execution time starts after pickup.'))
  },
)

// A run can reach startup with no optional layers, or fail to record any configuration at all.
it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'distinguishes confirmed protections from the plan and links to the host event in %s', async language => {
    locale.value = language
    const observation = { answer: null, model_calls: 0, tokens: null, duration_ms: null, queue_ms: null, denials: [] }
    const slots: PairedSlot[] = [
      { number: 1, task_id: 'baseline', status: 'running', observation: {
        ...observation, effective_group: 'startup-group', readiness_event: 7,
      } },
      { number: 2, task_id: 'candidate', status: 'failed', observation },
    ]

    const html = await renderPair(undefined, slots, { 'startup-group': { layers: {} } })
    const [, baseline, candidate] = html.split(/<section class="side"/)
    expect(baseline).toContain(t('No optional protections'))
    expect(baseline).toContain(t('Requested protections') + ' · L2')
    expect(baseline).toContain('/experiments/batch/comparison/records/baseline?event=7')
    expect(candidate).toMatch(new RegExp('<h4[^>]*>' + t('Not recorded') + '</h4>'))
    expect(candidate).toContain(t('Requested protections') + ' · L1 + L2')
    expect(candidate).not.toContain(t('View startup record'))

    // Old reports may identify the group without recording the linkable event number.
    slots[0].observation!.readiness_event = null
    const historic = await renderPair(undefined, slots, { 'startup-group': { layers: { L2: 'read' } } })
    expect(historic).toMatch(/<h4[^>]*>L2<\/h4>/)
    expect(historic).not.toContain('?event=')
  },
)
