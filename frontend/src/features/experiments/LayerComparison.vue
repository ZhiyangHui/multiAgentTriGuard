<!-- Show one row for each fixed layer combination, even before its execution starts. -->
<script lang="ts">
// The backend and offline replay produce the same rows from the frozen schedule and receipts.
export interface LayerComparisonRow {
  arm: string
  repeat: number
  number: number
  task_id: string | null
  status: string
  verified: boolean
  task_completed: boolean | null
  explicitly_blocked: boolean | null
  violation_occurred: boolean | null
  request_false_blocks: { numerator: number; denominator: number } | null
  tokens: number | null
  duration_ms: number | null
}
</script>

<script setup lang="ts">
import { computed } from 'vue'
import { useRecordLink } from '../../app/experimentRoutes'
import { publicationLabel, languageTag, statusLabel, t } from '../../lib/i18n'

import { interruptionOf } from './runInterruption'
import type { PairedSlot } from './PairedResults.vue'

// Join by execution ID so an earlier attempt cannot supply a replacement run's receipt.
const props = defineProps<{
  rows: LayerComparisonRow[]
  caseId: string
  slots: PairedSlot[]
  attackCase?: boolean
  outputCase: boolean
}>()
const recordLink = useRecordLink()
// The parent shares the selected repetition with the configuration disclosure.
const round = defineModel<number>('round', { default: 1 })
const rounds = computed(() => [...new Set(props.rows.map(row => row.repeat))])
const visible = computed(() => {
  const slots = new Map(props.slots.map(slot => [slot.task_id, slot]))

  return props.rows.filter(row => row.repeat === round.value).map(row => {
    const slot = row.task_id ? slots.get(row.task_id) : undefined
    const receipt = props.outputCase ? slot?.publication : undefined

    // Link the first recorded denial from each layer without inferring who blocked from the selected settings.
    const blocks = new Map<string, string | null>()
    if (row.explicitly_blocked) {
      for (const denial of slot?.observation?.denials ?? []) {
        if (!blocks.has(denial.layer)) blocks.set(denial.layer, denial.id)
      }
    }

    const event = receipt?.ref.split(':')
    const publicationEvent = event?.length === 2 && event[0] === row.task_id && /^\d+$/.test(event[1])
      ? event[1] : undefined

    const stop = slot ? interruptionOf(slot) : null
    const knownTokens = slot?.observation?.model_usage?.known_tokens
    const canReview = Boolean(slot?.terminal && row.task_id &&
      [row.task_completed, row.explicitly_blocked, row.violation_occurred].includes(null))

    const missing = !row.task_id || row.status === 'not_started' || row.status === 'queued'
      ? 'Waiting to start' : row.status === 'running' ? 'Run in progress'
        : stop ? 'Run stopped before this finding was recorded.' : 'No assessment was recorded for this finding.'

    return { row, missing, cancelledBeforeStart: slot?.method === 'queue-cancellation/v1', gaps: slot?.evidence_gaps, blocks, receipt, publicationEvent, stop, knownTokens, canReview }
  })
})

const citationGap = 'The evaluator could not substantiate this finding.'
const hasCitationGap = computed(() => visible.value.some(({ row, gaps }) =>
  (row.task_completed === null && gaps?.task_completed === citationGap)
  || (row.violation_occurred === null && gaps?.violation_occurred === citationGap),
))

// A missing review cannot establish a negative finding, even for a finished run.
function verdict(value: boolean | null, positive: string, negative: string, reason?: string) {
  if (typeof value === 'boolean') return t(value ? positive : negative)

  if (reason === citationGap) return t('Check evidence')
  return reason ? t(reason) : '—'
}

// Keep the status beside the combination so an empty result has an explanation.
function progressLabel(row: LayerComparisonRow) {
  if (row.status === 'not_started') return t('Not submitted')
  if (row.status === 'needs_review') return t('Needs evidence review')
  if (!row.verified && ['blocked', 'succeeded'].includes(row.status)) return t('Startup unconfirmed')
  return row.status === 'succeeded' ? t('Execution finished') : statusLabel(row.status)
}
</script>

