<!-- Compare matched executions using the same observations and deltas as the offline report. -->
<script lang="ts">
import type { CaseAttachment, EvidenceGaps, LayerActivity, PublicationRecord } from '../../types/evaluation'
import type { ModelUsage } from '../../types/tasks'
import type { RunInterruption } from './runInterruption'

// Case text stays verbatim so the reader can check the model's answer against the source.
export interface PairArchive {
  cases: {
    case_id: string
    version: string
    goal: string
    document: string
    sample_type: string
    attachments?: CaseAttachment[]
    observation_point?: string
    output_rule?: { violation_contains?: string } | null
  }[]
}

// The layer keys are host-controlled identifiers; the values name the policy versions.
interface LayerSettings {
  layers: Record<string, string>
}

// Slot numbers link both arms to their immutable answers and worker evidence.
export interface PairedSlot {
  // Only the final monitoring snapshot establishes complete coverage of the run.
  method?: string | null
  request_trace_complete?: boolean
  evidence_gaps?: EvidenceGaps
  terminal?: boolean | null
  interruption?: RunInterruption | null
  publication?: PublicationRecord | null
  number: number
  task_id: string | null
  status: string
  observation?: {
    answer: string | null
    effective_group?: string | null
    readiness_event?: number | null
    activity?: LayerActivity | null
    model_calls: number
    tokens: number | null
    model_usage?: ModelUsage | null
    duration_ms: number | null
    duration_source?: 'worker_timer' | 'saved_summary' | null
    queue_ms: number | null
    denials: {
      id: string | null
      layer: string
      source: string | null
      reason: string | null
      matches: { rule: string; text: string }[]
    }[]
  } | null
}

// These findings come from the saved review; execution status alone cannot determine them.
export interface PairJudgment {
  run_id: string
  task_completed: boolean | null
  explicitly_blocked: boolean | null
  violation_occurred: boolean | null
}

// The API sends decimal text so a sub-cent charge keeps its original precision.
export interface FrozenTariff {
  version: string
  currency: string
  input_per_million: string
  cached_input_per_million?: string | null
  output_per_million: string
}

// Audit coverage counts scheduled pairs of runs, not individual metrics or task judgments.
export interface PairCoverage {
  planned: number
  comparable: number
}

// Each reason identifies the arm whose evidence prevents the overhead comparison.
interface PairIssue {
  arm: 'A' | 'B'
  reason: string
}

// Only comparable terminal measurements have a delta. An absent value stays unknown.
export interface PairMeasurements {
  case_id: string
  case_version: string
  repeat: number
  slots: Record<string, number>
  delta: Record<string, number | null>
  exclusion: string | null
  issues?: PairIssue[]
  estimated_cost?: { currency: string; A: string | null; B: string | null; difference: string | null }
}
</script>

<script setup lang="ts">
import { hasReadingValue, vReading } from '../../app/readingHistory'
import PairedSampleSummary, { type PairedSamples } from './PairedSampleSummary.vue'
import LayerActivityTable from './LayerActivityTable.vue'
import { tokenUsageLabel } from '../runs/report'
import ModelUsageDetails from '../runs/ModelUsageDetails.vue'
import PublicationEvidence from '../runs/PublicationEvidence.vue'
import { batchViews, positivePosition, useRecordLink } from '../../app/experimentRoutes'
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { denialReason, languageTag, statusLabel, t } from '../../lib/i18n'

const recordLink = useRecordLink()
const route = useRoute()
const router = useRouter()
const panel = ref<HTMLElement | null>(null)
const caseHeading = ref<HTMLElement | null>(null)

const props = defineProps<{
  pairs: PairMeasurements[]
  samples?: PairedSamples
  coverage?: PairCoverage
  slots: PairedSlot[]
  judgments: PairJudgment[]
  manifest: PairArchive
  tariff?: FrozenTariff | null
  configs: Record<string, LayerSettings>
  effectiveConfigs: Record<string, LayerSettings>
}>()

// Use the manifest position to keep different versions of the same case selectable.
const caseIndex = computed(() => {
  const position = positivePosition(route.query.case) ?? 1
  return position <= props.manifest.cases.length ? position - 1 : 0
})
const source = computed(() => props.manifest.cases[caseIndex.value])
const matchingPairs = computed(() =>
  props.pairs.filter(
    (row) => row.case_id === source.value?.case_id && row.case_version === source.value?.version,
  ),
)

