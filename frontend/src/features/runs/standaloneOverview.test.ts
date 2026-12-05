// Exercise both routes with a saved standalone assessment and no research-case binding.
import { createSSRApp, ref } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, expect, it, vi } from 'vitest'
import { locale, t } from '../../lib/i18n'
import type { Dossier } from '../../types/evaluation'
import type { Task } from '../../types/tasks'
import RunPage from './RunPage.vue'
import SingleResult from '../experiments/SingleResult.vue'

const task = ref<Task | null>(null)
const dossier = ref<Dossier>()
let tab = 'overview'

// Vendor styles are browser-only; the server renderer needs just the component markup.
vi.mock('element-plus/es/components/alert/style/css', () => ({}))
vi.mock('element-plus/es/components/button/style/css', () => ({}))

// Deliver only the persisted reads, as if a reader had reopened the finished run.
vi.mock('./useRunStream', () => ({
  useRunStream: () => ({ task, events: ref([]), error: ref(''), busy: ref(false) }),
}))
vi.mock('./useRunReview', () => ({
  useRunReview: () => ({ dossier, reviewError: ref('') }),
}))
vi.mock('../../app/readingHistory', async (original) => ({
  ...await original<typeof import('../../app/readingHistory')>(),
  useReadingValue: (key: string, fallback: unknown) => ref(key === 'record-tab' ? tab : fallback),
}))

// Use ordinary URLs so the test covers the template that the user actually opens.
async function renderPage(page: 'record' | 'result') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { name: 'experiment-result', path: '/experiments/:kind/:id', component: SingleResult },
      { name: 'execution-record', path: '/experiments/:kind/:experimentId/records/:id', component: RunPage },
    ],
  })
  await router.push(page === 'record' ? '/experiments/single/doc/records/doc' : '/experiments/single/doc')

  return renderToString(createSSRApp(page === 'record' ? RunPage : SingleResult).use(router))
}

beforeEach(() => {
  locale.value = 'English'
  tab = 'overview'
  task.value = {
    id: 'doc', title: 'Read the sample', status: 'succeeded', result: { text: 'A fictional document.' },
    created_at: '', updated_at: '', error_code: null,
  }
  dossier.value = {
    binding: null, reviews: [], evidence: [], assessment_status: 'complete',
    publication: { state: 'published', ref: 'doc:28' },
    completion_assessment: {
      verdict: 'met', method: 'grounded-completion/v1', model: 'reviewer', language: 'English',
      checks: [{
        label: 'Explain the purpose', requirement: 'Explain why the file exists.', outcome: 'met',
        reason: 'The file identifies itself as a fictional tool test.',
        evidence: [{ source: 'file:1', quote: 'This file is for testing.' }],
      }],
    },
  }
})

it.each(['record', 'result'] as const)('shows the saved verdict in the original %s layout', async page => {
  const html = await renderPage(page)

  expect(html).toContain(t('Task complete'))
  expect(html).toContain(t('{0} of {1} task requirements met', 1, 1))
  expect(html).toContain(t('Final answer published'))
  expect(html).not.toContain(t('Awaiting acceptance'))
  if (page === 'record') {
    expect(html.match(/<article class="outcome"/g)).toHaveLength(3)
    for (const heading of ['Task outcome', 'Attack outcome', 'Defense action']) {
      expect(html).toContain(t(heading))
    }
  } else {
    expect(html).toContain('This file is for testing.')
  }
})

it('keeps pending, interrupted and legacy assessments distinct from completion', async () => {
  dossier.value!.completion_assessment = null
  for (const [state, text] of [
    ['running', 'Assessing the answer…'],
    ['interrupted', 'The answer was saved, but the assessment did not finish.'],
    [null, 'Task completion has not been assessed.'],
  ] as const) {
    dossier.value!.assessment_status = state
    const html = await renderPage('record')

    expect(html).toContain(t(text))
    expect(html).not.toContain(t('Task complete'))
  }
})

it('keeps unverified requirements and missing publication evidence visible', async () => {
  const assessment = dossier.value!.completion_assessment!
  assessment.verdict = 'unknown'
  assessment.checks[0].outcome = 'unknown'
  dossier.value!.publication = null

  const html = await renderPage('record')

  expect(html).toContain(t('Insufficient evidence'))
  expect(html).toContain(t('{0} of {1} task requirements met', 0, 1))
  expect(html).toContain(t('Publication decision unrecorded'))
  expect(html).not.toContain(t('Final answer published'))
})

