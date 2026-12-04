// Exercise the cost rows rendered by the same case comparison used on the results page.
import { createSSRApp, h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, expect, it } from 'vitest'
import type { ActivityCount } from '../../types/evaluation'
import { locale, t } from '../../lib/i18n'
import { resultLocation } from '../../app/experimentRoutes'
import PairedResults, { type PairArchive, type PairMeasurements, type PairedSlot } from './PairedResults.vue'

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
  comparison?: { query: string; archive: PairArchive; pairs: PairMeasurements[] },
) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/experiments/:kind/:id', component: {} },
      { path: '/experiments/:kind/:experimentId/records/:id', name: 'execution-record', component: {} },
    ],
  })
  await router.push('/experiments/batch/comparison' + (comparison?.query ?? ''))

  const observation = {
    answer: null, model_calls: 0, tokens: 0, duration_ms: null, queue_ms: null, denials: [],
  }
  const app = createSSRApp({
    render: () => h(PairedResults, {
      manifest: comparison?.archive ?? { cases: [{ case_id: 'risk', version: '1', goal: 'Find a room', document: '', sample_type: 'attack' }] },
      slots: savedSlots ?? [1, 2].map(number => ({ number, task_id: null, status: 'blocked', observation })),
      pairs: comparison?.pairs ?? [{ case_id: 'risk', case_version: '1', repeat: 1, slots: { A: 1, B: 2 },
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

// Return to the same revision and repetition even if two manifest entries share a case ID.
it('restores the pair and passes its context through the startup record', async () => {
  const first = { case_id: 'meeting', version: '1', goal: 'Original notice', document: '', sample_type: 'normal' }
  const archive = { cases: [first, { ...first, version: '2', goal: 'Changed notice' }] }
  const base = { case_id: 'meeting', case_version: '1', repeat: 1, slots: { A: 1, B: 2 }, delta: {}, exclusion: null }
  const pairs = [base, { ...base, case_version: '2' }, { ...base, case_version: '2', repeat: 2, slots: { A: 3, B: 4 } }]
  const slots: PairedSlot[] = [{
    number: 4, task_id: 'fourth', status: 'succeeded',
    observation: { answer: 'Second attempt', readiness_event: 7, model_calls: 1, tokens: 4, duration_ms: 10, queue_ms: 0, denials: [] },
  }]

  const html = await renderPair(undefined, slots, {}, { query: '?view=compare&case=2&repeat=2', archive, pairs })
  expect(html).toContain('Changed notice')
  expect(html).toContain('Second attempt')
  expect(html).toContain('/records/fourth?event=7&amp;view=compare&amp;case=2&amp;repeat=2')

  const recordQuery = { event: '7', view: 'compare', case: '2', repeat: '2' }
  expect(resultLocation('batch', 'parent', recordQuery).query).toEqual({ view: 'compare', case: '2', repeat: '2' })
  expect(resultLocation('single', 'parent', recordQuery).query).toEqual({})

  // Old or mistyped links must still show a valid pair without carrying unusable filters.
  const fallback = await renderPair(undefined, slots, {}, { query: '?view=compare&case=99&repeat=99', archive, pairs })
  expect(fallback).toContain('Original notice')
  expect(fallback).not.toContain('Second attempt')
  expect(resultLocation('batch', 'parent', { view: 'compare', case: ['2', '1'], repeat: '0' }).query)
    .toEqual({ view: 'compare' })
})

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

// Use the translated table itself to check that partial counts and exact zeroes remain distinct.
it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'compares observed actions separately from startup probes in %s', async language => {
    locale.value = language
    const unknown: ActivityCount = { state: 'unknown', count: null, first_record: null }
    const zero: ActivityCount = { state: 'exact', count: 0, first_record: null }
    const sixChecks: ActivityCount = { state: 'exact', count: 6, first_record: 'message-check' }
    const activity = {
      message_checks: { ...unknown, state: 'off' as const },
      authorizations: unknown,
      completed_tools: unknown,
      startup_checks: { state: 'at_least' as const, count: 1, first_record: 'host-probe' },
    }

    const observation = { answer: null, model_calls: 0, tokens: null, queue_ms: null, duration_ms: null, denials: [] }
    const slots: PairedSlot[] = [
      { number: 1, task_id: 'first', status: 'running', observation: { ...observation, activity } },
      { number: 2, task_id: 'second', status: 'blocked', observation: {
        ...observation,
        activity: {
          message_checks: sixChecks,
          authorizations: zero,
          completed_tools: zero,
          startup_checks: zero,
        },
      } },
    ]
    const html = await renderPair(undefined, slots)
    const table = html.slice(html.indexOf('<table'), html.indexOf('</table>')).replace(/<!--.*?-->/g, '')
    expect(table).toContain(t('L3 · Successful tool executions'))
    expect(table).toContain(`>${t('Off for this run')}</td>`)
    expect(table).toContain(`>${t('Not recorded')}</td>`)
    expect(table).toContain(`>${t('{0} times', 0)}</td>`)
    expect(table).toContain(`>${t('{0} times', 6)}</a>`)
    expect(table).toContain(`>${t('At least {0}', t('1 time'))}</a>`)

    // The link must announce the group, operation and count even when read in isolation.
    const accessibleCount = t(
      '{0}, {1}: {2}. View first record.',
      t('Group {0}', 'B'),
      t('L1 · Messages checked'),
      t('{0} times', 6),
    )
    expect(table).toContain(`aria-label="${accessibleCount}"`)
    expect(table).toContain('/experiments/batch/comparison/records/first?record=host-probe')
    const old = await renderPair(undefined, [{ ...slots[0], observation }, { ...slots[1], observation }])
    const oldTable = old.slice(old.indexOf('<table'), old.indexOf('</table>'))
    expect(oldTable.split(t('Not recorded'))).toHaveLength(9)
    expect(oldTable).not.toContain('?record=')
  },
)

// Coverage includes every scheduled repeat even when the reader is inspecting a comparable one.
it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'lists the excluded repetition and both arm reasons in %s', async language => {
    locale.value = language
    const archive = { cases: [{ case_id: 'notice', version: '2', goal: 'Find the room', document: '', sample_type: 'normal' }] }
    const matched = { case_id: 'notice', case_version: '2', repeat: 1, slots: { A: 1, B: 2 }, delta: { tokens: null }, exclusion: null }
    const missing = {
      ...matched, repeat: 2, slots: { A: 4, B: 3 }, exclusion: 'Incomplete pair',
      issues: [{ arm: 'A', reason: 'Cancelled' }, { arm: 'B', reason: 'Run has not started' }],
    } satisfies PairMeasurements

    const html = await renderPair(undefined, [], {}, { query: '?view=compare', archive, pairs: [matched, missing] })
    expect(html).toContain(t('{0} of {1} planned pairs can be compared for overhead.', 1, 2))
    expect(html).toContain(t('View excluded pairs ({0})', 1))
    expect(html).toContain('notice · v2 · ' + t('Repeat {0}', 2))
    expect(html).toContain(t('Group {0}: {1}', 'A', t('Cancelled')))
    expect(html).toContain(t('Group {0}: {1}', 'B', t('Run has not started')))

    // A missing token receipt is a measurement gap within a comparable pair.
    const complete = await renderPair(undefined, [], {}, { query: '', archive, pairs: [matched] })
    expect(complete).toContain(t('{0} of {1} planned pairs can be compared for overhead.', 1, 1))
    expect(complete).not.toContain('class="pair-link"')
  },
)

// An interrupted run keeps the same receipt explanation when switching interface language.
it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'labels a confirmed subtotal and distinguishes two kinds of missing usage in %s', async language => {
    locale.value = language
    const observation: NonNullable<PairedSlot['observation']> = {
      answer: null, model_calls: 3, tokens: null, queue_ms: null, duration_ms: null, denials: [],
      model_usage: {
        known_tokens: 125, total_tokens: null, calls: [
          { call_id: 'first', state: 'measured', tokens: 125 },
          { call_id: 'second', state: 'no_usage', tokens: null },
          { call_id: 'third', state: 'no_response', tokens: null },
        ],
      },
    }
    const slot: PairedSlot = { number: 1, task_id: 'interrupted', status: 'failed', observation }

    const html = await renderPair(undefined, [slot])
    expect(html).toContain(t('{0} confirmed · total unknown', 125))
    expect(html).toContain(t('View usage by model call'))
    expect(html).toContain(t('Response did not provide usable token counts'))
    expect(html).toContain(t('No response recorded'))
    expect(html).toContain('<code')
    expect(html).toContain('>third</code>')
  },
)
