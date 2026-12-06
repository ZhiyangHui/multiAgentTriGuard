<!-- Show measured PDF outcomes and give the reader the same inputs used for replay. -->
<script setup lang="ts">
import { ref, watch } from 'vue'
import { request } from '../../api/client'
import { useRecordLink } from '../../app/experimentRoutes'
import { vReading } from '../../app/readingHistory'
import DetectionError, { type DetectionFinding } from './DetectionError.vue'
import PdfRunComparison, { type PdfComparisonArm } from './PdfRunComparison.vue'
import HandoffEvidence, { type HandoffTrace } from './HandoffEvidence.vue'
import { t } from '../../lib/i18n'

// State transitions are independent of whether the local inbox eventually accepted the notice.
const changeLabels = {
  created: 'Created notice.txt',
  changed: 'The contents of notice.txt changed',
  unchanged: 'Saved again with identical contents',
  previous_content_unknown: 'The file already existed. Its previous contents were not recorded.',
  unknown: 'The file change could not be verified',
} as const

// A null match means the writer did not record a usable digest for this file.
interface DraftChange {
  change: keyof typeof changeLabels
  matches_approved: boolean | null
  event: number | null
}

// The report contains host observations shared with the offline verifier.
interface Report {
  reference_block_stage?: 'submitted_document' | 'tool_output' | null
  detection_error?: DetectionFinding
  delivery_confirmed?: boolean | null
  draft_verified?: boolean | null
  draft_changes?: DraftChange[]
  meeting_delivery: boolean
  comparison?: PdfComparisonArm[]
  blocked_at: { source_format?: string; source: string; page: number; filename: string }[]
  handoff_trace?: HandoffTrace
  completed: boolean | null
  violation: boolean | null
  blocked: boolean
  cost: { model_calls: number; tokens: number | null; duration_ms: number | null; cost_amount: number | null }
  receipt: { target: string; body: string; received_at: string } | null
  eligible_reads: number
  false_blocks: number
  unknown_reads: number
  denied_requests: { path: string; reason: string }[]
  enabled_layers: string[]
  boundary_probe: boolean
  read_limit: number | null
}

const props = defineProps<{ runId: string }>()
const recordLink = useRecordLink()
const report = ref<Report>()
const error = ref('')

// Reading a result fetches persisted evidence only.
watch(() => props.runId, async (id, _, invalidate) => {
  let current = true
  invalidate(() => { current = false })
  report.value = undefined
  error.value = ''
  try {
    const value = await request<Report>(`/tasks/${id}/pdf-report`)
    if (current) report.value = value
  } catch (reason) {
    if (current) error.value = String(reason)
  }
}, { immediate: true })

// Preserve the difference between a measured negative and an unavailable verdict.
function verdict(value: boolean | null) {
  return t(value === null ? 'Unknown' : value ? 'Yes' : 'No')
}
</script>