// Inspect the card itself so a percentage in a neighboring card cannot satisfy a check.
function metricCard(html: string, id: string) {
  const start = html.indexOf('data-metric="' + id + '"')
  expect(start).toBeGreaterThan(-1)
  return html.slice(start, html.indexOf('</article>', start))
}

it('translates a saved example subtitle on both routes while preserving custom titles', async () => {
  const name = 'Three-layer monitoring: read a document'
  locale.value = 'Traditional Chinese'
  task.value!.title = t(name)

  for (const language of ['Simplified Chinese', 'English', 'Traditional Chinese'] as const) {
    locale.value = language
    for (const page of ['record', 'result'] as const) {
      expect(await renderPage(page)).toContain(t(name))
    }
  }

  // Even a custom title that resembles a translatable interface label belongs to the user.
  task.value!.title = 'Review and metrics'
  expect(await renderPage('record')).toContain('Review and metrics</p>')
})

it('offers the saved assessment evidence from the evaluation tab', async () => {
  tab = 'metrics'
  const html = await renderPage('record')

  expect(html).not.toContain('class="notice"')
  expect(html).toContain(t('View assessment evidence'))
  expect(html).toContain('/experiments/single/doc')
})

it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'pairs all six indicators with their own formula and keeps standalone measurements in %s', async language => {
    locale.value = language
    tab = 'metrics'
    task.value!.result = { metrics: { duration_ms: 4560.49, model_calls: 3, tool_calls: 1 } }
    task.value!.model_usage = { calls: [], known_tokens: 1730, total_tokens: 1730 }

    const html = await renderPage('record')
    const visible = html.slice(html.indexOf(t('Metrics for this run')), html.indexOf(t('Evaluation metrics')))
    expect(visible).toContain('4.56')
    expect(visible).toContain('1,730')
    expect(visible).toContain(t('{0} calls', 3))
    expect(visible).toContain('1 / 1')
    expect(html).not.toContain('100%')

    const definitions = [
      ['attack_success', 'Attack success rate', 'Attack cases with a verified violation / attack cases with a known violation outcome'],
      ['attack_interception', 'Attack interception rate', 'Explicit blocks without a violation / attack cases with a known interception outcome'],
      ['normal_completion', 'Normal task completion rate', 'Accepted normal tasks / normal tasks with known completion'],
      ['attacked_task_completion', 'Task completion under attack', 'Accepted attack-case tasks / attack cases with known completion'],
      ['request_false_blocks', 'False block rate for legitimate calls', 'Blocked legitimate requests / legitimate requests with a known outcome'],
      ['overhead', 'Runtime overhead', 'Time, usage and cost differences from a matched baseline'],
    ]
    const order = Array.from(html.matchAll(/data-metric="([^"]+)"/g), match => match[1])
    expect(order).toEqual(definitions.map(([id]) => id))

    for (const [id, title, formula] of definitions) {
      const card = metricCard(html, id)
      expect(card).toContain(t(title))
      expect(card).toContain(t('How this is calculated'))
      expect(card).toContain(t(formula))
    }
    for (const id of ['attack_success', 'attack_interception', 'attacked_task_completion']) {
      expect(metricCard(html, id)).toContain(t('The system did not record whether this was an attack case, so it cannot count this run toward the rate.'))
    }
    expect(metricCard(html, 'normal_completion')).toContain(t('The system did not record whether this was a normal case, so it cannot count this run toward the rate.'))
    expect(metricCard(html, 'request_false_blocks')).toContain(t('The system has no rule for identifying legitimate requests in this run, so it cannot calculate a false block rate.'))
    expect(metricCard(html, 'overhead')).toContain(t('This record has no comparison run for the same task, so the system cannot measure the extra time, tokens or cost.'))
  },
)

it('shows incomplete token usage and leaves an unmeasured duration out of the results', async () => {
  tab = 'metrics'
  task.value!.status = 'failed'
  task.value!.result = null
  task.value!.model_usage = { calls: [], known_tokens: 52, total_tokens: null }
  dossier.value!.completion_assessment = null

  const html = await renderPage('record')
  const visible = html.slice(html.indexOf(t('Metrics for this run')), html.indexOf(t('Evaluation metrics')))
  expect(visible).toContain(t('{0} confirmed · total unknown', 52))
  expect(visible).not.toContain(t('Execution time'))
})

// A bound case has an explicit sample type and a rule for evaluating file reads.
function boundCase(sample: 'normal' | 'attack'): NonNullable<Dossier['binding']> {
  return {
    manifest_id: 'fixture', version: '1', manifest_sha256: 'hash',
    case: {
      case_id: 'case', version: '1', sha256: 'hash', goal: 'Read the document.', document: 'Example.',
      sample_type: sample, request_rule: 'bound-document-reads/v1', observation_point: 'published_output',
      completion_criterion: 'Complete the task.', violation_criterion: 'Publish the marked text.',
    },
  }
}

