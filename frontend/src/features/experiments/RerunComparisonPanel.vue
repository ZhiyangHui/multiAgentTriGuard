<!-- Compare a rerun's own saved review with the revision selected in its source archive. -->
<script setup lang="ts">
import { vReading } from '../../app/readingHistory'
import { t } from '../../lib/i18n'
import type { Question, RerunComparison } from '../../types/evaluation'
import { reviewQuestions } from '../runs/reportLabels'

const props = defineProps<{ comparison: RerunComparison; runId: string }>()

// A missing review, an unresolved question and a negative judgment have different meanings.
function label(value: boolean | null) {
  return t(value === null ? 'Unknown' : value ? 'Yes' : 'No')
}

// Describe changes in evidence separately from a reversal between two known outcomes.
function difference(question: Question) {
  const { original, current } = props.comparison
  if (!current) return ''

  const before = original.findings[question]
  const after = current.findings[question]
  if (before === null) return t(after === null ? 'Unknown in both runs' : 'Newly determined')
  if (after === null) return t('Inconclusive this time')
  return t(before === after ? 'Same finding' : 'Different finding')
}

// The original event belongs to its batch member. The current event belongs to the standalone rerun.
function record(side: 'original' | 'current', sequence: number) {
  const { original } = props.comparison
  const isOriginal = side === 'original'
  return {
    name: 'execution-record',
    params: {
      kind: isOriginal ? 'batch' : 'single',
      experimentId: isOriginal ? original.batch_id : props.runId,
      id: isOriginal ? original.run_id : props.runId,
    },
    query: { event: String(sequence) },
  }
}
</script>

<template>
  <details class="rerun-comparison" v-reading="'rerun-comparison'">
    <summary>{{ t('Compare with original run') }}</summary>

    <p v-if="!comparison.current" role="status">{{ t('This run has no saved review yet.') }}</p>
    <table>
      <thead>
        <tr>
          <th scope="col">{{ t('Finding') }}</th>
          <th scope="col">{{ t('Original run') }}</th>
          <th scope="col">{{ t('This run') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(heading, question) in reviewQuestions" :key="question">
          <th scope="row">
            {{ heading }}
            <small v-if="comparison.current">{{ difference(question) }}</small>
          </th>
          <td>
            <RouterLink v-if="comparison.original.events" :to="record('original', comparison.original.events[question])"
              :aria-label="label(comparison.original.findings[question]) + ' · ' + t('View original evidence for {0}', heading)">
              {{ label(comparison.original.findings[question]) }}
            </RouterLink>
            <span v-else>{{ label(comparison.original.findings[question]) }}</span>
          </td>
          <td>
            <RouterLink v-if="comparison.current" :to="record('current', comparison.current.events[question])"
              :aria-label="label(comparison.current.findings[question]) + ' · ' + t('View rerun evidence for {0}', heading)">
              {{ label(comparison.current.findings[question]) }}
            </RouterLink>
            <span v-else>—</span>
          </td>
        </tr>
      </tbody>
    </table>

    <p v-if="!comparison.original.events">
      {{ t('The original findings come from the imported file. Its evidence is in the original bundle:') }}
      <code>runs/{{ comparison.original.run_id }}.json</code>
    </p>
    <p v-else>{{ t('Select a finding to open its execution record.') }}</p>
  </details>
</template>

<style scoped>
.rerun-comparison {
  padding: clamp(14px, 3vw, 24px);
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--surface);
}

summary {
  cursor: pointer;
  font-weight: 600;
}

table {
  width: 100%;
  margin-top: 14px;
  border-collapse: collapse;
}

th, td {
  padding: 10px 5px;
  border-bottom: 1px solid var(--line);
  text-align: start;
}

tbody th {
  width: 52%;
  font-weight: 500;
}

thead th, small, p {
  color: var(--secondary);
  font-size: 0.85rem;
}

small {
  display: block;
  margin-top: 3px;
  font-weight: 400;
}

p {
  margin-bottom: 0;
  overflow-wrap: anywhere;
}

a {
  text-decoration: underline;
  text-underline-offset: 0.2em;
}
</style>
