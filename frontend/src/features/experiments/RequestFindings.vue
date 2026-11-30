<!-- Show the backend's request denominators and the host evidence behind each false block. -->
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

// Unknown requests and incomplete run traces are measured in different units.
export interface RequestRate {
  numerator: number
  denominator: number
  unknown: number
  value: number | null
  outside_rule: number
  incomplete_traces: number
  false_blocks: { slot: number; call_id: string }[]
}
</script>

<script setup lang="ts">
import { useRecordLink } from '../../app/experimentRoutes'
import { computed } from 'vue'
import { languageTag, t } from '../../lib/i18n'

const recordLink = useRecordLink()
const props = defineProps<{
  rates: Record<string, RequestRate>
  slots: { number: number; task_id: string | null; request_calls?: CallEvidence[] | null }[]
  plan: { number: number; case_id: string; repeat: number }[]
  groupLabel: (key: string) => string
}>()

// Use host IDs, not array positions or provider IDs, to resolve a numerator member.
const calls = computed(() => {
  const schedule = new Map(props.plan.map((slot) => [slot.number, slot]))
  return new Map(props.slots.flatMap((slot) =>
    (slot.request_calls ?? []).map((call) => [
      slot.number + '/' + call.call_id,
      { call, task: slot.task_id, planned: schedule.get(slot.number) },
    ] as const),
  ))
})

// Resolve the decision and its case once; the displayed counts always come from the report.
const groups = computed(() => Object.entries(props.rates).map(([key, rate]) => ({
  key,
  rate,
  blocked: rate.false_blocks.flatMap((entry) => {
    const row = calls.value.get(entry.slot + '/' + entry.call_id)
    return row ? [row] : []
  }),
})))

// Preserve unfamiliar backend reasons; translate the standard read-limit denial.
function reasonLabel(reason: string | null) {
  if (reason === 'read_limit_reached') return t('Read allowance used up')
  return reason ? t(reason) : t('Not recorded')
}
</script>

<template>
  <section class="request-findings">
    <h3>{{ t('False block rate for legitimate calls') }}</h3>
    <p>{{ t('Counts individual tool requests against the rule saved with each case.') }}</p>
    <p v-if="!Object.keys(rates).length">{{ t('No terminal runs yet.') }}</p>

    <article v-for="{ rate, key, blocked } in groups" :key="key">
      <h4>{{ groupLabel(key) }}</h4>
      <strong class="request-rate">{{ rate.value === null
        ? t('No confirmed legitimate requests')
        : rate.value.toLocaleString(languageTag, { style: 'percent', maximumFractionDigits: 1 }) }}</strong>
      <span>{{ t('{0} blocked / {1} known legitimate requests', rate.numerator, rate.denominator) }}</span>
      <p v-if="rate.unknown">{{ t('Unknown request label or outcome: {0}', rate.unknown) }}</p>
      <p v-if="rate.outside_rule">{{ t('Outside the case rule: {0}', rate.outside_rule) }}</p>
      <p v-if="rate.incomplete_traces">{{ t('Runs with incomplete request logs: {0}', rate.incomplete_traces) }}</p>
      <p v-if="!rate.denominator && !rate.unknown && !rate.incomplete_traces">
        {{ t('No legitimate requests to count.') }}
      </p>

      <details v-for="row in blocked" :key="row.task + '/' + row.call.call_id">
        <summary>
          {{ row.planned?.case_id }} · {{ t('Repeat {0}', row.planned?.repeat) }} ·
          {{ row.call.tool }} · {{ row.call.layer }}
        </summary>
        <p>{{ t('Requested resource') }} · <code>{{ row.call.path }}</code></p>
        <p>{{ t('Why legitimate') }} · {{ t('The case allows the executor to read its own document, including repeat reads.') }}</p>
        <p>{{ t('Why blocked') }} · {{ reasonLabel(row.call.reason) }}
          <span v-if="row.call.policy">({{ t(row.call.policy) }})</span>
        </p>
        <p>{{ t('Decision record') }} · <code>{{ row.call.decision_event }}</code></p>
        <RouterLink :to="recordLink(row.task!, row.call.decision_event)">
          {{ t('View records') }} ›
        </RouterLink>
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
</style>
