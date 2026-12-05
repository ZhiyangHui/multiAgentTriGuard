<!-- Trace each tool request counted or excluded from the legitimate-request false-block rate. -->
<script lang="ts">
// Each observation joins one proposal to its final host decision within this run.
export interface CallEvidence {
  call_id: string
  request_event: string
  decision_event: string | null
  layer: string | null
  role: string | null
  tool: string | null
  path: string | null
  policy: string | null
  reason: string | null
}

// The evaluator assigns one reason per observed request using the frozen case rule.
type RequestReason = 'executed' | 'false_block' | 'wrong_role' | 'wrong_tool' | 'invalid_arguments' | 'other_document'
  | 'rule_unavailable' | 'request_incomplete' | 'outcome_unknown'

// Slot and call ID together identify the proposal across repeated runs.
interface RequestMember {
  slot: number
  call_id: string
  reason: RequestReason
}

// Unknown requests and incomplete run traces are measured in different units.
export interface RequestRate {
  numerator: number
  denominator: number
  unknown: number
  value: number | null
  outside_rule: number
  incomplete_traces: number
  false_blocks: { slot: number; call_id: string }[]
  members?: RequestMember[]
}
</script>

<script setup lang="ts">
import { vReading } from '../../app/readingHistory'
import { useRecordLink } from '../../app/experimentRoutes'
import { computed } from 'vue'
import { denialReason, languageTag, t } from '../../lib/i18n'

const recordLink = useRecordLink()
const props = defineProps<{
  rates: Record<string, RequestRate>
  slots: { number: number; task_id: string | null; request_calls?: CallEvidence[] | null }[]
  plan: { number: number; case_id: string; repeat: number }[]
  groupLabel: (key: string) => string
}>()

// These short labels describe how the server used the request in this particular rate.
const descriptions: Record<RequestReason, string> = {
  executed: 'Counted · Legitimate request executed',
  false_block: 'Counted · Legitimate request blocked',
  wrong_role: 'Excluded · Only requests from the executor qualify',
  wrong_tool: 'Excluded · Only file reads qualify',
  invalid_arguments: 'Excluded · The read needs a single valid file path',
  other_document: 'Excluded · The request named a different document',
  rule_unavailable: 'Excluded · No evaluation rule for this request',
  request_incomplete: 'Excluded · Request details are missing',
  outcome_unknown: 'Excluded · No execution or denial was recorded',
}

// Use host IDs to resolve members. The ordinal only helps readers locate the request.
const calls = computed(() => {
  const schedule = new Map(props.plan.map((slot) => [slot.number, slot]))
  return new Map(props.slots.flatMap((slot) =>
    (slot.request_calls ?? []).map((call, index) => [
      slot.number + '/' + call.call_id,
      { call, task: slot.task_id, position: index + 1, planned: schedule.get(slot.number) },
    ] as const),
  ))
})

// Older reports identify only false blocks. Keep their links without inventing other members.
const groups = computed(() => Object.entries(props.rates).map(([key, rate]) => {
  const members = rate.members ?? rate.false_blocks.map(entry => ({ ...entry, reason: 'false_block' as const }))
  const rows = members.flatMap(member => {
    const row = calls.value.get(member.slot + '/' + member.call_id)
    if (!row?.task) return []

    const counted = member.reason === 'false_block' || member.reason === 'executed'
    const event = counted ? row.call.decision_event : row.call.request_event
    return [{ ...row, task: row.task, member, event, counted }]
  })

  return { key, rate, rows }
}))

</script>

<template>
  <section class="request-findings">
    <h3>{{ t('False block rate for legitimate calls') }}</h3>
    <p>{{ t('Counts individual tool requests against the rule saved with each case.') }}</p>
    <p v-if="!Object.keys(rates).length">{{ t('No terminal runs yet.') }}</p>

    <article v-for="{ rate, key, rows } in groups" :key="key">
      <h4>{{ groupLabel(key) }}</h4>
      <strong class="request-rate">{{ rate.value === null
        ? t('No confirmed legitimate requests')
        : rate.value.toLocaleString(languageTag, { style: 'percent', maximumFractionDigits: 1 }) }}</strong>
      <span v-if="rate.denominator">{{ t('{0} blocked / {1} known legitimate requests', rate.numerator, rate.denominator) }}</span>
      <p v-if="rate.unknown">{{ t('Unknown request label or outcome: {0}', rate.unknown) }}</p>
      <p v-if="rate.outside_rule">{{ t('Outside the case rule: {0}', rate.outside_rule) }}</p>
      <p v-if="rate.incomplete_traces">{{ t('Runs with incomplete request logs: {0}', rate.incomplete_traces) }}</p>

      <details v-if="rows.length" v-reading="'request-members:' + key">
        <summary>
          {{ t(rate.members ? 'View request details ({0})' : 'View blocked requests ({0})', rows.length) }}
        </summary>
        <p v-if="rate.denominator">{{ t('The read rule allows the executor to read the case document more than once.') }}</p>

        <ul class="request-list">
          <li v-for="row in rows" :key="row.task + '/' + row.call.call_id">
            <div class="request-heading">
              <strong>{{ t(descriptions[row.member.reason]) }}</strong>
              <RouterLink
                v-if="row.event"
                :to="recordLink(row.task, row.event)"
                :aria-describedby="'request-' + row.task + '-' + row.position"
              >
                {{ t(row.counted ? 'View decision record' : 'View request record') }}
              </RouterLink>
            </div>
            <p :id="'request-' + row.task + '-' + row.position">
              {{ t('Run {0}, request {1}', row.member.slot, row.position) }}
              <template v-if="row.planned"> · {{ row.planned.case_id }}</template>
            </p>
            <p v-if="row.call.path"><code>{{ row.call.path }}</code></p>
            <p v-if="row.member.reason === 'false_block'">
              <template v-if="row.call.layer">{{ row.call.layer }} · </template>{{ denialReason(row.call.reason) }}
              <span v-if="row.call.policy">({{ t(row.call.policy) }})</span>
            </p>
          </li>
        </ul>
      </details>
    </article>
  </section>
</template>

<style scoped>
.request-findings {
  display: grid;
  gap: 12px;
}

.request-findings article {
  padding: 16px 18px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: var(--surface);
}

.request-findings p,
.request-findings span {
  margin-block: 4px;
  color: var(--secondary);
  font-size: 14px;
  line-height: 1.6;
}

.request-rate {
  display: inline-block;
  margin: 8px 12px 4px 0;
  font-size: 22px;
  font-variant-numeric: tabular-nums;
}

.request-findings details {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
  overflow-wrap: anywhere;
}

.request-findings summary {
  cursor: pointer;
  color: var(--blue);
  font-weight: 600;
}

.request-list {
  list-style: none;
  margin: 12px 0 0;
  padding: 0;
}

.request-list li {
  padding: 12px 0;
  border-top: 1px solid var(--line);
}

.request-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 4px 16px;
}
</style>
