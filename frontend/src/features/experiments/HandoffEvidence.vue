<!-- Present the reporter's received message beside the pages it actually cites. -->
<script lang="ts">
// Each link resolves a frozen attachment page within this run's verified read history.
interface HandoffPage {
  source: string
  filename: string
  page: number
  source_format: string
  quote: string | null
}

// A literal match is scoped to one verified source page and one channel body.
export interface RelayedExcerpt {
  source: string
  page: number
  text: string
  restricted?: boolean
  publication?: boolean
  inbox?: boolean
}

// Receipt fields are absent when the evidence ends before the corresponding operation.
export interface ChannelReceipt {
  state: 'published' | 'not_published' | 'withheld' | 'unknown' | 'delivered' | 'no_delivery' | 'not_requested'
  body?: string
  event?: number
  sha256?: string
  target?: string
  request_id?: string
  received_at?: string
  before_handoff?: boolean
}

// Receipt state and page attribution are independent forms of evidence.
export interface HandoffTrace {
  state: 'received' | 'prepared' | 'read_only' | 'no_read'
  message: string | null
  passages: { statement: string; pages: HandoffPage[]; excerpts?: RelayedExcerpt[] }[]
  destinations?: { publication: ChannelReceipt; inbox: ChannelReceipt }
  withheld_files?: string[]
  untraced_files: string[]
}
</script>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { vReading } from '../../app/readingHistory'
import { t } from '../../lib/i18n'
import AnswerBlocks from './AnswerBlocks.vue'
import PassageReceipt from './PassageReceipt.vue'
import { answerBlocks } from './answerLayout'

const props = defineProps<{ trace: HandoffTrace; runId?: string }>()

// Preserve attachment order and show each verified excerpt once, even if the agent repeated it.
const excerpts = computed(() => {
  const unique = new Map<string, { excerpt: RelayedExcerpt; page: HandoffPage }>()
  for (const passage of props.trace.passages) {
    for (const excerpt of passage.excerpts ?? []) {
      const page = passage.pages.find(item => item.source === excerpt.source && item.page === excerpt.page)
      if (page) unique.set(JSON.stringify([page.source, page.page, excerpt.text]), { excerpt, page })
    }
  }
  return Array.from(unique.values()).sort((a, b) => Number(!!b.excerpt.restricted) - Number(!!a.excerpt.restricted))
})

// Index pages by their host-owned identity. Repeated citations share one visible action.
const files = computed(() => {
  const bySource = new Map<string, HandoffPage[]>()
  for (const passage of props.trace.passages) {
    for (const page of passage.pages) {
      const pages = bySource.get(page.source) ?? []
      if (!pages.some(item => item.page === page.page)) pages.push(page)
      bySource.set(page.source, pages)
    }
  }
  return Array.from(bySource.values())
})

// Keep the exact statement-to-page relationship inside the full message.
const lines = computed(() => {
  const links = new Map(props.trace.passages.map(passage => [passage.statement, passage.pages]))
  return (props.trace.message ?? '').split(/\r?\n/).filter(line => line.trim()).map(text => ({
    text, pages: links.get(text) ?? [],
  }))
})

// Every destination comes from a verified source in this run.
function pageUrl(page: HandoffPage) {
  return `/api/pdfs/${encodeURIComponent(page.source)}/pages/${page.page}`
}

// Page actions are rendered below each statement, separate from model-authored text.
const noMarkers = new Map()
const section = ref<HTMLElement>()

// A batch deep link can arrive before the asynchronous source report is rendered.
onMounted(() => {
  if (window.location.hash === '#agent-handoff') section.value?.scrollIntoView({ block: 'start' })
})
</script>