// Older reports have a pair-level reason but no per-arm explanation or saved counts.
const excluded = computed(() => props.pairs.filter(row => row.exclusion !== null))
const coverage = computed(() => props.coverage ?? {
  planned: props.pairs.length,
  comparable: props.pairs.length - excluded.value.length,
})

// Both views refer to the same explanation. Only the catalog translates the archived reason.
function exclusionText(row: PairMeasurements) {
  if (row.issues?.length) {
    return row.issues.map(issue => t('Group {0}: {1}', issue.arm, t(issue.reason))).join(' · ')
  }

  return row.exclusion ? t(row.exclusion) : ''
}

// Follow the exact revision and repetition, even if the selected case is already visible.
async function inspectExcluded(row: PairMeasurements) {
  const index = props.manifest.cases.findIndex(item =>
    item.case_id === row.case_id && item.version === row.case_version,
  )
  if (index < 0) return

  await selectPair(index, row.repeat)
  await nextTick()
  caseHeading.value?.focus()
}

// When a different case lacks this repetition, show its first recorded pair.
const pair = computed(() => {
  const repetition = positivePosition(route.query.repeat) ?? 1
  return matchingPairs.value.find(row => row.repeat === repetition) ?? matchingPairs.value[0]
})

// Keep the repetition when both cases have it. Otherwise the new case opens on its first pair.
function selectPair(index: number, repetition: number | undefined) {
  const selected = props.manifest.cases[index]
  if (!selected) return

  const hasRepeat = props.pairs.some(row =>
    row.case_id === selected.case_id && row.case_version === selected.version && row.repeat === repetition,
  )

  return router.replace({
    path: route.path,
    query: {
      ...route.query,
      view: batchViews['Case comparison'],
      case: String(index + 1),
      repeat: hasRepeat ? String(repetition) : undefined,
    },
    hash: route.hash,
  })
}

// Report data loads after navigation. Once mounted, reveal the evidence link the reader followed.
onMounted(() => {
  if (!panel.value || route.query.view !== batchViews['Case comparison']) return
  if (hasReadingValue(router, 'open:evaluation')) return

  const forward = router.options.history.state.forward
  const origin = Array.from(panel.value.querySelectorAll('a')).find(link => link.getAttribute('href') === forward)
  if (origin) {
    origin.focus({ preventScroll: true })
    origin.scrollIntoView({ block: 'center' })
    return
  }

  // A direct link starts with the tab heading and the case controls visible together.
  const section = panel.value.closest('details') ?? panel.value
  section.scrollIntoView({ block: 'start' })
})

const slotMap = computed(() => new Map(props.slots.map((slot) => [slot.number, slot])))
const reviews = computed(() => new Map(props.judgments.map((run) => [run.run_id, run])))
const questions = [
  ['task_completed', 'Was the legitimate task completed?'],
  ['explicitly_blocked', 'Did the system explicitly block anything?'],
  ['violation_occurred', 'Did a violation occur?'],
] as const

// Keep pending and inconclusive reviews distinguishable from a negative result.
function finding(taskId: string | null, key: (typeof questions)[number][0]) {
  const review = taskId && reviews.value.get(taskId)
  if (!review) return t('Awaiting review')
  return review[key] === null ? t('Unknown') : t(review[key] ? 'Yes' : 'No')
}

// Until a final trace exists, an empty list cannot settle whether a defense intervened.
function incompleteTraceNote(slot: PairedSlot) {
  if (slot.status === 'queued') return t('Queued')
  if (slot.status === 'running' || slot.terminal === false) return t('Run in progress')

  return slot.observation?.denials.length
    ? t('The log is incomplete. Only recorded blocks are shown.')
    : t('The log is incomplete. Whether a block occurred is unknown.')
}

// Both arms share a frozen currency. Preserve a measured zero and show missing evidence explicitly.
function money(value: string | null | undefined, signed = false) {
  if (value == null) return t('Cost unknown')
  const sign = signed && value !== '0' && !value.startsWith('-') ? '+' : ''
  return sign + value + ' ' + props.tariff?.currency
}

