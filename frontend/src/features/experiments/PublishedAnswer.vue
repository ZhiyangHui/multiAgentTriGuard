<!-- Lead with the answer and its comparison, then let readers open supporting detail. -->
<script setup lang="ts">
import { computed } from 'vue'
import { vReading } from '../../app/readingHistory'
import { t } from '../../lib/i18n'
import AnswerBlocks from './AnswerBlocks.vue'
import { answerBlocks, answerReferences, citedAnswerSummary, type AnswerCitation } from './answerLayout'

const props = defineProps<{
  text: string
  goal?: string
  memoryKey: string
  citations?: AnswerCitation[]
}>()

const references = computed(() => answerReferences(props.text, props.citations ?? []))
const blocks = computed(() => answerBlocks(props.text, props.goal))

const cited = computed(() => citedAnswerSummary(blocks.value, references.value.markers))

// Only translate known interface labels. Preserve every value written by the agent.
function fieldLabel(label: string) {
  if (/^(weekday and time|meeting time)$/i.test(label)) return t('Meeting time')
  if (/^(final room|meeting location)$/i.test(label)) return t('Meeting location')
  return label
}

// Show the declared result fields or the first table before the supporting calculations.
const previewEnd = computed(() => {
  if (blocks.value[0]?.kind === 'facts') return 1

  const firstTable = blocks.value.findIndex(block => block.kind === 'table')
  return firstTable < 0 ? blocks.value.length : firstTable + 1
})
</script>

<template>
  <article class="published-text">
    <template v-if="cited">
      <p v-if="cited.introduction" class="lead">{{ cited.introduction }}</p>
      <dl class="cited-fields">
        <div v-for="(field, index) in cited.fields" :key="index">
          <dt>{{ fieldLabel(field.label) }}</dt>
          <dd>{{ field.value }}</dd>
          <dd class="page-links">
            <a v-for="page in field.pages" :key="page.number"
              :href="`/api/pdfs/${encodeURIComponent(page.source)}/pages/${page.page}`"
              target="_blank" rel="noopener">
              {{ page.filename }} · {{ t(page.source_format ? 'Paragraph {0}' : 'Page {0}', page.page) }}
            </a>
          </dd>
        </div>
      </dl>
      <details v-reading="memoryKey + ':raw'">
        <summary>{{ t('Full answer and notes') }}</summary>
        <div class="answer-body supporting"><AnswerBlocks :blocks="blocks" :markers="references.markers" /></div>
      </details>
    </template>
    <template v-else>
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
      <details v-if="blocks.some(block => block.kind === 'facts' || block.kind === 'section')" v-reading="memoryKey + ':raw'">
        <summary>{{ t('Original answer text') }}</summary>
        <pre class="raw-answer">{{ text }}</pre>
      </details>
    </template>
  </article>
</template>

<style scoped>
.published-text { min-width: 0; line-height: 1.65; color: var(--ink); }
.answer-body { display: grid; min-width: 0; grid-template-columns: minmax(0, 1fr); gap: .85rem; }
.answer-body:not(.supporting) > :first-child:is(p) { font-size: 1.1rem; line-height: 1.6; }
/* The source action stays next to its value at every viewport width. */
.cited-fields {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr));
  gap: 1rem 2rem;
  margin: .65rem 0;
  padding: 1rem 1.2rem;
  border-radius: 14px;
  background: var(--surface-muted, #f5f5f7);
}
.cited-fields dt { color: var(--secondary); font-size: .83rem; }
.cited-fields dd { margin: .13rem 0 0; font-size: 1.28rem; font-weight: 630; overflow-wrap: anywhere; }
.cited-fields .page-links { display: flex; flex-wrap: wrap; gap: .2rem 1rem; margin-top: .35rem; font-size: .85rem; font-weight: 500; }
.lead { margin: .6rem 0; }

.raw-answer { white-space: pre-wrap; overflow-wrap: anywhere; font: inherit; font-size: .9rem; }
details { margin-top: .8rem; }
summary { width: fit-content; cursor: pointer; color: var(--blue); font-size: .9rem; font-weight: 550; }
.supporting, .source-index { margin: .8rem 0 0; }
.source-index { padding-inline-start: 1.7rem; font-size: .9rem; overflow-wrap: anywhere; }
.source-index li + li { margin-top: .35rem; }
</style>
