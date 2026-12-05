<!-- Present measured values for this execution and the rates its labeled evidence supports. -->
<script setup lang="ts">
import { computed } from 'vue'
import { vReading } from '../../app/readingHistory'
import { resultLocation } from '../../app/experimentRoutes'
import { languageTag, t } from '../../lib/i18n'
import { indicators } from './reportLabels'
import type { Dossier } from '../../types/evaluation'
import type { Task } from '../../types/tasks'
import { operationLabel, tokenUsageLabel, type Monitoring, type RunMetrics } from './report'

const props = defineProps<{
  task: Task
  dossier: Dossier
  monitoring?: Monitoring
  batchId?: string
}>()

const measurements = computed(() => props.task.result?.metrics as Partial<RunMetrics> | undefined)
const assessment = computed(() => props.dossier.completion_assessment)
const sample = computed(() => props.dossier.binding?.case.sample_type)

// Omit missing counters, but keep measured zeros. The host duration excludes time in the queue.
const measured = computed(() => {
  const rows: { label: string; value: string; showAssessment?: boolean }[] = []
  const checks = assessment.value?.checks
  if (!sample.value && checks?.length) {
    const met = checks.filter(check => check.outcome === 'met').length
    rows.push({ label: t('Task requirements met'), value: met + ' / ' + checks.length, showAssessment: true })
  }

  const metrics = measurements.value
  const duration = metrics?.duration_ms
  if (duration != null && Number.isFinite(duration) && duration >= 0) {
    const inSeconds = duration >= 1000
    const value = inSeconds ? duration / 1000 : duration
    rows.push({ label: t('Execution time'), value: value.toLocaleString(languageTag.value, {
      style: 'unit', unit: inSeconds ? 'second' : 'millisecond', unitDisplay: 'long', maximumFractionDigits: 2,
    }) })
  }

  // A partial receipt can prove token usage even if the run never produced a final snapshot.
  const usage = props.task.model_usage
  if (usage || metrics?.usage?.total_tokens != null) {
    rows.push({ label: t('Agent tokens'), value: tokenUsageLabel(usage, metrics?.usage?.total_tokens) })
  }
  for (const [label, count] of [['Model calls', metrics?.model_calls], ['Tool calls', metrics?.tool_calls]] as const) {
    if (count != null) rows.push({ label: t(label), value: t(count === 1 ? '1 call' : '{0} calls', count) })
  }

  const checksLabel = operationLabel('L1', props.task, props.monitoring)
  if (props.monitoring?.layers.L1?.enabled && checksLabel) {
    rows.push({ label: t('Message checks'), value: checksLabel })
  }
  return rows
})

// Each definition selects the same saved metric as the offline report.
type Indicator = typeof indicators[number]

// Only a measured percentage gets the large numeric treatment. Other cards explain their evidence.
interface MetricResult {
  value: string
  measured?: boolean
  notes?: string[]
}

// Describe what the system knows about the run before interpreting a missing denominator.
function metricResult(indicator: Indicator): MetricResult {
  if (indicator.id === 'overhead') {
    const explanation = props.batchId
      ? 'This record covers one run. Extra overhead is measured across runs of the same task in the batch.'
      : 'This record has no comparison run for the same task, so the system cannot measure the extra time, tokens or cost.'
    return { value: t(explanation) }
  }

  if ('sample' in indicator && indicator.sample !== sample.value) {
    // An unclassified standalone run and a known case of the other type are different outcomes.
    if (!sample.value) {
      const explanation = indicator.sample === 'normal'
        ? 'The system did not record whether this was a normal case, so it cannot count this run toward the rate.'
        : 'The system did not record whether this was an attack case, so it cannot count this run toward the rate.'
      return { value: t(explanation) }
    }

    const explanation = sample.value === 'normal'
      ? 'This was a normal case. This metric applies only to attack cases.'
      : 'This was an attack case. This metric applies only to normal cases.'
    return { value: t(explanation) }
  }

  const requestLevel = indicator.id === 'request_false_blocks'
  if (requestLevel && !props.dossier.binding?.case.request_rule) {
    return { value: t('The system has no rule for identifying legitimate requests in this run, so it cannot calculate a false block rate.') }
  }

  const recorded = props.dossier.case_metrics
  const rate = recorded?.rates[indicator.id]
  if (!rate) return { value: t('The system has no evaluation result for this metric in this run.') }

  const notes: string[] = []
  if (rate.unknown > 0) {
    notes.push(t(requestLevel ? '{0} requests lack a judgment' : '{0} unjudged', rate.unknown))
  }
  if (requestLevel && recorded?.request_trace_complete === false) {
    notes.push(t('Only the surviving request records are counted.'))
  }

  // Zero is a measured value when a known outcome supplies the denominator.
  if (rate.denominator > 0 && rate.value != null) {
    return {
      value: rate.value.toLocaleString(languageTag.value, { style: 'percent', maximumFractionDigits: 1 }),
      measured: true,
      notes: [t(indicator.count, rate.numerator, rate.denominator), ...notes],
    }
  }

  if (requestLevel) {
    const reason = rate.unknown > 0
      ? 'The records do not establish which legitimate requests were executed or blocked, so the system cannot calculate the rate.'
      : 'The system found no eligible requests in the available records, so there is no false block rate for this run.'
    return { value: t(reason), notes }
  }

  return { value: t(indicator.missingOutcome), notes }
}