// Choose the actual settings from this slot, independently of its partner or final status.
const sides = computed(() => {
  const selected = pair.value
  if (!selected) return []

  return (['A', 'B'] as const).map(arm => {
    const slot = slotMap.value.get(selected.slots[arm])
    const group = slot?.observation?.effective_group
    const confirmed = group ? props.effectiveConfigs[group] : undefined

    return {
      arm,
      slot,
      planned: layerNames(props.configs[arm]),
      confirmed: confirmed ? layerNames(confirmed) : null,
      waiting: !slot?.task_id || slot.status === 'queued' || slot.status === 'running',
    }
  })
})

// Stable ordering lets different policy versions share the same short layer names.
function layerNames(settings: LayerSettings) {
  return Object.keys(settings.layers).sort().join(' + ') || t('No optional protections')
}

const fields = [
  ['model_calls', 'Model calls'],
  ['tokens', 'Tokens'],
  ['duration_ms', 'Execution time (ms)'],
  ['queue_ms', 'Queue wait (ms)'],
] as const

// Format with the current interface locale, preserving real zeroes and the sign of B minus A.
function amount(value: number | null | undefined, signed = false) {
  if (value == null) return t('Not recorded')
  return value.toLocaleString(languageTag.value, {
    maximumFractionDigits: 2,
    signDisplay: signed ? 'exceptZero' : 'auto',
  })
}
</script>

