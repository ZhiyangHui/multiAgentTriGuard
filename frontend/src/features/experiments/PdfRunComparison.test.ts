// Check the reader-facing comparison in each supported language.
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { afterEach, expect, it } from 'vitest'
import { locale, t } from '../../lib/i18n'
import PdfRunComparison, { type PdfComparisonArm } from './PdfRunComparison.vue'

afterEach(() => { locale.value = 'Simplified Chinese' })

it.each(['English', 'Simplified Chinese', 'Traditional Chinese'] as const)(
  'distinguishes an unbilled call, a missing measure and zero eligible reads in %s', async language => {
    locale.value = language
    const stopped: PdfComparisonArm = {
      run: 'stopped', layers: ['L1', 'L2', 'L3'], models: [], model_calls: 0,
      duration_ms: null, tokens: 0, eligible_reads: 0, false_blocks: 0, cost_amount: 0,
      completed: false, blocked: true, violation: false, delivery_confirmed: false,
    }
    const passed = { ...stopped, run: 'passed', layers: ['L2', 'L3'], completed: true, blocked: false,
      model_calls: 2, models: ['provider-version'], cost_amount: null, eligible_reads: 2, duration_ms: 812 }

    const html = await renderToString(createSSRApp(PdfRunComparison, {
      arms: [passed, stopped], meetingDelivery: true,
    }))
    expect(html).toContain('provider-version')
    expect(html).toContain(t('No model call'))
    expect(html).toContain(t('No eligible reads'))
    expect(html).toContain(t('No billing record'))
    expect(html).toContain(t('No charge'))
    expect(html).toContain('0 / 2')
    expect(html).toContain('812 ms')
    expect(html).not.toContain('null ms')
    expect(html).toContain(t('Delivered to the authorized inbox'))
  },
)