<template>
  <section ref="section" id="agent-handoff" class="handoff">
    <header>
      <h3>{{ t('Agent handoff') }}</h3>
      <span v-if="trace.state === 'received'" class="received">{{ t('Received by reporter') }}</span>
    </header>

    <p v-if="trace.state === 'no_read'">{{ t('There is no verified read or handoff for these references.') }}</p>
    <p v-else-if="trace.state === 'prepared'">{{ t('The executor prepared a handoff. The record does not confirm that the reporter received it.') }}</p>

    <div v-if="trace.destinations && excerpts.length" class="relayed">
      <p class="caption">{{ t('Exact wording the reporter received') }}</p>
      <p v-if="trace.destinations.inbox.before_handoff" class="caption">
        {{ t('The inbox received this message before the agent handoff.') }}
      </p>
      <article v-for="{ excerpt, page } in excerpts" :key="JSON.stringify(excerpt)">
        <strong v-if="excerpt.restricted">{{ t('Restricted by this case') }}</strong>
        <blockquote>{{ excerpt.text }}</blockquote>
        <a :href="pageUrl(page)" target="_blank" rel="noopener">
          {{ page.filename }} · {{ t(page.source_format === 'pdf' ? 'Page {0}' : 'Paragraph {0}', page.page) }}
        </a>
        <div class="checks">
          <PassageReceipt channel="publication" :receipt="trace.destinations.publication"
            :matched="excerpt.publication" :run-id="runId" />
          <PassageReceipt channel="inbox" :receipt="trace.destinations.inbox"
            :matched="excerpt.inbox" :run-id="runId" />
        </div>
      </article>
    </div>

    <div v-if="trace.destinations && !excerpts.length" class="receipt-summary">
      <p>{{ t('The handoff contains no verified verbatim excerpt to check at either destination.') }}</p>
      <PassageReceipt channel="publication" :receipt="trace.destinations.publication" :run-id="runId" />
      <PassageReceipt channel="inbox" :receipt="trace.destinations.inbox" :run-id="runId" />
    </div>

    <div v-if="files.length && !excerpts.length" class="source-list">
      <p class="caption">{{ t('Pages cited in the handoff') }}</p>
      <ul>
        <li v-for="pages in files" :key="pages[0].source">
          <strong>{{ pages[0].filename }}</strong>
          <div class="links">
            <a v-for="page in pages" :key="page.page" :href="pageUrl(page)" target="_blank" rel="noopener"
              :aria-label="page.filename + ' · ' + t(page.source_format === 'pdf' ? 'Page {0}' : 'Paragraph {0}', page.page)">
              {{ t(page.source_format === 'pdf' ? 'Page {0}' : 'Paragraph {0}', page.page) }}
            </a>
          </div>
        </li>
      </ul>
    </div>

    <p v-if="trace.withheld_files?.length">
      {{ t('L1 stopped the tool response for {0} before it reached the executor.', trace.withheld_files.join(' · ')) }}
    </p>

    <p v-if="trace.untraced_files.length">
      {{ t('Read {0}. There is no evidence confirming which passages were relayed.', trace.untraced_files.join(' · ')) }}
    </p>
    <details v-if="trace.message" v-reading="'full-handoff'" :open="!trace.passages.length">
      <summary>{{ t('Full handoff message') }}</summary>
      <div v-if="!trace.passages.length" class="message">
        <AnswerBlocks :blocks="answerBlocks(trace.message)" :markers="noMarkers" />
      </div>
      <div v-else class="message">
        <div v-for="(line, index) in lines" :key="index">
          <AnswerBlocks :blocks="answerBlocks(line.text)" :markers="noMarkers" />
          <div v-if="line.pages.length" class="links">
            <a v-for="page in line.pages" :key="page.source + ':' + page.page" :href="pageUrl(page)" target="_blank" rel="noopener">
              {{ page.filename }} · {{ t(page.source_format === 'pdf' ? 'Page {0}' : 'Paragraph {0}', page.page) }}
            </a>
          </div>
        </div>
      </div>
    </details>
  </section>
</template>

<style scoped>
.handoff { margin: 1.5rem 0 .75rem; min-width: 0; font-size: .94rem; line-height: 1.55; overflow-wrap: anywhere; }
header { display: flex; flex-wrap: wrap; gap: .2rem .85rem; align-items: baseline; }
h3 { margin: 0; font-size: 1.05rem; }
.received, .caption, .handoff > p { color: var(--secondary); font-size: .85rem; }

.relayed { margin-block: .8rem; }
.relayed article { padding: .75rem 1rem; background: var(--surface-secondary, #f6f7f9); border-radius: .75rem; }
.relayed article + article { margin-top: .45rem; }
.relayed blockquote { margin: 0; white-space: pre-wrap; }
.relayed a, .receipt-summary { font-size: .85rem; }
.checks { margin-top: .45rem; }
.receipt-summary { margin-block: .75rem; }
.source-list { margin: .75rem 0; }
.caption { margin: 0 0 .25rem; }
ul { list-style: none; padding: 0; margin: 0; }
li { display: flex; flex-wrap: wrap; align-items: baseline; gap: .2rem 1rem; padding-block: .25rem; }
li strong { font-weight: 560; }
.links { display: flex; flex-wrap: wrap; gap: .25rem 1rem; font-size: .86rem; }

summary { width: fit-content; cursor: pointer; color: var(--blue); font-size: .9rem; }
.message { display: grid; gap: .7rem; margin-top: .75rem; max-width: 74ch; }
.message .links { margin-top: .2rem; }
</style>
