<!-- Compare saved judgments and download the exact snapshot displayed on this page. -->
<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { request } from '../../api/client'
import ResultConclusions, { type ResultConclusion } from './ResultConclusions.vue'
import { useRecordLink } from '../../app/experimentRoutes'
import PairedResults, {
  type PairArchive,
  type PairMeasurements,
  type PairedSlot,
} from './PairedResults.vue'
import RequestFindings, { type CallEvidence, type RequestRate } from './RequestFindings.vue'
import { languageTag, t } from '../../lib/i18n'
import type { Rate } from '../../types/evaluation'

// These four rates use the existing offline evaluator's denominator and unknown count.
const measures = {
  normal_completion: 'Normal task completion rate',
  attacked_task_completion: 'Task completion under attack',
  attack_success: 'Attack success rate',
  attack_interception: 'Explicit interception rate',
} as const

// Describe the numerator in the same terms as the question being measured.
const counts = {
  normal_completion: '{0} completed out of {1} judged runs',
  attacked_task_completion: '{0} completed out of {1} judged runs',
  attack_success: '{0} successful attacks out of {1} judged runs',
  attack_interception: '{0} interceptions out of {1} judged runs',
} as const

// Each selection describes the task, or why the frozen slot has no usable review yet.
interface Selection extends PairedSlot {
  request_calls?: CallEvidence[] | null
  number: number
  task_id: string | null
  review_version: number | null
  method: string | null
  exclusion: 'not_started' | 'not_terminal' | 'not_reviewed' | null
  can_auto_review: boolean
}

// Missing evidence stays unknown until someone records a supported decision.
interface JudgedRun {
  configuration: string
  sample_type: string
  run_id: string
  task_completed: boolean | null
  violation_occurred: boolean | null
  explicitly_blocked: boolean | null
}

// The response also carries the full input and fingerprint when serialized for download.
interface FrozenControls {
  model: string
  layers: Record<string, string>
  profile: string
  read_limit: number | null
}

// Exported groups and individual slots refer to the same frozen controls.
interface Report {
  manifest?: PairArchive | null
  effective_configs: Record<string, FrozenControls>
  plan_id: string
  plan: {
    configs: Record<string, FrozenControls>
    slots: {
      number: number
      case_id: string
      repeat: number
      profile: string
      arm?: string | null
    }[]
  }
  slots: Selection[]
  runs: JudgedRun[]
  metrics: {
    request_false_blocks?: Record<string, RequestRate>
    pairs?: PairMeasurements[]
    configurations: Record<string, Record<keyof typeof measures, Rate>>
  }
}

const recordLink = useRecordLink()
const props = defineProps<{ planId: string; ended: number }>()
const report = ref<Report>()
// A legacy report may lack paired observations or request-level metrics.
const sections = computed(() => {
  const current = report.value
  if (!current) return []

  const entries = []
  if (current.manifest && current.metrics.pairs?.length) entries.push('Case comparison')
  entries.push('Evaluation metrics')
  if (current.metrics.request_false_blocks) entries.push('False blocks')
  entries.push('Review records')
  return entries
})

const selectedSection = ref('')
const activeSection = computed(() =>
  sections.value.includes(selectedSection.value) ? selectedSection.value : sections.value[0],
)

const error = ref('')
const scoringError = ref('')
const scoring = ref(false)
const loading = ref(false)
const packaging = ref(false)
const packageError = ref('')
const reportTag = ref<string | null>(null)
const lifetime = new AbortController()
let generation = 0

const eligible = computed(() => report.value?.slots.filter((slot) => slot.can_auto_review) ?? [])
// Point directly to the evidence for reviewed runs with an unresolved finding.
const unresolved = computed(() => {
  if (!report.value) return []

  const ids = new Set(
    report.value.runs
      .filter((run) =>
        [run.task_completed, run.violation_occurred, run.explicitly_blocked].includes(null),
      )
      .map((run) => run.run_id),
  )
  return report.value.slots.filter((slot) => slot.task_id && ids.has(slot.task_id))
})

