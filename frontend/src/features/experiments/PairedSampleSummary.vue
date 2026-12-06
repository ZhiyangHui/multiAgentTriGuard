<!-- Summarize the frozen plan by case type before the reader inspects individual repetitions. -->
<script lang="ts">
import type { Rate } from '../../types/evaluation'

// A total is defined only over the pairs with both measurements for this field.
interface Difference {
  pairs: number
  total: number | string | null
  currency?: string
}

// Completion uses individual runs. Overhead requires two comparable runs of the same case.
interface SampleSummary {
  planned_pairs: number
  completion: Record<'A' | 'B', Rate>
  differences: Record<'duration_ms' | 'tokens' | 'model_calls', Difference> & { estimated_cost?: Difference }
}

export type PairedSamples = Partial<Record<'normal' | 'attack', SampleSummary>>
</script>

<script setup lang="ts">
import { computed } from 'vue'
import { vReading } from '../../app/readingHistory'
import { languageTag, t } from '../../lib/i18n'

const props = defineProps<{ samples: PairedSamples }>()
const arms = ['A', 'B'] as const
const metrics = [
  ['duration_ms', 'Execution time (ms)'],
  ['tokens', 'Agent tokens'],
  ['model_calls', 'Model calls'],
  ['estimated_cost', 'Estimated model cost'],
] as const

// Keep normal tasks first regardless of which case the worker happened to run first.
const groups = computed(() => (['normal', 'attack'] as const).flatMap(role => {
  const sample = props.samples[role]
  return sample ? [{ role, sample }] : []
}))

// Currency totals are decimal strings so that small differences keep their original precision.
function signed(measure: Difference) {
  const value = measure.total
  if (value == null) return t('Not recorded')
  const display = typeof value === 'number'
    ? value.toLocaleString(languageTag.value, { signDisplay: 'exceptZero', maximumFractionDigits: 2 })
    : Number(value) > 0 ? '+' + value : value
  return measure.currency ? display + ' ' + measure.currency : display
}
</script>

<template>
  <details v-reading="'paired-sample-summary'" class="sample-summary">
    <summary>{{ t('Results by case type') }}</summary>
    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th scope="col">{{ t('Task completions') }}</th>
            <th v-for="{ role } in groups" :key="role" scope="col">{{ t(role === 'normal' ? 'Normal input' : 'Risk input') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="arm in arms" :key="arm">
            <th scope="row">{{ t('Group {0}', arm) }}</th>
            <td v-for="{ role, sample } in groups" :key="role">
              {{ t('{0} completed out of {1} judged runs', sample.completion[arm].numerator, sample.completion[arm].denominator) }}
              <small>{{ t('{0} runs without a confirmed outcome', sample.completion[arm].unknown) }}</small>
            </td>
          </tr>
        </tbody>
      </table>

      <table>
        <caption>{{ t('Total overhead difference (B minus A)') }}</caption>
        <thead>
          <tr>
            <th scope="col">{{ t('Measure') }}</th>
            <th v-for="{ role } in groups" :key="role" scope="col">{{ t(role === 'normal' ? 'Normal input' : 'Risk input') }}</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="[field, label] in metrics" :key="field">
            <tr v-if="groups.some(({ sample }) => sample.differences[field])">
              <th scope="row">{{ t(label) }}</th>
              <td v-for="{ role, sample } in groups" :key="role">
                <template v-if="sample.differences[field]">
                  {{ signed(sample.differences[field]!) }}
                  <small>{{ t('{0} of {1} pairs measured', sample.differences[field]!.pairs, sample.planned_pairs) }}</small>
                </template>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
      <p v-if="!groups.some(({ sample }) => sample.differences.estimated_cost)">
        {{ t('No tariff was saved for this batch, so no cost estimate is available.') }}
      </p>
    </div>
  </details>
</template>

<style scoped>
.sample-summary { margin-block: .85rem; }
summary { width: fit-content; cursor: pointer; color: var(--blue); }
.table-scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
th, td { padding: .55rem .65rem; text-align: start; vertical-align: top; }
thead, small { color: var(--secondary); }
small { display: block; }
caption { margin: 1rem 0 .35rem; text-align: start; font-weight: 600; }
</style>