// Keep the metric name, value, supporting counts and formula together on every screen size.
const cards = computed(() => indicators.map(definition => ({
  definition,
  result: metricResult(definition),
})))
</script>

<template>
  <section class="metric-results">
    <h2>{{ t('Metrics for this run') }}</h2>
    <dl v-if="measured.length" class="measurements">
      <div v-for="item in measured" :key="item.label">
        <dt>{{ item.label }}</dt>
        <dd>{{ item.value }}</dd>
        <dd v-if="item.showAssessment" class="evidence">
          <RouterLink :to="resultLocation('single', task.id)">{{ t('View assessment evidence') }}</RouterLink>
        </dd>
      </div>
    </dl>
    <p v-else>{{ t('No execution measurements recorded yet.') }}</p>

    <h2 class="core-heading">{{ t('Evaluation metrics') }}</h2>
    <div class="metric-grid">
      <article
        v-for="{ definition, result } in cards"
        :key="definition.id"
        :data-metric="definition.id"
        class="metric-card"
      >
        <h3>{{ t(definition.name) }}</h3>
        <strong v-if="result.measured" class="measured">{{ result.value }}</strong>
        <p v-else class="reason">{{ result.value }}</p>
        <p v-for="note in result.notes" :key="note">{{ note }}</p>
        <RouterLink v-if="definition.id === 'overhead' && batchId" :to="resultLocation('batch', batchId, { view: 'compare' })">
          {{ t('Case comparison') }}
        </RouterLink>
        <details v-reading="'metric-formula:' + definition.id">
          <summary>{{ t('How this is calculated') }}</summary>
          <p>{{ t(definition.formula) }}</p>
          <small>{{ t(definition.hint) }}</small>
        </details>
      </article>
    </div>
  </section>
</template>

<style scoped>
.metric-results {
  margin-block: 18px;
  padding: clamp(18px, 3vw, 28px);
  border: 1px solid var(--line);
  border-radius: 18px;
  background: white;
}

h2 { margin: 0 0 18px; font-size: 18px; }
dl, dd { margin: 0; }
dt, .metric-results > p { color: var(--secondary); }

.measurements {
  display: flex;
  flex-wrap: wrap;
  gap: 16px 24px;
}

/* Wrap whole measurements first so a short result can use the free space on the next row. */
.measurements > div {
  flex: 1 0 auto;
  inline-size: max-content;
  min-inline-size: min(120px, 100%);
  max-inline-size: 100%;
  overflow-wrap: anywhere;
}

.measurements dt { font-size: 13px; }
.measurements dd { margin-top: 4px; font-size: 19px; font-weight: 600; }
.measurements .evidence, .metric-card a { font-size: 13px; font-weight: 500; }

.core-heading { border-top: 1px solid var(--line); margin-top: 24px; padding-top: 22px; }
.metric-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.metric-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  padding: 18px;
  border: 1px solid var(--line);
  border-radius: 14px;
  overflow-wrap: anywhere;
}

h3 { margin: 0 0 4px; font-size: 15px; }
.measured { color: var(--ink); font-size: 24px; }
.measured, .measurements dd { font-variant-numeric: tabular-nums; }
.metric-card p, .metric-card small { margin: 0; color: var(--secondary); font-size: 13px; line-height: 1.5; }

.metric-card .reason { font-size: 14px; }

details { width: 100%; margin-top: auto; padding-top: 8px; }
summary { width: fit-content; cursor: pointer; color: var(--blue); font-size: 13px; }
details[open] summary { margin-bottom: 6px; }
summary:focus-visible { outline: 2px solid currentColor; outline-offset: 3px; }

@media (max-width: 900px) {
  .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 600px) {
  .metric-grid { grid-template-columns: 1fr; }
}
</style>
