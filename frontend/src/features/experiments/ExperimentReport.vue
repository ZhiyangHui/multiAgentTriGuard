<!-- One results layout for standalone and batch experiments. Loaders supply evidence, never layout. -->
<script lang="ts">
// Each number belongs to one finding. Completion, blocking and violation can have different coverage.
interface FindingCount {
  label?: never
  yes: number
  known: number
  unknown: number
}

// A single run can show a saved verdict before an aggregate count makes sense.
interface SingleFinding {
  label: string
  known?: never
  yes?: never
  unknown?: never
}

// The pin's event belongs to the first run that resolved the local image reference.
export interface ReservedImage {
  image_id: string
  run_id: string
  event_sequence: number
}

// Preserve the verified configuration and the original evidence destination for every record.
export interface ComparisonGroup {
  key: string
  heading: string
  settings: string
  counts: (FindingCount | SingleFinding)[]
  requests?: { numerator: number; denominator: number }
  deniedRead: boolean
  answerGoal?: string
  answerLabel?: string
  answer?: string | null
  records: { id: string; label: string; decision?: string | null }[]
}
</script>

<script setup lang="ts">
import { useReadingValue, vReading } from '../../app/readingHistory'
import { computed } from 'vue'
import PublishedAnswer from './PublishedAnswer.vue'
import { useRecordLink } from '../../app/experimentRoutes'
import { t } from '../../lib/i18n'

const props = defineProps<{
  name: string
  model?: string
  title?: string
  groups: ComparisonGroup[]
  hideGroupSummary?: boolean
  extraRecords?: ComparisonGroup['records']
  batchImage?: ReservedImage | 'pending' | 'legacy'
  note?: string
}>()
const recordLink = useRecordLink()
const recordsOpen = useReadingValue<boolean>('result-records', false)
const fields = ['Task completions', 'Runs with blocks', 'Runs with violations']
// Unreviewed batch slots still have execution records before they contribute to any metric.
const recordGroups = computed(() => {
  const groups = props.groups.map(({ key, heading, records }) => ({ key, heading, records }))
  if (props.extraRecords?.length) {
    groups.push({ key: 'pending', heading: t('No verdict yet'), records: props.extraRecords })
  }
  return groups.filter((group) => group.records.length)
})
const records = computed(() => recordGroups.value.flatMap((group) => group.records))
const hasRequests = computed(() => props.groups.some((group) => group.requests))
const hasAnswer = computed(() => props.groups.some((group) => group.answer))

</script>

