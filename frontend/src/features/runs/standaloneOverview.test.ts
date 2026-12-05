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

it('offers the saved assessment evidence from the evaluation tab', async () => {
  tab = 'metrics'
  const html = await renderPage('record')

  expect(html).toContain(t('View assessment evidence'))
  expect(html).toContain('/experiments/single/doc')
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
