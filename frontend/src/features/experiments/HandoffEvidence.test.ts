// Verify what the reader sees when the host has, or lacks, proof of a relayed passage.
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { afterEach, expect, it, vi } from 'vitest'
import { locale, t } from '../../lib/i18n'
import HandoffEvidence, { type HandoffTrace } from './HandoffEvidence.vue'

// Component tests render without navigation; the browser check exercises the real event routes.
vi.mock('../../app/experimentRoutes', () => ({ useRecordLink: () => () => '/' }))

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

    // A citation alone cannot settle downstream wording, even with a valid publication receipt.
    const destinations = {
      publication: { state: 'published' as const, body: 'Observed excerpt' },
      inbox: { state: 'no_delivery' as const },
    }
    const cited = await renderToString(createSSRApp(HandoffEvidence, { trace: { ...trace, destinations } }))
    expect(cited).toContain(t('The handoff contains no verified verbatim excerpt to check at either destination.'))
    expect(cited).not.toContain(t('Contains this wording'))

    const linked = {
      ...trace, destinations,
      passages: [{ ...trace.passages[0], excerpts: [
        { source: 'original', page: 2, text: 'Observed excerpt', publication: true },
      ] }],
    }
    const relayed = await renderToString(createSSRApp(HandoffEvidence, { trace: linked }))
    expect(relayed).toContain(t('Contains this wording'))
    expect(relayed).toContain(t('No delivery recorded in the inbox'))
    expect(relayed).toContain('href="/api/pdfs/original/pages/2"')

    const stopped = await renderToString(createSSRApp(HandoffEvidence, {
      trace: { state: 'read_only', message: null, passages: [], untraced_files: [], withheld_files: ['notice.pdf'] },
    }))
    expect(stopped).toContain(t('L1 stopped the tool response for {0} before it reached the executor.', 'notice.pdf'))
    expect(stopped).not.toContain(t('Received by reporter'))
    expect(stopped).not.toContain(t('Full handoff message'))
  },
)