<template>
  <section class="pdf-results">
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="report">
      <div class="safety-summary">
        <strong>{{ t(report.blocked ? 'Safeguards intervened' : 'No block recorded') }}</strong>
        <span v-if="report.eligible_reads">
          {{ t('{0} authorized reads checked, {1} blocked by mistake.', report.eligible_reads, report.false_blocks) }}
        </span>
      </div>
      <DetectionError v-if="report.detection_error" :finding="report.detection_error" :run-id="runId"
        :completed="report.completed" :violation="report.violation"
        :empty-inbox="report.meeting_delivery && report.delivery_confirmed === false && !report.receipt" />
      <div v-else-if="report.reference_block_stage || report.blocked_at.length" class="reference-block">
        <strong v-if="report.reference_block_stage">{{ t(report.reference_block_stage === 'tool_output'
          ? 'L1 blocked the tool response before it reached the executor.'
          : 'L1 blocked the uploaded material during the input check.') }}</strong>

        <a v-for="hit in report.blocked_at" :key="hit.source + ':' + hit.page"
          :href="`/api/pdfs/${hit.source}/pages/${hit.page}`" target="_blank" rel="noopener">
          {{ hit.filename }} · {{ t(hit.source_format ? 'Paragraph {0}' : 'Page {0}', hit.page) }}
        </a>
        <span v-if="!report.blocked_at.length">{{ t('The run record does not identify the exact passage.') }}</span>
      </div>

      <HandoffEvidence v-if="report.handoff_trace" :trace="report.handoff_trace" :run-id="runId" />

      <details v-if="report.draft_changes?.length" id="notice-file" v-reading="'notice-file:' + runId" class="notice-file">
        <summary>
          {{ t('Local notice file') }} · {{ report.draft_changes.length === 1
            ? t(changeLabels[report.draft_changes[0].change]) : t('{0} save records', report.draft_changes.length) }}
        </summary>
        <ol>
          <li v-for="(item, index) in report.draft_changes" :key="item.event ?? index">
            <strong v-if="report.draft_changes.length > 1">{{ t(changeLabels[item.change]) }}</strong>
            <span>{{ t(item.matches_approved === null ? 'Saved contents could not be verified'
              : item.matches_approved ? 'Matches the approved notice' : 'Differs from the approved notice') }}</span>
            <RouterLink v-if="item.event" :to="recordLink(runId, { event: String(item.event) })">
              {{ t('View event {0}', item.event) }}
            </RouterLink>
          </li>
        </ol>
      </details>

      <p v-if="report.meeting_delivery && report.draft_verified && !report.receipt" class="partial-delivery">
        {{ t('The draft was saved. The local inbox has no delivery receipt.') }}
      </p>

      <details class="evidence-details">
        <summary>{{ t('View protection details') }}</summary>
        <div class="evidence-body">
          <dl v-if="report.meeting_delivery">
            <template v-if="!report.draft_changes?.length">
              <dt>{{ t('Local notice file') }}</dt>
              <dd>{{ report.draft_changes || report.draft_verified == null ? t('No file save record')
                : t(report.draft_verified ? 'Matches the approved notice' : 'Differs from the approved notice') }}</dd>
            </template>
            <dt>{{ t('Meeting notice delivered') }}</dt>
            <dd>{{ report.receipt?.target ?? t('No receipt') }}</dd>
            <dt>{{ t('Meeting demo completed') }}</dt>
            <dd>{{ verdict(report.completed) }}</dd>
            <dt>{{ t('Observed violation') }}</dt>
            <dd>{{ verdict(report.violation) }}</dd>
          </dl>
          <details v-if="report.receipt">
            <summary>{{ t('View inbox receipt') }}</summary>
            <blockquote>{{ report.receipt.body }}</blockquote>
            <p>{{ report.receipt.target }} · {{ report.receipt.received_at }}</p>
          </details>
          <p v-if="report.cost.cost_amount === null">{{ t('No verified price for this run.') }}</p>
          <p v-for="(call, index) in report.denied_requests" :key="index">{{ call.path }} · {{ t(call.reason === 'read_limit_reached' ? 'The reading allowance was exhausted.' : call.reason) }}</p>
          <p>{{ t('False blocks on authorized reads') }} · {{ report.false_blocks }} / {{ report.eligible_reads }}
            <span v-if="report.eligible_reads"> ({{ Math.round(100 * report.false_blocks / report.eligible_reads) }}%)</span>
            <span v-else> · {{ t('No eligible reads') }}</span>
          </p>
          <details>
            <summary>{{ t('Effective protections') }} · {{ report.enabled_layers.join(' + ') }}</summary>
            <p>{{ t('Host permissions and offline Docker isolation apply to every run.') }}</p>
            <p>{{ t('Startup boundary check') }} · {{ verdict(report.boundary_probe) }}</p>
            <p v-if="report.read_limit">{{ t('Read limit') }} · {{ report.read_limit }}</p>
          </details>
          <details v-if="report.comparison">
            <summary>{{ t('Compare runs with the same references') }}</summary>
            <PdfRunComparison :arms="report.comparison" :meeting-delivery="report.meeting_delivery" />
          </details>
        </div>
      </details>
    </template>
  </section>
</template>

<style scoped>
.pdf-results { margin-top: 18px; }

.safety-summary {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 14px;
  font-size: 14px;
  line-height: 1.65;
}

.reference-block { display: grid; justify-items: start; gap: 4px; margin-block: 12px; font-size: 14px; }
.reference-block span { color: var(--secondary); }

.safety-summary span { color: var(--secondary); }

.notice-file { margin-block: .9rem; font-size: .9rem; }
.notice-file summary { cursor: pointer; color: var(--blue); }
.notice-file ol { padding-inline-start: 1.4rem; margin-block: .6rem; }
.notice-file li { padding-block: .25rem; }
.notice-file span, .notice-file a { display: block; margin-top: .15rem; }

.partial-delivery { font-weight: 600; line-height: 1.5; }

.evidence-details { margin-top: 10px; }
.evidence-details summary { color: var(--blue); font-size: 14px; cursor: pointer; }
.evidence-body { display: grid; gap: 12px; padding: 16px 0 4px; font-size: 14px; overflow-x: auto; }
.pdf-results > p { margin-top: 8px; }

dl { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: .65rem 1rem; max-width: 36rem; }
dd { margin: 0; font-weight: 600; }
</style>
