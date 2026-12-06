// Check the visible units and denominators when only some paired measurements are available.
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { afterEach, expect, it } from 'vitest'
import { locale, t } from '../../lib/i18n'
import PairedSampleSummary, { type PairedSamples } from './PairedSampleSummary.vue'

afterEach(() => { locale.value = 'Simplified Chinese' })

it.each(['English', 'Simplified Chinese', 'Traditional Chinese'] as const)(
  'distinguishes zero, unknown and estimated cost in %s', async language => {
    locale.value = language
    const known = { numerator: 1, denominator: 1, value: 1, unknown: 1 }
    const samples: PairedSamples = { normal: {
      planned_pairs: 2,
      completion: { A: known, B: known },
      differences: {
        duration_ms: { pairs: 1, total: -123 },
        model_calls: { pairs: 1, total: 0 },
        tokens: { pairs: 0, total: null },
        estimated_cost: { pairs: 1, total: '0.000004', currency: 'USD' },
      },
    } }

    const html = await renderToString(createSSRApp(PairedSampleSummary, { samples }))
    expect(html).toContain(t('Normal input'))
    expect(html).not.toContain(t('Risk input'))
    expect(html).toContain(t('{0} runs without a confirmed outcome', 1))
    expect(html).toContain(t('Not recorded'))
    expect(html).toContain(t('{0} of {1} pairs measured', 0, 2))
    expect(html).toContain('+0.000004 USD')
  },
)