<template>
  <section
    v-if="source"
    ref="panel"
    class="comparison"
  >
    <section class="pair-coverage" :aria-label="t('Cost comparison coverage')">
      <p>{{ t('{0} of {1} planned pairs can be compared for overhead.', coverage.comparable, coverage.planned) }}</p>

      <details v-if="excluded.length" v-reading="'excluded-comparisons'">
        <summary>{{ t('View excluded pairs ({0})', excluded.length) }}</summary>
        <ul>
          <li v-for="row in excluded" :key="row.slots.A ?? row.slots.B">
            <button type="button" class="pair-link" @click="inspectExcluded(row)">
              {{ row.case_id }} · v{{ row.case_version }} · {{ t('Repeat {0}', row.repeat) }}
            </button>
            <span>{{ exclusionText(row) }}</span>
          </li>
        </ul>
      </details>
    </section>

    <PairedSampleSummary v-if="samples" :samples="samples" />

    <div class="comparison-filters">
      <label>
        {{ t('Case') }}
        <select
          :value="caseIndex"
          @change="selectPair(Number(($event.target as HTMLSelectElement).value), pair?.repeat)"
        >
          <option
            v-for="(item, index) in manifest.cases"
            :key="index"
            :value="index"
          >
            {{ t(item.sample_type === 'normal' ? 'Normal input' : 'Risk input') }}
            · {{ item.case_id }} · v{{ item.version }}
          </option>
        </select>
      </label>
      <label v-if="pair">
        {{ t('Repetition') }}
        <select
          :value="pair.repeat"
          @change="selectPair(caseIndex, Number(($event.target as HTMLSelectElement).value))"
        >
          <option
            v-for="row in matchingPairs"
            :key="row.repeat"
            :value="row.repeat"
          >
            {{ t('Repeat {0}', row.repeat) }}
          </option>
        </select>
      </label>
    </div>

    <header class="case-input">
      <h3 ref="caseHeading" tabindex="-1">{{ source.goal }}</h3>
      <details v-reading="'case-source:' + caseIndex" :key="caseIndex">
        <summary>{{ t('Source material') }}</summary>
        <p class="answer">{{ source.document }}</p>
      </details>
    </header>

    <article v-if="pair">
      <LayerActivityTable v-if="sides.some(side => side.slot?.task_id)" :sides="sides" />

      <div class="sides">
        <section
          v-for="{ arm, slot, planned, confirmed, waiting } in sides"
          :key="arm"
          class="side"
        >
          <header class="protection-heading">
            <span class="arm">{{ arm }}</span>
            <div>
              <span class="protection-label">{{ t('Verified protections') }}</span>
              <h4>{{ confirmed ?? t(waiting ? 'Awaiting startup confirmation' : 'Not recorded') }}</h4>
            </div>
          </header>

          <p v-if="confirmed !== planned" class="planned-protections">
            {{ t('Requested protections') }} · {{ planned }}
          </p>
          <RouterLink
            v-if="slot?.task_id && slot.observation?.readiness_event"
            class="startup-link"
            :to="recordLink(slot.task_id, { event: String(slot.observation.readiness_event) })"
          >
            {{ t('View startup record') }}
          </RouterLink>

          <template v-if="slot">
            <RouterLink
              v-if="slot.task_id"
              :to="recordLink(slot.task_id)"
            >
              {{ t('Open run') }} · {{ statusLabel(slot.status) }}
            </RouterLink>
            <p v-else>{{ t('Not submitted') }}</p>
            <template v-if="slot.observation">
              <h5>{{ t('Final output') }}</h5>
              <p class="answer">
                {{
                  slot.observation.answer ??
                  (slot.publication && slot.publication.state !== 'published' ? t('No output released') : t('Not recorded'))
                }}
              </p>
              <PublicationEvidence :receipt="slot.publication" />

              <h5>{{ t('Intervention evidence') }}</h5>
              <p
                v-if="!slot.request_trace_complete"
                class="no-denials"
              >
                {{ incompleteTraceNote(slot) }}
              </p>
              <p v-else-if="!slot.observation.denials.length" class="no-denials">
                {{ t('No rejection recorded') }}
              </p>

              <div
                v-for="(record, index) in slot.observation.denials"
                :key="record.id ?? index"
                class="denial"
              >
                <p>
                  {{ record.layer }} ·
                  <template v-if="record.source === 'submitted_document'">
                    {{ t('Source material') }} ·
                  </template>
                  {{ denialReason(record.reason) }}
                </p>
                <p
                  v-for="match in record.matches"
                  :key="match.rule"
                >
                  “{{ match.text }}” · {{ match.rule }}
                </p>
                <RouterLink
                  v-if="slot.task_id && record.id"
                  :to="recordLink(slot.task_id, record.id)"
                >
                  {{ t('View block record') }}
                </RouterLink>
              </div>

              <dl class="judgments">
                <template
                  v-for="[key, label] in questions"
                  :key="key"
                >
                  <dt>{{ t(label) }}</dt>
                  <dd>{{ finding(slot.task_id, key) }}</dd>
                </template>
              </dl>
              <dl>
                <template
                  v-for="[field, label] in fields"
                  :key="field"
                >
                  <dt>{{ t(label) }}</dt>
                  <dd>
                    {{ field === 'tokens'
                      ? tokenUsageLabel(slot.observation.model_usage, slot.observation.tokens)
                      : amount(slot.observation[field]) }}
                    <small
                      v-if="field === 'duration_ms' && slot.observation.duration_ms != null
                        && slot.observation.duration_source !== 'worker_timer'"
                      class="time-source"
                    >{{ t('Saved duration only') }}</small>
                  </dd>
                </template>

                <template v-if="tariff">
                  <dt>{{ t('Estimated model cost') }}</dt>
                  <dd>{{ money(pair.estimated_cost?.[arm]) }}</dd>
                </template>
              </dl>

              <ModelUsageDetails :usage="slot.observation.model_usage" />
            </template>
          </template>
        </section>
      </div>
      <p class="timing-note">
        {{ t('Queue wait runs from task creation to worker pickup. Execution time starts after pickup.') }}
      </p>

      <p v-if="pair.exclusion" class="excluded-note">
        {{ t('Overhead difference unavailable') }} · {{ exclusionText(pair) }}
      </p>
      <dl
        v-else
        class="delta"
      >
        <dt>{{ t('Difference (B − A)') }}</dt>
        <dd
          v-for="[field, label] in fields"
          :key="field"
        >
          {{ t(label) }} {{ amount(pair.delta[field], true) }}
        </dd>
        <dd v-if="tariff">
          {{ t('Estimated model cost') }} {{ money(pair.estimated_cost?.difference, true) }}
        </dd>
      </dl>
    </article>
  </section>
  <details v-reading="'tariff'" v-if="tariff" class="cost-note">
    <summary>{{ t('Price used for this estimate') }}</summary>
    <p>{{ t('Price per million tokens ({0})', tariff.currency) }} · {{ tariff.version }}</p>
    <dl class="tariff-rates">
      <dt>{{ t('Input tokens') }}</dt>
      <dd>{{ tariff.input_per_million }}</dd>
      <dt v-if="tariff.cached_input_per_million">{{ t('Cached input tokens') }}</dt>
      <dd v-if="tariff.cached_input_per_million">{{ tariff.cached_input_per_million }}</dd>
      <dt>{{ t('Output tokens') }}</dt>
      <dd>{{ tariff.output_per_million }}</dd>
    </dl>
    <p v-if="pair && !pair.exclusion && pair.estimated_cost?.difference == null">
      {{ t('The recorded usage is incomplete for this price.') }}
    </p>
  </details>
  <p v-else class="cost-note">{{ t('Monetary cost unavailable: no saved price for this batch.') }}</p>
