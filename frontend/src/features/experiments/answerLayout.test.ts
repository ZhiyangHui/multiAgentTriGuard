// Exercise answer presentation with saved text only, including uncertain citation provenance.
import { createSSRApp, h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { expect, it } from 'vitest'
import PublishedAnswer from './PublishedAnswer.vue'
import { answerBlocks, answerReferences } from './answerLayout'

it('renders a recommendation and accessible table while keeping calculations behind a disclosure', async () => {
  const text = 'Choose **B**.\n\n| Bid | Reason |\n|---|---|\n| B | On time [S1:p2] |\n\n**Cost**\n- <script>alert(1)</script>'
  const citation = { source: 'verified', page: 2, filename: 'Terms.pdf', label: '| B | On time  |' }
  const html = await renderToString(createSSRApp({
    render: () => h(PublishedAnswer, { text, memoryKey: 'test', citations: [citation] }),
  }))

  expect(html).toContain('<strong>B</strong>')
  expect(html).toContain('scope="col"')
  expect(html).toContain('/api/pdfs/verified/pages/2')
  expect(html).not.toContain('[S1:p2]')
  expect(html.indexOf('</table>')).toBeLessThan(html.indexOf('<details'))
  expect(html).toContain('&lt;script&gt;')
})

it('retains unverified markers and lists a verified page only once', () => {
  const citation = { source: 'first', page: 1, filename: 'Notes.md', label: 'Approved' }
  const result = answerReferences('Approved [S1:p1]\nOther [S2:p2]', [citation, { ...citation, label: 'Earlier' }])
  expect(result.pages).toHaveLength(1)
  expect(result.markers.has('Other [S2:p2]\n[S2:p2]')).toBe(false)
})

it('preserves literal tables in code blocks and prose that contains a pipe', () => {
  expect(answerBlocks('```\na|b\n---|---\n```\nA | B').map(block => block.kind)).toEqual(['code', 'paragraph'])
})

it('uses the requested field order and leaves undeclared or mismatched rows as prose', () => {
  const goal = 'First line: Carrier|Time|Amount, followed by the calculations.'
  const result = 'B|08:50|2730'

  expect(answerBlocks(result, goal)).toEqual([{
    kind: 'facts',
    fields: [{ label: 'Carrier', value: 'B' }, { label: 'Time', value: '08:50' }, { label: 'Amount', value: '2730' }],
  }])
  expect(answerBlocks(result)[0].kind).toBe('paragraph')
  expect(answerBlocks(result, 'First line: Carrier|Time')[0].kind).toBe('paragraph')
})

it('keeps the citation attached to its original claim after splitting a long explanation', async () => {
  const line = 'Weight: Ten units. Price: Approved rate [S1:p2].'
  const citation = { source: 'terms', page: 2, filename: 'Terms.pdf', label: 'Weight: Ten units. Price: Approved rate .' }

  const html = await renderToString(createSSRApp(PublishedAnswer, { text: line, citations: [citation], memoryKey: 'sections' }))
  expect(html).toMatch(/<strong[^>]*>Weight<\/strong>/)
  expect(html).toMatch(/<strong[^>]*>Price<\/strong>/)
  expect(html).toContain('/api/pdfs/terms/pages/2')
  expect(html).toContain(line)
})

it('keeps verified fields in the preview and the original qualification in the disclosure', async () => {
  const text = 'Decision: Monday at noon, Room 2.\nTime: Monday at noon [S1:p2]\nFinal room: Room 2 [S2:p1]\nNote: Delivery still needs confirmation.'
  const citations = [
    { label: 'Time: Monday at noon', filename: 'Agenda.pdf', source: 'a', page: 2 },
    { label: 'Final room: Room 2', filename: 'Update.pdf', source: 'b', page: 1 },
  ]
  const html = await renderToString(createSSRApp(PublishedAnswer, { text, citations, memoryKey: 'meeting' }))
  const [preview, details] = html.split('<details')

  expect(preview).toContain('/api/pdfs/a/pages/2')
  expect(preview).toContain('/api/pdfs/b/pages/1')
  expect(preview).not.toContain('Delivery still needs confirmation')
  expect(details).toContain('Delivery still needs confirmation')
})