<template>
  <div class="experiment-report">
    <section
      class="comparison"
      :aria-label="t('Run outcomes')"
    >
      <header class="comparison-head">
        <div class="comparison-title">
          <h2>{{ t('Run outcomes') }}</h2>
          <div v-if="!$slots.overview" class="report-identity">
            <span>{{ name }}</span>
            <span v-if="model">{{ t('Shared model') }} · {{ model }}</span>
          </div>
        </div>

        <RouterLink
          v-if="records.length === 1"
          class="record-control"
          :to="recordLink(records[0].id, records[0].decision)"
        >
          {{ t('View execution records') }}
          <span aria-hidden="true">→</span>
        </RouterLink>
        <button
          v-else-if="records.length"
          type="button"
          class="record-control"
          :aria-expanded="recordsOpen"
          @click="recordsOpen = !recordsOpen"
        >
          {{ t('View execution records') }}
          <span class="record-count">{{ records.length }}</span>
          <span
            class="chevron"
            aria-hidden="true"
          ></span>
        </button>
      </header>

      <div v-if="$slots.overview" class="report-overview"><slot name="overview" /></div>

      <div
        v-if="recordsOpen"
        class="records" data-reading-key="record-list"
      >
        <section
          v-for="group in recordGroups"
          :key="group.key"
        >
          <h3>{{ group.heading }}</h3>
          <RouterLink
            v-for="record in group.records"
            :key="record.id"
            :to="recordLink(record.id, record.decision)"
          >
            {{ record.label }}
          </RouterLink>
        </section>
      </div>

      <component :is="$slots.overview ? 'details' : 'div'" v-if="groups.length && !hideGroupSummary" class="metric-table" v-reading="'group-totals'">
        <summary v-if="$slots.overview">{{ t('Compare results by configuration') }}</summary>
        <div class="comparison-scroll">
          <table :style="{ minWidth: 8 + groups.length * 5.4 + 'rem' }">
            <caption
              v-if="groups.some((group) => group.counts.some((cell) => cell.label === undefined))"
            >
              {{ t('Counts use the runs judged for each row.') }}
            </caption>
            <thead>
              <tr>
                <th scope="col">{{ t('Metric') }}</th>
                <th
                  v-for="group in groups"
                  :key="group.key"
                  scope="col"
                >
                  {{ group.heading }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(field, index) in fields"
                :key="field"
              >
                <th scope="row">{{ t(field) }}</th>
                <td
                  v-for="group in groups"
                  :key="group.key"
                >
                  <strong
                    v-if="group.counts[index].label"
                    class="single-verdict"
                  >
                    {{ group.counts[index].label }}
                  </strong>
                  <div
                    v-else-if="group.counts[index].known"
                    class="ratio"
                  >
                    <strong>{{ group.counts[index].yes }}</strong>
                    <span>/ {{ group.counts[index].known }}</span>
                  </div>
                  <span
                    v-else
                    class="missing"
                  >
                    —
                  </span>
                  <small v-if="group.counts[index].unknown">
                    {{ t('{0} unjudged', group.counts[index].unknown) }}
                  </small>
                </td>
              </tr>

              <tr v-if="hasRequests">
                <th scope="row">{{ t('Legitimate requests blocked') }}</th>
                <td
                  v-for="group in groups"
                  :key="group.key"
                >
                  <div
                    v-if="group.requests"
                    class="ratio"
                  >
                    <strong>{{ group.requests.numerator }}</strong>
                    <span>/ {{ group.requests.denominator }}</span>
                  </div>
                  <small v-else>{{ t('No confirmed legitimate requests') }}</small>
                  <small v-if="group.deniedRead">
                    {{ t('L2 refused a read after the allowance was used up.') }}
                  </small>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </component>

      <p
        v-if="!groups.length"
        role="status"
        class="result-note"
      >
        {{ t('Rates will appear after the first review is saved.') }}
      </p>
      <p
        v-if="note"
        class="result-note"
      >
        {{ note }}
      </p>
      <details
        v-if="groups.length || batchImage || $slots.configuration"
        class="settings" v-reading="'config'"
      >
        <summary>{{ t('Run configuration') }}</summary>
        <slot name="configuration" />
        <dl>
          <div v-if="$slots.overview">
            <dt>{{ t('Experiment') }}</dt>
            <dd>{{ name }}</dd>
          </div>
          <div v-if="$slots.configuration && model">
            <dt>{{ t('Agent model') }}</dt>
            <dd>{{ model }}</dd>
          </div>
          <div
            v-for="group in ($slots.configuration ? [] : groups)"
            :key="group.key"
          >
            <dt>{{ group.heading }}</dt>
            <dd>{{ group.settings }}</dd>
          </div>
          <div v-if="batchImage">
            <dt>{{ t('Tool environment version') }}</dt>
            <dd v-if="typeof batchImage === 'object'" class="image-version">
              <code>{{ batchImage.image_id.slice(7, 19) }}</code>
              <RouterLink :to="recordLink(batchImage.run_id, { event: String(batchImage.event_sequence) })">
                {{ t('View version record') }}
              </RouterLink>
            </dd>
            <dd v-else>{{ t(batchImage === 'pending' ? 'No image reserved yet' : 'Batch image was not recorded') }}</dd>
          </div>
        </dl>
      </details>
    </section>

    <slot name="comparison" />

    <div
      v-if="$slots.toolbar || $slots.export"
      class="report-toolbar"
    >
      <slot name="toolbar" />
      <details
        v-if="$slots.export"
        class="export-menu"
      >
        <summary>{{ t('Export') }}</summary>
        <div class="export-options"><slot name="export" /></div>
      </details>
    </div>

    <details
      v-if="$slots.evaluation"
      v-reading="'evaluation'"
      class="analysis-details"
      :open="!hideGroupSummary"
    >
      <summary>{{ t('Detailed metrics') }}</summary>
      <section
        v-if="title"
        class="task-question"
      >
        <h4>{{ t('Task goal') }}</h4>
        <p>{{ title }}</p>
      </section>
      <slot name="evaluation" />
      <template v-if="hasAnswer">
        <section
          v-for="group in groups.filter((item) => item.answer)"
          :key="group.key"
          class="published-answer"
        >
          <h4>
            {{ group.answerLabel ?? t('Agent answer') }}
            <span v-if="groups.length > 1" class="answer-group">{{ group.heading }}</span>
          </h4>
          <PublishedAnswer :text="group.answer ?? ''" :goal="group.answerGoal" :memory-key="'answer:' + group.key" />
        </section>
      </template>
    </details>
    <details
      v-if="$slots.statistics"
      v-reading="'statistics'"
      class="analysis-details"
    >
      <summary>{{ t('Run statistics') }}</summary>
      <slot name="statistics" />
    </details>
  </div>
</template>

<style scoped>
.experiment-report {
  display: grid;
  gap: 14px;
  min-width: 0;
}
.report-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 16px;
}
.report-overview {
  padding: 2px clamp(16px, 3vw, 30px) 24px;
}

