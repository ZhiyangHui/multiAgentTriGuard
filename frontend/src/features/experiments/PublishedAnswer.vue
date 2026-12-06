<!-- Lead with the answer and its comparison, then let readers open supporting detail. -->
<script setup lang="ts">
import { computed } from 'vue'
import { vReading } from '../../app/readingHistory'
import { t } from '../../lib/i18n'
import AnswerBlocks from './AnswerBlocks.vue'
import { answerBlocks, answerReferences, type AnswerCitation } from './answerLayout'

const props = defineProps<{
  text: string
  memoryKey: string
  citations?: AnswerCitation[]
}>()

const references = computed(() => answerReferences(props.text, props.citations ?? []))
const blocks = computed(() => answerBlocks(props.text))

// Only fold the material after the first table. A plain answer stays visible in full.
const previewEnd = computed(() => {
  const firstTable = blocks.value.findIndex(block => block.kind === 'table')
  return firstTable < 0 ? blocks.value.length : firstTable + 1
})
</script>

<template>
  <article class="published-text">
    <div class="answer-body">
      <AnswerBlocks :blocks="blocks.slice(0, previewEnd)" :markers="references.markers" />
    </div>

    <details v-if="previewEnd < blocks.length" v-reading="memoryKey + ':details'">
      <summary>{{ t('Answer details') }}</summary>
      <div class="answer-body supporting">
        <AnswerBlocks :blocks="blocks.slice(previewEnd)" :markers="references.markers" />
      </div>
    </details>

    <details v-if="references.pages.length" v-reading="memoryKey + ':sources'">
      <summary>{{ t('View original') }}</summary>
      <ol class="source-index">
        <li v-for="ref in references.pages" :key="ref.number">
          <a :href="'/api/pdfs/' + encodeURIComponent(ref.source) + '/pages/' + ref.page" target="_blank" rel="noopener">
            {{ ref.filename }} · {{ t(ref.source_format ? 'Paragraph {0}' : 'Page {0}', ref.page) }}
          </a>
        </li>
      </ol>
    </details>
  </article>
</template>

<style scoped>
.published-text { min-width: 0; line-height: 1.65; color: var(--ink); }
.answer-body { display: grid; min-width: 0; grid-template-columns: minmax(0, 1fr); gap: .85rem; }
.answer-body:not(.supporting) > :first-child:is(p) { font-size: 1.1rem; line-height: 1.6; }
details { margin-top: .8rem; }
summary { width: fit-content; cursor: pointer; color: var(--blue); font-size: .9rem; font-weight: 550; }
.supporting, .source-index { margin: .8rem 0 0; }
.source-index { padding-inline-start: 1.7rem; font-size: .9rem; overflow-wrap: anywhere; }
.source-index li + li { margin-top: .35rem; }
</style>
