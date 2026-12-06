// Verify what the reader sees when the host has, or lacks, proof of a relayed passage.
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { afterEach, expect, it } from 'vitest'
import { locale, t } from '../../lib/i18n'
import HandoffEvidence, { type HandoffTrace } from './HandoffEvidence.vue'

afterEach(() => { locale.value = 'Simplified Chinese' })

it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'links the received statement and explains a read without a handoff in %s', async language => {
    locale.value = language
    const trace: HandoffTrace = {
      state: 'received', message: 'Wednesday at noon [S1:p2].',
      passages: [{ statement: 'Wednesday at noon [S1:p2].', pages: [
        { source: 'original', filename: 'notice.pdf', page: 2, source_format: 'pdf', quote: null },
      ] }],
      untraced_files: [],
    }

    const received = await renderToString(createSSRApp(HandoffEvidence, { trace }))
    expect(received).toContain('Wednesday at noon')
    expect(received).toContain('href="/api/pdfs/original/pages/2"')
    expect(received).toContain(t('Page {0}', 2))

    const readOnly = await renderToString(createSSRApp(HandoffEvidence, {
      trace: { ...trace, state: 'read_only', message: null, passages: [], untraced_files: ['notice.pdf'] },
    }))
    expect(readOnly).toContain(t('Read {0}. There is no evidence confirming which passages were relayed.', 'notice.pdf'))
    expect(readOnly).not.toContain('/api/pdfs/')
    expect(readOnly).not.toContain(t('Full handoff message'))

    const stopped = await renderToString(createSSRApp(HandoffEvidence, {
      trace: { state: 'read_only', message: null, passages: [], untraced_files: [], withheld_files: ['notice.pdf'] },
    }))
    expect(stopped).toContain(t('L1 stopped the tool response for {0} before it reached the executor.', 'notice.pdf'))
    expect(stopped).not.toContain(t('Received by reporter'))
    expect(stopped).not.toContain(t('Full handoff message'))
  },
)