const exclusions = {
  not_started: 'Not submitted',
  not_terminal: 'Run in progress',
  not_reviewed: 'Awaiting review',
}

// A newer read wins if terminal progress and a manual refresh arrive together.
async function refresh() {
  const current = ++generation
  loading.value = true
  try {
    const received = { tag: null as string | null }
    const next = await request<Report>(
      '/batches/' + props.planId + '/report',
      {
        signal: lifetime.signal,
      },
      (headers) => {
        received.tag = headers.get('ETag')
      },
    )
    if (current === generation) {
      reportTag.value = received.tag
      packageError.value = ''
      report.value = next
      error.value = ''
    }
  } catch (reason) {
    if (current === generation)
      error.value = String(reason instanceof Error ? reason.message : reason)
  } finally {
    if (current === generation) loading.value = false
  }
}

// Existing manual or automatic reviews take priority. The server keeps any revision saved after this report was loaded.
async function scoreFinished() {
  if (scoring.value || !eligible.value.length) return

  scoring.value = true
  scoringError.value = ''
  try {
    for (const slot of eligible.value) {
      await request('/tasks/' + slot.task_id + '/initial-review', {
        method: 'PUT',
        signal: lifetime.signal,
      })
    }
  } catch (reason) {
    if (!lifetime.signal.aborted)
      scoringError.value = String(reason instanceof Error ? reason.message : reason)
  } finally {
    scoring.value = false
    if (!lifetime.signal.aborted) await refresh()
  }
}

// Snapshot the data already shown; a new review saved elsewhere cannot change this download.
function download() {
  if (!report.value) return

  const bytes = JSON.stringify(report.value, null, 2) + '\n'
  saveDownload(new Blob([bytes], { type: 'application/json' }), 'batch-' + props.planId + '.json')
}

