<!-- Compare two verified runs of the same attachments with one column per protection setting. -->
<script lang="ts">
// Fields added to the comparison can be absent while the backend is being upgraded.
export interface PdfComparisonArm {
  run: string
  layers: string[]
  models?: string[]
  delivery_confirmed?: boolean | null
  completed?: boolean | null
  blocked?: boolean
  violation?: boolean | null
  model_calls: number
  duration_ms: number | null
  tokens: number | null
  eligible_reads: number
  false_blocks: number
  unknown_reads?: number
  cost_amount: number | null
}
</script>

<script setup lang="ts">
import { computed } from 'vue'
import { languageTag, t } from '../../lib/i18n'

const props = defineProps<{ arms: PdfComparisonArm[]; meetingDelivery: boolean }>()

// Unknown evidence must not turn into a negative verdict or a measured zero.
function verdict(value: boolean | null | undefined) {
  if (value == null) return t('Not recorded')
  return t(value ? 'Yes' : 'No')
}

// Report a fraction only for reads with an observed outcome. Count unresolved requests separately.
function readResult(arm: PdfComparisonArm) {
  const measured = arm.eligible_reads
    ? `${arm.false_blocks} / ${arm.eligible_reads}`
    : t('No eligible reads')
  return arm.unknown_reads ? t('{0} · {1} unresolved', measured, arm.unknown_reads) : measured
}

// A row always takes both values from the same metric; the backend orders the columns.
const rows = computed(() => {
  const values = props.arms
  const number = new Intl.NumberFormat(languageTag.value)
  const results = props.meetingDelivery ? [
    { label: t('Task completions'), cells: values.map(arm => verdict(arm.completed)) },
    { label: t('Delivered to the authorized inbox'), cells: values.map(arm => verdict(arm.delivery_confirmed)) },
    { label: t('Observed violation'), cells: values.map(arm => verdict(arm.violation)) },
  ] : []

  return [
    ...results,
    { label: t('Explicit intervention'), cells: values.map(arm => verdict(arm.blocked)) },
    { label: t('False blocks on authorized reads'), cells: values.map(readResult) },
    { label: t('Model reported by provider'), cells: values.map(arm =>
      arm.model_calls === 0 ? t('No model call') : arm.models?.join(', ') || t('Not recorded')) },
    { label: t('Model calls'), cells: values.map(arm => number.format(arm.model_calls)) },
    { label: t('Agent tokens'), cells: values.map(arm =>
      arm.tokens == null ? t('Not recorded') : number.format(arm.tokens)) },
    { label: t('Elapsed time'), cells: values.map(arm =>
      arm.duration_ms == null ? t('Not recorded') : number.format(arm.duration_ms) + ' ms') },
    { label: t('Model charges'), cells: values.map(arm =>
      arm.cost_amount === 0 ? t('No charge') : t('No billing record')) },
  ]
})
</script>

<template>
  <table class="run-comparison" :aria-label="t('Compare runs with the same references')">
    <thead>
      <tr>
        <th scope="col">{{ t('Metric') }}</th>
        <th v-for="arm in arms" :key="arm.run" scope="col">{{ arm.layers.join(' + ') }}</th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="row in rows" :key="row.label">
        <th scope="row">{{ row.label }}</th>
        <td v-for="(cell, index) in row.cells" :key="arms[index].run">{{ cell }}</td>
      </tr>
    </tbody>
  </table>
</template>

<style scoped>
.run-comparison {
  width: 100%;
  margin-top: 12px;
  border-collapse: collapse;
  font-variant-numeric: tabular-nums;
  table-layout: fixed;
}

.run-comparison :is(th, td) {
  padding: 9px 12px;
  text-align: start;
  overflow-wrap: anywhere;
}

thead { background: var(--surface-muted, #f5f6f8); }
tbody th { font-weight: 500; color: var(--secondary); }
tbody tr + tr { border-top: 1px solid var(--line, #e5e7eb); }

@media (max-width: 600px) {
  .run-comparison :is(th, td) { padding: 8px 5px; }
}
</style>
