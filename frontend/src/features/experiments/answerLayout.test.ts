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