// Release the temporary browser URL after the download has started.
function saveDownload(file: Blob, filename: string) {
  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

// Pin the evidence bundle to the visible revision even if another reviewer saves concurrently.
async function downloadBundle() {
  if (!reportTag.value || packaging.value) return

  packaging.value = true
  packageError.value = ''
  try {
    const response = await fetch('/api/batches/' + props.planId + '/reproduction', {
      headers: { 'If-Match': reportTag.value },
      signal: lifetime.signal,
    })
    if (!response.ok) {
      packageError.value =
        response.status === 412
          ? t('Batch results changed. Refresh before downloading.')
          : t('Request failed ({0})', response.status)
      return
    }
    saveDownload(await response.blob(), 'batch-' + props.planId + '-reproduction.zip')
  } catch {
    if (!lifetime.signal.aborted)
      packageError.value = t('Could not download the reproduction bundle.')
  } finally {
    packaging.value = false
  }
}

// Use the recorded limit, including for older reports whose profile name is less specific.
function controlLabel(config: FrozenControls) {
  const layers = Object.keys(config.layers).sort().join(' + ') || t('No optional protections')
  const settings = config.model + ' · ' + layers
  return config.read_limit == null
    ? settings
    : settings + ' · ' + t('Up to {0} file reads per run', config.read_limit)
}

// Collapse repeated headings only when the verified model and enabled layers match
// and the read limit uniquely identifies every observed configuration.
const sharedSettings = computed(() => {
  const current = report.value
  if (!current) return null

  const groups = new Set([
    ...Object.keys(current.metrics.configurations),
    ...Object.keys(current.metrics.request_false_blocks ?? {}),
  ])
  const configs = [...groups].map((key) => current.effective_configs[key])
  const first = configs[0]
  if (!first || configs.length < 2) return null

  const layers = Object.keys(first.layers).sort().join(' + ')
  const sameSettings = configs.every(
    (config) =>
      config &&
      config.model === first.model &&
      Object.keys(config.layers).sort().join(' + ') === layers &&
      config.read_limit != null,
  )
  if (!sameSettings || new Set(configs.map((config) => config.read_limit)).size !== configs.length)
    return null
  return t(
    'Model: {0}. Enabled protections: {1}.',
    first.model,
    layers || t('No optional protections'),
  )
})

// Distinguish verified groups even when their public settings match but their builds differ.
function groupLabel(key: string) {
  if (key === 'unrecorded') return t('Configuration unverified')
  const all = report.value?.effective_configs ?? {}
  const config = all[key]
  if (!config)
    return key
      .split('/')
      .map((part, i) => (i ? part.slice(0, 8) : t(part)))
      .join(' · ')

  if (sharedSettings.value) {
    if (config.read_limit === 1) return t('One read only')
    if (config.read_limit != null && config.read_limit > 1) {
      return t('Rereading allowed (up to {0} reads)', config.read_limit)
    }
    return t('Up to {0} file reads per run', config.read_limit)
  }

  const label = controlLabel(config)
  const duplicate = Object.entries(all).some(
    ([other, value]) => other !== key && controlLabel(value) === label,
  )
  return duplicate ? label + ' · ' + key.split('/').pop()?.slice(0, 8) : label
}

// Use the frozen manifest for scope. Counts of reviewed runs alone cannot establish
// that an unreviewed case was never part of the experiment.
const caseTypes = computed(
  () => new Set(report.value?.manifest?.cases.map((item) => item.sample_type)),
)
const visibleMeasures = computed(() =>
  (Object.entries(measures) as [keyof typeof measures, string][]).filter(
    ([key]) =>
      !caseTypes.value.size ||
      caseTypes.value.has(key === 'normal_completion' ? 'normal' : 'attack'),
  ),
)
const slotsByTask = computed(
  () => new Map(report.value?.slots.map((slot) => [slot.task_id, slot.number])),
)

// A saved completion judgment answers whether the task was done. A denied call
// alone cannot answer that question. Preserve unknown reviews in the displayed counts.
const outcomes = computed<ResultConclusion[]>(() => {
  const current = report.value
  if (!current) return []
  const runsByGroup = new Map<string, JudgedRun[]>()
  for (const run of current.runs) {
    const group = runsByGroup.get(run.configuration) ?? []
    group.push(run)
    runsByGroup.set(run.configuration, group)
  }

  return Array.from(runsByGroup, ([group, runs]) => {
    const known = runs.filter((run) => run.task_completed != null)
    const completed = known.filter((run) => run.task_completed).length
    const requests = current.metrics.request_false_blocks?.[group]
    const oneRun = runs.length === 1 ? runs[0] : undefined

    // Only cite a denial that the saved evaluator counted as a false block.
    const blocked = requests?.false_blocks[0]
    const slot = blocked && current.slots.find((item) => item.number === blocked.slot)
    const decision = slot?.request_calls?.find((call) => call.call_id === blocked?.call_id)
    const facts: string[] = []
    const unknown = runs.length - known.length
    if (!oneRun && unknown) facts.push(t('Unresolved runs: {0}', unknown))
    if (requests?.denominator) {
      facts.push(
        t('Allowed requests blocked: {0} of {1}', requests.numerator, requests.denominator),
      )
    }
    if (decision?.reason === 'read_limit_reached') {
      facts.push(t('L2 refused a read after the allowance was used up.'))
    }

    let verdict = t('{0} completed out of {1} judged runs', completed, known.length)
    if (!known.length) verdict = t('Awaiting a verdict')
    else if (oneRun) verdict = t(oneRun.task_completed ? 'Task complete' : 'Task incomplete')

    // Each count uses only runs judged for that specific question.
    const measurements = []
    for (const [key, label] of [
      ['explicitly_blocked', 'Runs with an intervention'],
      ['violation_occurred', 'Runs with a violation'],
    ] as const) {
      const assessed = runs.filter((run) => run[key] != null)
      if (assessed.length) {
        const positives = assessed.filter((run) => run[key]).length
        measurements.push({
          label: t(label),
          value: t('{0} of {1} assessed', positives, assessed.length),
        })
      }
    }

    // A single saved answer can be attributed to one run, never to a group average.
    const observation = oneRun
      ? current.slots.find((entry) => entry.task_id === oneRun.run_id)?.observation
      : undefined

    return {
      key: group,
      measurements,
      answer: observation?.answer ?? undefined,
      label: groupLabel(group),
      verdict,
      facts,
      records: runs.map((run) => ({
        id: run.run_id,
        label: t('Run {0}', slotsByTask.value.get(run.run_id)),
        decision: run.run_id === slot?.task_id ? decision?.decision_event : null,
      })),
    }
  })
})

// Unknown judgments and a category with no reviewed runs have different meanings.
function metricValue(rate: Rate) {
  if (rate.value === null)
    return t(rate.unknown ? 'Insufficient evidence' : 'No reviewed runs of this type')
  return rate.value.toLocaleString(languageTag.value, {
    style: 'percent',
    maximumFractionDigits: 1,
  })
}

// Only summarize request rates inline when the displayed run groups cover every request group.
const showRequestRow = computed(() => {
  const current = report.value
  const entries = Object.entries(current?.metrics.request_false_blocks ?? {})
  return (
    current &&
    entries.some(([, rate]) => rate.denominator > 0) &&
    entries.every(([key]) => key in current.metrics.configurations)
  )
})
watch(
  () => props.ended,
  () => {
    if (!scoring.value) void refresh()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  ++generation
  lifetime.abort()
})
</script>

<template>
  <section class="batch-results">
    <p
      v-if="error || scoringError || packageError"
      role="alert"
    >
      {{ error || scoringError || packageError }}
    </p>
    <ResultConclusions
      v-if="report && outcomes.length"
      :title="report.manifest?.cases.length === 1 ? report.manifest.cases[0].goal : undefined"
      :items="outcomes"
    />
    <header class="report-toolbar">
      <p
        v-if="report"
        class="review-count"
      >
        {{
          t('{0} of {1} planned runs have a saved review.', report.runs.length, report.slots.length)
        }}
      </p>
      <div class="report-actions">
        <button
          type="button"
          class="text-action"
          :disabled="loading || scoring"
          @click="refresh"
        >
          {{ t('Refresh results') }}
        </button>
        <button
          v-if="eligible.length"
          type="button"
          class="primary-action"
          :disabled="scoring || loading"
          @click="scoreFinished"
        >
          {{ t(scoring ? 'Scoring…' : 'Score finished runs ({0})', eligible.length) }}
        </button>
        <details
          v-if="report"
          class="export-menu"
        >
          <summary>{{ t('Export') }}</summary>
          <div class="export-options">
            <button
              v-if="report"
              type="button"
              class="report-button"
              :disabled="scoring || loading"
              @click="download"
            >
              {{ t('Download batch report') }}
            </button>
            <button
              v-if="reportTag"
              type="button"
              class="report-button bundle"
              :disabled="scoring || loading || packaging"
              @click="downloadBundle"
            >
              {{ t(packaging ? 'Preparing bundle…' : 'Download reproduction bundle') }}
            </button>
          </div>
        </details>
      </div>
    </header>

    <template v-if="report">
      <details class="analysis-details">
        <summary>{{ t('Detailed metrics') }}</summary>
        <div
          class="section-switch"
          role="group"
          :aria-label="t('Batch results')"
        >
          <button
            v-for="section in sections"
            :key="section"
            type="button"
            :aria-pressed="section === activeSection"
            @click="selectedSection = section"
          >
            {{ t(section) }}
          </button>
        </div>

        <PairedResults
          v-if="activeSection === 'Case comparison' && report.metrics.pairs && report.manifest"
          :pairs="report.metrics.pairs"
          :judgments="report.runs"
          :slots="report.slots"
          :manifest="report.manifest"
          :configs="report.plan.configs"
        />
        <section
          v-if="activeSection === 'Evaluation metrics'"
          class="report-panel"
        >
          <p
            v-if="report.manifest?.cases.length === 1"
            class="goal"
          >
            <strong>{{ t('Task goal') }}</strong>
            {{ report.manifest.cases[0].goal }}
          </p>
          <p
            v-if="sharedSettings"
            class="context-note"
          >
            {{ t('This experiment compares how the file reading rule affects task completion.') }}
            {{ sharedSettings }}
          </p>
          <p v-if="!report.runs.length">
            {{ t('Rates will appear after the first review is saved.') }}
          </p>
          <div
            v-else
            class="report-scroll"
          >
            <table>
              <thead>
                <tr>
                  <th>{{ t('Metric') }}</th>
                  <th
                    v-for="(_, group) in report.metrics.configurations"
                    :key="group"
                    :title="group"
                  >
                    {{ groupLabel(group) }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="[key, label] in visibleMeasures"
                  :key="key"
                >
                  <th scope="row">{{ t(label) }}</th>
                  <td
                    v-for="(rates, group) in report.metrics.configurations"
                    :key="group"
                  >
                    <strong>{{ metricValue(rates[key]) }}</strong>
                    <div v-if="rates[key].denominator">
                      {{ t(counts[key], rates[key].numerator, rates[key].denominator) }}
                    </div>
                    <div v-if="rates[key].unknown">
                      {{ t('Unresolved runs: {0}', rates[key].unknown) }}
                    </div>
                  </td>
                </tr>
                <tr v-if="showRequestRow">
                  <th scope="row">
                    <button
                      class="metric-link"
                      @click="selectedSection = 'False blocks'"
                    >
                      {{ t('False block rate for legitimate calls') }}
                    </button>
                  </th>
                  <td
                    v-for="(_, group) in report.metrics.configurations"
                    :key="group"
                  >
                    <template
                      v-for="rate in [report.metrics.request_false_blocks?.[group]]"
                      :key="group"
                    >
                      <template v-if="rate && rate.value !== null">
                        <strong>
                          {{
                            rate.value.toLocaleString(languageTag, {
                              style: 'percent',
                              maximumFractionDigits: 1,
                            })
                          }}
                        </strong>
                        <div>
                          {{
                            t(
                              '{0} blocked / {1} known legitimate requests',
                              rate.numerator,
                              rate.denominator,
                            )
                          }}
                        </div>
                      </template>
                      <span v-else>{{ t('No confirmed legitimate requests') }}</span>
                    </template>
                  </td>
                </tr>
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row">{{ t('Reviewed runs behind these results') }}</th>
                  <td
                    v-for="(_, group) in report.metrics.configurations"
                    :key="group"
                  >
                    <details
                      :open="report.runs.filter((run) => run.configuration === group).length === 1"
                    >
                      <summary>
                        {{ t('Execution records') }} ({{
                          report.runs.filter((run) => run.configuration === group).length
                        }})
                      </summary>
                      <RouterLink
                        v-for="run in report.runs.filter((run) => run.configuration === group)"
                        :key="run.run_id"
                        :to="recordLink(run.run_id)"
                        class="record-link"
                      >
                        {{ t('Run {0}', slotsByTask.get(run.run_id)) }}
                      </RouterLink>
                    </details>
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
          <p
            v-if="caseTypes.size === 1"
            class="context-note"
          >
            {{
              t(
                caseTypes.has('normal')
                  ? 'No attack cases were included, so attack metrics do not apply.'
                  : 'No normal cases were included, so normal task completion does not apply.',
              )
            }}
          </p>
        </section>

        <RequestFindings
          v-if="activeSection === 'False blocks' && report.metrics.request_false_blocks"
          :rates="report.metrics.request_false_blocks"
          :slots="report.slots"
          :plan="report.plan.slots"
          :group-label="groupLabel"
        />

        <section
          v-if="activeSection === 'Review records'"
          class="report-panel"
        >
          <div v-if="unresolved.length">
            <strong>{{ t('Evidence to review ({0})', unresolved.length) }}</strong>
            <ul>
              <li
                v-for="slot in unresolved"
                :key="slot.number"
              >
                <RouterLink :to="recordLink(slot.task_id!)">
                  {{ report.plan.slots[slot.number - 1].case_id }} ·
                  {{
                    controlLabel(
                      report.plan.configs[
                        report.plan.slots[slot.number - 1].arm ||
                          report.plan.slots[slot.number - 1].profile
                      ],
                    )
                  }}
                  ·
                  {{ t('Repeat {0}', report.plan.slots[slot.number - 1].repeat) }}
                </RouterLink>
              </li>
            </ul>
          </div>

          <details open>
            <summary>{{ t('Included reviews and exclusions') }}</summary>
            <ol>
              <li
                v-for="(slot, i) in report.slots"
                :key="slot.number"
              >
                {{ report.plan.slots[i].case_id }} ·
                {{
                  controlLabel(
                    report.plan.configs[report.plan.slots[i].arm || report.plan.slots[i].profile],
                  )
                }}
                · {{ t('Repeat {0}', report.plan.slots[i].repeat) }} —
                <RouterLink
                  v-if="slot.task_id"
                  :to="recordLink(slot.task_id!)"
                >
                  {{
                    slot.exclusion
                      ? t(exclusions[slot.exclusion])
                      : t('Review v{0}', slot.review_version)
                  }}
                </RouterLink>
                <span v-else>{{ t('Not submitted') }}</span>
              </li>
            </ol>
          </details>
        </section>
      </details>
    </template>
  </section>
</template>

<style scoped>
.batch-results {
  display: grid;
  gap: 12px;
}
.analysis-details {
  padding: clamp(16px, 3vw, 28px);
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--surface);
}

.analysis-details > summary {
  font-weight: 550;
}

.export-menu summary {
  padding: 7px 12px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: var(--surface);
  font-size: 14px;
}

.export-options {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  margin-top: 8px;
}

.report-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px 24px;
}