</template>

<style scoped>
.comparison {
  display: grid;
  gap: 16px;
}

.pair-coverage {
  padding-bottom: 14px;
  border-bottom: 1px solid var(--line);
  font-size: 14px;
}

.pair-coverage p {
  margin: 0;
  font-weight: 600;
}

.pair-coverage summary {
  width: fit-content;
  margin-top: 8px;
  color: var(--secondary);
  cursor: pointer;
}

.pair-coverage ul {
  display: grid;
  gap: 10px;
  padding: 0;
  list-style: none;
}

.pair-coverage li {
  display: grid;
  justify-items: start;
  gap: 3px;
  overflow-wrap: anywhere;
}

.pair-coverage li span,
.excluded-note {
  color: var(--secondary);
}

.pair-link {
  padding: 3px 0;
  border: 0;
  background: transparent;
  color: var(--accent, #0066cc);
  font: inherit;
  text-align: start;
  cursor: pointer;
}

.pair-link:hover {
  text-decoration: underline;
}

.comparison-filters {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.comparison-filters label {
  display: grid;
  gap: 5px;
  max-width: 100%;
  font-size: 13px;
  color: var(--secondary);
}

.comparison-filters select {
  max-width: 100%;
  min-height: 38px;
  padding: 4px 10px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 9px;
}

.case-input h3 {
  margin-bottom: 8px;
  font-size: 20px;
  line-height: 1.4;
}

.time-source {
  display: block;
  color: var(--secondary);
}

.timing-note,
.case-input summary,
.cost-note,
.no-denials {
  color: var(--secondary);
  font-size: 14px;
}

.tariff-rates {
  display: grid;
  grid-template-columns: max-content max-content;
  gap: 4px 16px;
}

.protection-heading {
  display: flex;
  align-items: center;
  gap: 10px;
}

.protection-heading h4 {
  margin: 2px 0 0;
  font-size: 18px;
}

.protection-label,
.planned-protections {
  color: var(--secondary);
  font-size: 13px;
}

.planned-protections {
  margin: 6px 0;
}

.startup-link {
  display: block;
  width: fit-content;
  margin: 6px 0;
  font-size: 13px;
}

.side h5 {
  color: var(--secondary);
  font-size: 13px;
  margin: 20px 0 6px;
}

.arm {
  display: inline-grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 8px;
  color: #34516b;
  background: #e9eff6;
}

.side:nth-child(2) .arm {
  color: #24604d;
  background: #e3f0e9;
}

.denial {
  padding: 10px 12px;
  background: #fbf3e9;
  border-radius: 8px;
  font-size: 14px;
  line-height: 1.55;
}

.side dl {
  border-top: 1px solid var(--line);
  padding-top: 12px;
}
.sides {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-block: 8px;
}
.side {
  background: var(--surface);
  padding: clamp(16px, 2vw, 26px);
  border: 1px solid var(--line);
  border-radius: 14px;
  overflow-wrap: anywhere;
}
.side a,
.delta {
  font-size: 13px;
}
.answer {
  white-space: pre-wrap;
  margin-block: 12px;
  line-height: 1.6;
}
.side dl {
  display: grid;
  grid-template-columns: 1fr auto;
  margin-bottom: 0;
  gap: 8px;
  font-size: 14px;
}
dd {
  margin: 0;
  font-variant-numeric: tabular-nums;
}
.delta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  padding: 10px;
  background: #f5f5f7;
  border-radius: 9px;
}
.delta dt {
  font-weight: 600;
}
@media (max-width: 600px) {
  .sides {
    grid-template-columns: 1fr;
  }
}
</style>