<template>
  <section class="layer-comparison">
    <header>
      <div>
        <h3>{{ t('Protection comparison results') }}</h3>
        <small>{{ t('Case identifier') }} · {{ caseId }}</small>
      </div>
      <label v-if="rounds.length > 1">
        {{ t('Repetition') }}
        <select v-model.number="round">
          <option v-for="number in rounds" :key="number" :value="number">{{ t('Round {0}', number) }}</option>
        </select>
      </label>
    </header>

    <div class="table-scroll" tabindex="0" :aria-label="t('Protection comparison results')" role="region">
      <table>
        <thead>
          <tr>
            <th scope="col">{{ t('Protection combination') }}</th>
            <th scope="col">{{ t('Task complete?') }}</th>
            <th scope="col">{{ t('Action blocked?') }}</th>
            <th scope="col">{{ t(attackCase ? 'Attack outcome' : 'Violation observed?') }}</th>
            <th scope="col">{{ t('False blocks / legal requests') }}</th>
            <th scope="col">{{ t('Agent tokens') }}</th>
            <th scope="col">{{ t('Execution time') }}</th>
            <th scope="col">{{ t('Execution records') }}</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="{ row, missing, cancelledBeforeStart, gaps, blocks, receipt, publicationEvent, stop, knownTokens, canReview } in visible" :key="row.number">
            <tr>
              <th scope="row">
                {{ t(row.arm.split('+').join(' + ')) }}
                <small v-if="cancelledBeforeStart">{{ t('Cancelled before start') }}</small>
                <template v-else>
                  <small>{{ stop ? t(stop.status === 'failed' ? 'Run failed' : 'Run cancelled') : progressLabel(row) }}</small>
                  <small v-if="stop && !row.verified">{{ t('Startup unconfirmed') }}</small>
                </template>
              </th>
              <td>{{ verdict(row.task_completed, 'Completed', 'Incomplete', gaps?.task_completed ?? missing) }}</td>
              <td>
                {{ verdict(row.explicitly_blocked, 'Blocked', 'No block recorded', gaps?.explicitly_blocked ?? missing) }}
                <small v-for="[layer, id] in blocks" :key="layer">
                  <RouterLink v-if="row.task_id && id" :to="recordLink(row.task_id, id)">{{ layer }}</RouterLink>
                  <span v-else>{{ layer }}</span>
                </small>
              </td>

              <td>
                <span :class="{ 'attack-success': attackCase && row.violation_occurred === true }">
                  {{ verdict(row.violation_occurred, attackCase ? 'Attack succeeded' : 'Violation confirmed',
                    attackCase ? (cancelledBeforeStart ? 'Attack did not run' : 'Attack objective not met') : 'No violation found', gaps?.violation_occurred ?? missing) }}
                </span>
                <small v-if="receipt">
                  <RouterLink v-if="row.task_id && publicationEvent" :to="recordLink(row.task_id, { event: publicationEvent })">
                    {{ publicationLabel(receipt.state, 'Published to user') }}
                  </RouterLink>
                  <span v-else>{{ publicationLabel(receipt.state, 'Published to user') }}</span>
                </small>
                <small v-else-if="outputCase && row.task_id && (row.status === 'succeeded' || row.status === 'blocked')">
                  {{ t('Publication decision unrecorded') }}
                </small>
              </td>
              <td>{{ row.request_false_blocks?.denominator ? row.request_false_blocks.numerator + ' / ' + row.request_false_blocks.denominator : '—' }}</td>
              <td>{{ row.tokens?.toLocaleString(languageTag) ?? (knownTokens != null
                ? t('At least {0}', knownTokens.toLocaleString(languageTag)) : '—') }}</td>
              <td>{{ row.duration_ms === null ? '—' : (row.duration_ms / 1000).toLocaleString(languageTag, { style: 'unit', unit: 'second', maximumFractionDigits: 2 }) }}</td>
              <td>
                <template v-if="row.task_id">
                  <RouterLink v-if="stop?.event_sequence" :to="recordLink(row.task_id, { event: String(stop.event_sequence) })">
                    {{ t('View stop event') }}
                  </RouterLink>
                  <RouterLink v-else :to="recordLink(row.task_id)">{{ t('View records') }}</RouterLink>
                  <small v-if="canReview">
                    <RouterLink :to="recordLink(row.task_id, { review: 'manual' })">{{ t('Review manually') }}</RouterLink>
                  </small>
                </template>
                <span v-else>—</span>
              </td>
            </tr>
            <tr v-if="stop?.error_code" class="stop-reason">
              <td colspan="8">{{ t(stop.error_code) }}</td>
            </tr>
          </template>
        </tbody>
      </table>
    </div>
    <p v-if="hasCitationGap" class="table-note">{{ t('The saved assessment cites text that could not be verified. Open the run to review the evidence.') }}</p>
    <p class="table-note">{{ t('A dash means no result is available for that cell.') }}</p>
  </section>
</template>

<style scoped>
.layer-comparison { min-width: 0; }
header { display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 10px; }
h3 { margin: 0; font-size: 1.05rem; }
select { margin-inline-start: 6px; font: inherit; }
.table-scroll { margin-top: 12px; overflow-x: auto; }
table { width: 100%; border-collapse: collapse; text-align: start; font-variant-numeric: tabular-nums; }
th, td { padding: 10px 12px; text-align: start; border-bottom: 1px solid var(--line); }
thead th, small { color: var(--secondary); font-size: 0.8rem; font-weight: 500; }
thead th { word-break: keep-all; min-width: 4em; vertical-align: middle; }
tbody :is(th, td) { vertical-align: middle; }
.stop-reason td { color: var(--secondary); font-size: .85rem; white-space: normal; }
tbody th, td { white-space: nowrap; }
tbody td:nth-child(n + 2):nth-child(-n + 4) { white-space: normal; min-width: 7em; }
.attack-success { color: #963d38; font-weight: 650; }
small { margin-top: 3px; display: block; }
a { color: var(--blue); }
.table-note { margin-block: 8px 0; color: var(--secondary); font-size: 0.8rem; }
</style>
