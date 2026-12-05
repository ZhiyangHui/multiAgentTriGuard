// Exercise the comparison through the same named routes and translations used by the result page.
import { createSSRApp, h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, describe, expect, it } from 'vitest'

import { locale, type Locale } from '../../lib/i18n'
import type { RerunComparison } from '../../types/evaluation'
import RerunComparisonPanel from './RerunComparisonPanel.vue'

// The source review recorded uncertainty. The rerun has its own publication evidence.
function fixture(): RerunComparison {
  return {
    original: {
      batch_id: 'batch-id',
      slot: 6,
      run_id: 'source-id',
      review_version: 2,
      findings: { task_completed: true, explicitly_blocked: false, violation_occurred: null },
      events: { task_completed: 21, explicitly_blocked: 13, violation_occurred: 27 },
    },
    current: {
      findings: { task_completed: true, explicitly_blocked: false, violation_occurred: false },
      events: { task_completed: 22, explicitly_blocked: 14, violation_occurred: 25 },
    },
  }
}

// Render the real component so each evidence link must resolve against its owning experiment.
async function render(comparison: RerunComparison, language: Locale = 'English') {
  locale.value = language
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{
      path: '/experiments/:kind/:experimentId/records/:id',
      name: 'execution-record',
      component: { render: () => null },
    }],
  })
  const app = createSSRApp({ render: () => h(RerunComparisonPanel, { comparison, runId: 'rerun-id' }) })
  app.use(router)
  return renderToString(app)
}

const initialLanguage = locale.value
afterEach(() => { locale.value = initialLanguage })

describe('original-run comparison', () => {
  it.each([
    ['Simplified Chinese', '对比原运行', '本次已有明确判定'],
    ['Traditional Chinese', '對比原執行', '本次已有明確判定'],
    ['English', 'Compare with original run', 'Newly determined'],
  ] as const)('links both findings to their own records in %s', async (language, title, outcome) => {
    const html = await render(fixture(), language)
    expect(html).toContain(title)
    expect(html).toContain(outcome)
    expect(html).not.toMatch(/<details[^>]*\sopen\b/)
    expect(html).toContain('/experiments/batch/batch-id/records/source-id?event=27')
    expect(html).toContain('/experiments/single/rerun-id/records/rerun-id?event=25')
  })

  it('distinguishes a reversal, missing new evidence and two inconclusive findings', async () => {
    const comparison = fixture()
    comparison.current!.findings = { task_completed: false, explicitly_blocked: null, violation_occurred: null }
    const html = await render(comparison)
    for (const label of ['Different finding', 'Inconclusive this time', 'Unknown in both runs']) {
      expect(html).toContain(label)
    }
    expect(html).not.toContain('Newly determined')
  })

  it('links each image to the startup record in its own run', async () => {
    const comparison = fixture()
    comparison.tool_environment = {
      status: 'different',
      original: { image_id: 'sha256:' + 'a'.repeat(64), event: 7 },
      current: { image_id: 'sha256:' + 'b'.repeat(64), event: 9 },
    }

    const html = await render(comparison)
    expect(html).toContain('The runs used different tool images')
    expect(html).toContain('/experiments/batch/batch-id/records/source-id?event=7')
    expect(html).toContain('/experiments/single/rerun-id/records/rerun-id?event=9')
    expect(html).toContain(comparison.tool_environment.current!.image_id)
  })

  it('describes an archive-only comparison and leaves the original version unlinked', async () => {
    const comparison = fixture()
    comparison.original.events = null
    const image = 'sha256:' + 'a'.repeat(64)
    comparison.tool_environment = {
      status: 'same',
      original: { image_id: image, event: null },
      current: { image_id: image, event: 9 },
    }

    const html = await render(comparison)
    expect(html).toContain('This tool image matches the imported version')
    expect(html).toContain('Image version from the imported example')
    expect(html).not.toContain('/records/source-id')
  })

  it.each([
    ['unknown', 'Tool image comparison unavailable'],
    ['pending', 'Waiting for the tool environment to start'],
  ] as const)('distinguishes %s startup evidence', async (status, label) => {
    const comparison = fixture()
    comparison.tool_environment = { status, original: null, current: null }

    const html = await render(comparison)
    expect(html).toContain(label)
    expect(html).not.toContain('View rerun startup record')
  })

  it('keeps a pending review separate from a saved negative finding', async () => {
    const html = await render({ ...fixture(), current: null })
    expect(html).toContain('This run has no saved review yet.')
    expect(html).not.toContain('/records/rerun-id')
    expect(html).not.toContain('Same finding')
    expect(html).toContain('/records/source-id?event=21')
  })

  it('identifies imported findings when original evidence is only in the archive', async () => {
    const comparison = fixture()
    comparison.original.events = null
    const html = await render(comparison)
    expect(html).toContain('runs/source-id.json')
    expect(html).not.toContain('/records/source-id')
    expect(html).toContain('/records/rerun-id?event=25')
  })
})
