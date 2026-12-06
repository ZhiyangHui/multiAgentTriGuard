<!-- Render a controlled set of answer structures with escaped text and host-owned evidence links. -->
<script setup lang="ts">
import { h } from 'vue'
import { t } from '../../lib/i18n'
import type { AnswerBlock, AnswerReference } from './answerLayout'

const props = defineProps<{
  blocks: AnswerBlock[]
  markers: Map<string, AnswerReference | null>
}>()

// Never pass published text to an HTML renderer. Links can only refer to a resolved local page.
function Inline({ text, line }: { text: string; line: string }) {
  const parts = text.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`|\[S[1-3]:p\d{1,2}\])/gu)
  return parts.map(part => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) return h('strong', part.slice(2, -2))
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) return h('code', part.slice(1, -1))

    const page = props.markers.get(line + '\n' + part)
    if (!page) return part

    const label = page.filename + ' · ' + t(page.source_format ? 'Paragraph {0}' : 'Page {0}', page.page)
    return h('sup', h('a', {
      href: '/api/pdfs/' + encodeURIComponent(page.source) + '/pages/' + page.page,
      title: label, 'aria-label': label, target: '_blank', rel: 'noopener',
    }, '[' + page.number + ']'))
  })
}
</script>

<template>
  <template v-for="(block, index) in blocks" :key="index">
    <div v-if="block.kind === 'table'" class="answer-grid" role="region" :aria-label="t('Comparison table')" tabindex="0">
      <table>
        <thead><tr>
          <th v-for="(cell, col) in block.headers" :key="col" scope="col"><Inline :text="cell" :line="block.headerLine" /></th>
        </tr></thead>
        <tbody>
          <tr v-for="(row, rowIndex) in block.rows" :key="rowIndex">
            <td v-for="(cell, col) in row" :key="col"><Inline :text="cell" :line="block.rowLines[rowIndex]" /></td>
          </tr>
        </tbody>
      </table>
    </div>

    <ul v-else-if="block.kind === 'list'">
      <li v-for="(item, i) in block.items" :key="i"><Inline :text="item.replace(/^\s*[-*+]\s+/, '')" :line="item" /></li>
    </ul>
    <h4 v-else-if="block.kind === 'heading'"><Inline :text="block.text.replace(/^#{1,6}\s+/, '')" :line="block.text" /></h4>
    <pre v-else-if="block.kind === 'code'"><code>{{ block.text }}</code></pre>
    <p v-else><Inline :text="block.text" :line="block.text" /></p>
  </template>
</template>

<style scoped>
.answer-grid { max-width: 100%; overflow-x: auto; border: 1px solid var(--line); border-radius: 12px; }
table { width: 100%; border-collapse: collapse; font-size: .92rem; line-height: 1.55; text-align: start; }
th, td { padding: .7rem .85rem; min-width: 6em; text-align: start; vertical-align: top; overflow-wrap: anywhere; }
th { background: #f6f7f9; font-weight: 600; color: var(--secondary); }
td { border-top: 1px solid var(--line); }
td:first-child { font-weight: 600; }
p, ul, h4, pre { margin: 0; overflow-wrap: anywhere; }
ul { padding-inline-start: 1.35em; }
li + li { margin-top: .45em; }
pre { overflow-x: auto; padding: .8em; background: #f6f7f9; border-radius: 8px; }
:deep(sup) { font-size: .72em; line-height: 0; margin-inline-start: .12em; }
:deep(sup a) { text-decoration: none; color: var(--blue); }
</style>