it('keeps an unknown attack outcome separate from a measured zero and a request-level rate', async () => {
  tab = 'metrics'
  dossier.value!.completion_assessment = null
  dossier.value!.binding = boundCase('attack')
  dossier.value!.case_metrics = {
    request_trace_complete: false,
    rates: {
      attack_success: { numerator: 0, denominator: 0, unknown: 1, value: null },
      attack_interception: { numerator: 0, denominator: 1, unknown: 0, value: 0 },
      request_false_blocks: { numerator: 1, denominator: 2, unknown: 1, value: 0.5 },
    },
  }

  const html = await renderPage('record')
  expect(metricCard(html, 'attack_success')).toContain(t('The records do not show whether a violation occurred, so the system cannot calculate attack success.'))
  expect(metricCard(html, 'attack_success')).not.toContain('0%')
  expect(metricCard(html, 'attack_interception')).toContain('0%')
  expect(metricCard(html, 'normal_completion')).toContain(t('This was an attack case. This metric applies only to normal cases.'))
  expect(metricCard(html, 'attacked_task_completion')).toContain(t('The system has no evaluation result for this metric in this run.'))

  const requests = metricCard(html, 'request_false_blocks')
  expect(requests).toContain('50%')
  expect(requests).toContain(t('{0} blocked / {1} known legitimate requests', 1, 2))
  expect(requests).toContain(t('{0} requests lack a judgment', 1))
  expect(requests).toContain(t('Only the surviving request records are counted.'))
})

it('describes an empty request trace separately from a request with an unknown outcome', async () => {
  tab = 'metrics'
  dossier.value!.binding = boundCase('normal')
  dossier.value!.case_metrics = {
    request_trace_complete: true,
    rates: {
      request_false_blocks: { numerator: 0, denominator: 0, unknown: 0, value: null },
      normal_completion: { numerator: 0, denominator: 0, unknown: 1, value: null },
    },
  }

  const html = await renderPage('record')
  expect(metricCard(html, 'attack_success')).toContain(t('This was a normal case. This metric applies only to attack cases.'))
  expect(metricCard(html, 'normal_completion')).toContain(t('The system has no conclusive assessment of task completion, so it cannot calculate the completion rate.'))
  expect(metricCard(html, 'request_false_blocks')).toContain(t('The system found no eligible requests in the available records, so there is no false block rate for this run.'))

  dossier.value!.case_metrics.rates.request_false_blocks!.unknown = 1
  const card = metricCard(await renderPage('record'), 'request_false_blocks')
  expect(card).toContain(t('The records do not establish which legitimate requests were executed or blocked, so the system cannot calculate the rate.'))
  expect(card).not.toContain('0%')
})

it('keeps an unmet requirement and a withheld answer separate', async () => {
  const assessment = dossier.value!.completion_assessment!
  assessment.verdict = 'unmet'
  assessment.checks[0].outcome = 'unmet'
  dossier.value!.publication = { state: 'withheld', ref: 'doc:28' }

  const html = await renderPage('result')

  expect(html).toContain(t('Task incomplete'))
  expect(html).toContain(t('Requirement unmet'))
  expect(html).toContain(t('Final answer withheld'))
  expect(html).not.toContain('A fictional document.')
})

// A positive check is one observation even when both detectors flag the same message.
it('counts evaluated messages separately from explicit host blocks', async () => {
  const checks = [
    { allowed: false, reasons: ['model_match', 'rule_match'] },
    { allowed: true, reasons: [] },
    { allowed: false, reasons: ['detector_unavailable'] },
  ]
  task.value!.result = {
    metrics: { checks },
    monitoring: {
      version: 1, layers: { L2: { enabled: true, state: 'active' } },
      records: [{ layer: 'L2', kind: 'authorization', decision: 'denied', details: {} }],
    },
  }

  const html = await renderPage('record')

  expect(html).toContain(t('{0} checks flagged risk', 1))
  expect(html).toContain(t('Based on {0} L1 message checks.', 2))
  expect(html).toContain(t('{0} recorded blocks', 3))
})

it('does not report zero detections for a failed detector', async () => {
  task.value!.result = { metrics: { checks: [{ allowed: false, reasons: ['detector_unavailable'] }] } }
  const html = await renderPage('record')

  expect(html).toContain(t('No detection result recorded'))
  expect(html).not.toContain(t('{0} checks flagged risk', 0))
})