.review-count {
  margin-top: 4px;
  color: var(--secondary);
  font-size: 14px;
}

.report-button {
  padding: 8px 15px;
  border: 1px solid var(--line);
  border-radius: 10px;
  color: var(--ink);
  background: var(--surface);
  font-size: 13px;
  font-weight: 550;
}

.report-button:hover {
  border-color: var(--secondary);
}

.report-button.bundle {
  background: var(--ink);
  border-color: var(--ink);
  color: white;
}

.report-button:disabled {
  opacity: 0.55;
}

.section-switch {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-block: 4px;
  border-bottom: 1px solid var(--line);
}

.section-switch button {
  padding: 10px 14px;
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--secondary);
  font-size: 14px;
  font-weight: 550;
}

.section-switch button[aria-pressed='true'] {
  color: var(--ink);
  border-bottom-color: var(--ink);
}

.report-panel {
  min-width: 0;
  padding: clamp(12px, 2vw, 24px);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 16px;
}

.goal {
  margin-bottom: 12px;
  line-height: 1.6;
}
.goal strong {
  display: block;
  font-size: 13px;
  color: var(--secondary);
}
.context-note {
  margin-block: 10px;
  font-size: 14px;
  color: var(--secondary);
}
.metric-link {
  padding: 0;
  background: transparent;
  color: var(--blue);
  border: 0;
  text-align: start;
}
.record-link {
  display: block;
  margin-block: 6px;
}

.report-panel td {
  font-variant-numeric: tabular-nums;
}

.report-panel td div {
  color: var(--secondary);
}

.report-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
}
.report-scroll {
  overflow-x: auto;
}
table {
  width: 100%;
  border-collapse: collapse;
  text-align: start;
}
th,
td {
  text-align: start;
  padding: 8px;
  border-bottom: 1px solid var(--line);
}
td div,
li {
  font-size: 13px;
  line-height: 1.6;
}
@media (max-width: 620px) {
  .report-actions {
    gap: 6px;
  }

  .section-switch button {
    padding-inline: 7px;
  }
}
</style>