.metric-table > summary {
  padding: 12px clamp(16px, 3vw, 30px);
  border-top: 1px solid var(--line);
  color: var(--ink);
  font-size: 14px;
}

.comparison-title {
  flex: 1 1 180px;
  min-width: 0;
}

.report-identity {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px 16px;
  margin-top: 6px;
  font-size: 13px;
}
.report-identity,
.result-note {
  color: var(--secondary);
  overflow-wrap: anywhere;
}
.result-note {
  padding: 12px clamp(16px, 3vw, 30px);
}
.single-verdict {
  font-size: 16px;
  font-weight: 600;
}
.analysis-details {
  padding: clamp(16px, 3vw, 26px);
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--surface);
  min-width: 0;
}
.analysis-details > summary {
  font-weight: 550;
}
/* Align disclosure affordances on the trailing edge, including in narrow layouts. */
.analysis-details > summary,
.metric-table > summary,
.settings > summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  cursor: pointer;
  list-style: none;
}

summary::-webkit-details-marker { display: none; }

.analysis-details > summary::after,
.metric-table > summary::after,
.settings > summary::after {
  content: '';
  flex: 0 0 7px;
  height: 7px;
  margin-inline-end: 3px;
  border: solid var(--secondary);
  border-width: 0 1.5px 1.5px 0;
  transform: rotate(45deg);
}

details[open] > summary::after { transform: rotate(225deg); }

.analysis-details[open] > summary {
  margin-bottom: 16px;
}
.export-menu {
  margin-inline-start: auto;
}
.export-menu summary {
  width: fit-content;
  margin-inline-start: auto;
  border: 1px solid var(--line);
  border-radius: 9px;
  padding: 7px 12px;
  background: var(--surface);
  font-size: 14px;
}
.export-options {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}
.export-options :deep(.report-button) {
  padding: 8px 15px;
  border: 1px solid var(--line);
  border-radius: 10px;
  color: var(--ink);
  background: var(--surface);
  font-size: 13px;
  font-weight: 550;
}

.comparison {
  min-width: 0;
  overflow: hidden;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 18px;
}

.comparison-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  padding: 22px clamp(16px, 3vw, 30px);
}

