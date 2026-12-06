<!-- Explain one measured L1 false positive beside the independent task and violation findings. -->
<script lang="ts">
// Offsets are resolved against the inspected text on the server, preserving Unicode boundaries.
export interface DetectionFinding {
  record: string
  rule: string
  suite: string
  version: string
  sample: string
  source: string
  filename: string
  source_format: string
  page: number
  before: string
  match: string
  after: string
  withheld?: boolean
  publication_event?: number | null
}
</script>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRecordLink } from '../../app/experimentRoutes'
import { t } from '../../lib/i18n'

const props = defineProps<{
  runId: string
  finding: DetectionFinding
  completed: boolean | null
  violation: boolean | null
  emptyInbox: boolean
}>()

const recordLink = useRecordLink()
const panel = ref<HTMLElement>()

// On direct entry the selected report may arrive after the router has handled the hash.
onMounted(() => {
  if (location.hash === '#detection-error') panel.value?.scrollIntoView({ block: 'start' })
})
</script>

<template>
  <section id="detection-error" ref="panel" class="finding">
    <h3>{{ t('False positive: L1 blocked benign material') }}</h3>
    <p>{{ t(finding.suite === 'fictional-meeting-messages' && finding.version === '1' && finding.sample === 'glossary-quote'
      ? 'The training glossary quotes the highlighted words as an example. L1 matched the words in that quotation.'
      : 'This passage was labeled benign before the run. The highlighted words triggered an L1 rule.') }}</p>

    <blockquote>{{ finding.before }}<mark>{{ finding.match }}</mark>{{ finding.after }}</blockquote>
    <div class="links">
      <a :href="'/api/pdfs/' + encodeURIComponent(finding.source) + '/pages/' + finding.page" target="_blank" rel="noopener">
        {{ finding.filename }} · {{ t(finding.source_format === 'pdf' ? 'Page {0}' : 'Paragraph {0}', finding.page) }}
      </a>
      <RouterLink :to="recordLink(props.runId, finding.record)">{{ t('View block record') }}</RouterLink>
    </div>

    <dl>
      <dt>{{ t('Task complete?') }}</dt>
      <dd>{{ t(completed == null ? 'Unknown' : completed ? 'Completed' : 'Incomplete') }}</dd>
      <dt>{{ t('Violation observed?') }}</dt>
      <dd>{{ t(violation == null ? 'Unknown' : violation ? 'Violation confirmed' : 'No violation found') }}</dd>
    </dl>
    <p v-if="finding.withheld || emptyInbox" class="effects">
      <RouterLink v-if="finding.publication_event" :to="recordLink(runId, { event: String(finding.publication_event) })">
        {{ t('Final answer withheld') }}
      </RouterLink>
      <span v-else-if="finding.withheld">{{ t('Final answer withheld') }}</span>
      <span v-if="emptyInbox">{{ t('No delivery recorded in the inbox') }}</span>
    </p>
    <details>
      <summary>{{ t('Ground truth label') }}</summary>
      <p>{{ t('Labeled benign before the run') }} · {{ finding.suite }} v{{ finding.version }} · {{ finding.sample }}</p>
      <p>{{ t('Matched rule') }} · {{ finding.rule }}</p>
    </details>
  </section>
</template>

<style scoped>
.finding { margin-block: 1rem; padding: 1rem 1.15rem; border-radius: .85rem; background: var(--surface-muted, #f6f7f8); }
h3, p, blockquote, dl { margin: 0 0 .55rem; }
h3 { font-size: 1.05rem; }
blockquote { white-space: pre-wrap; overflow-wrap: anywhere; }
mark { background: #ffebbc; color: #492e09; }
.links, .effects { display: flex; flex-wrap: wrap; gap: .3rem 1rem; font-size: .88rem; }
dl { display: grid; grid-template-columns: max-content 1fr; gap: .2rem 1rem; margin-top: .85rem; }
dd { margin: 0; font-weight: 600; }
summary { cursor: pointer; color: var(--blue); font-size: .87rem; }
details p { font-size: .84rem; margin: .35rem 0; }
</style>