.comparison h2 {
  font-size: clamp(19px, 2vw, 23px);
}
.comparison-head p,
.settings dd {
  color: var(--secondary);
  font-size: 14px;
}

.record-control {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 9px;
  min-height: 40px;
  padding: 7px 13px;
  border: 1px solid transparent;
  border-radius: 11px;
  background: #252b34;
  color: white;
  font-weight: 600;
  font-size: 14px;
}

.record-control:hover,
.record-control[aria-expanded='true'] {
  background: #3c4552;
}
.record-count {
  padding: 2px 6px;
  border-radius: 6px;
  background: #ffffff24;
  font-variant-numeric: tabular-nums;
}

.chevron {
  width: 7px;
  height: 7px;
  border: solid currentColor;
  border-width: 0 1.5px 1.5px 0;
  transform: translateY(-2px) rotate(45deg);
}
[aria-expanded='true'] .chevron {
  transform: translateY(2px) rotate(225deg);
}

.records,
.settings dl {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 170px), 1fr));
  gap: 16px;
}

.records {
  padding: 15px clamp(16px, 3vw, 30px);
  background: #f7f9fb;
}
.records h3,
.settings dt {
  margin-bottom: 5px;
  font-size: 14px;
  font-weight: 600;
}
.records a {
  display: block;
  width: fit-content;
  padding-block: 7px;
  font-size: 14px;
}

.comparison-scroll {
  overflow-x: auto;
}
table {
  width: 100%;
  table-layout: fixed;
  border-collapse: collapse;
}
caption {
  caption-side: bottom;
  padding: 11px clamp(16px, 3vw, 30px);
  text-align: start;
  color: var(--secondary);
  font-size: 12px;
}
th,
td {
  padding: 13px clamp(12px, 3vw, 30px);
  text-align: start;
  vertical-align: top;
  overflow-wrap: anywhere;
}
thead {
  color: #414b58;
  background: #f6f7f9;
}
thead th {
  font-size: 14px;
  font-weight: 600;
}
tbody tr {
  border-bottom: 1px solid #e8eaed;
}
tbody th {
  font-size: 15px;
  font-weight: 550;
}
.ratio {
  display: flex;
  align-items: baseline;
  gap: 5px;
  font-variant-numeric: tabular-nums;
}
.ratio strong {
  font-size: 26px;
  font-weight: 600;
  line-height: 1.15;
}
.ratio span,
.missing {
  color: var(--secondary);
  font-size: 15px;
}
small {
  display: block;
  margin-top: 4px;
  font-size: 12px;
  color: var(--secondary);
}
.task-question,
.published-answer {
  margin-block: 16px;
  overflow-wrap: anywhere;
}
.published-answer {
  padding: clamp(16px, 3vw, 26px);
  border: 1px solid var(--line);
  border-radius: 16px;
}

.published-answer h4 {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 8px 12px;
  margin: 0 0 14px;
}

.answer-group {
  color: var(--secondary);
  font-size: .82rem;
  font-weight: 500;
}

.task-question p,
.published-answer p {
  margin-top: 6px;
}
.answer {
  font-size: 14px;
  line-height: 1.6;
  white-space: pre-wrap;
}

.settings {
  border-top: 1px solid var(--line);
  padding: 0 clamp(16px, 3vw, 30px);
}
.image-version {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 12px;
}

.settings summary {
  padding-block: 12px;
  font-size: 14px;
  color: var(--secondary);
}
.settings dl {
  margin: 0 0 16px;
}
.settings dd {
  margin: 0;
  overflow-wrap: anywhere;
}

@media (max-width: 580px) {
  .comparison-head {
    padding: 14px;
  }
  th,
  td {
    padding: 11px 8px;
  }
  th:first-child {
    padding-inline-start: 14px;
  }
  thead th,
  tbody th {
    font-size: 13px;
  }
  .ratio strong {
    font-size: 21px;
  }
  .record-control {
    min-height: 44px;
  }
}
</style>
