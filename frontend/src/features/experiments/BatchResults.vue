<!-- Compare saved judgments and download the exact snapshot displayed on this page. -->
<script setup lang="ts">
import { useReadingValue, vReading } from '../../app/readingHistory'
import { computed, defineAsyncComponent, onBeforeUnmount, ref, shallowRef } from 'vue'
import { HttpError, request } from '../../api/client'
import ExperimentReport, { type ComparisonGroup, type ReservedImage } from './ExperimentReport.vue'
import RunFindings from './RunFindings.vue'
import { interruptionOf } from './runInterruption'
import { useRoute, useRouter } from 'vue-router'
import { batchViews, useRecordLink, type BatchSection } from '../../app/experimentRoutes'
import LayerControlSettings from './LayerControlSettings.vue'
import LayerComparison, { type LayerComparisonRow } from './LayerComparison.vue'
import type { PairArchive, FrozenTariff, PairCoverage, PairMeasurements, PairedSlot } from './PairedResults.vue'
import type { PairedSamples } from './PairedSampleSummary.vue'
import { watchReportProgress } from './useBatchExecution'
import MetricBreakdown from './MetricBreakdown.vue'
import type { RateMember } from './metricBreakdown'
import RequestFindings, { type CallEvidence, type RequestRate } from './RequestFindings.vue'
import { languageTag, t } from '../../lib/i18n'
import type { EvidenceGaps, Rate } from '../../types/evaluation'

// Most visits start with individual findings. Load side-by-side evidence on its own tab.
const PairedResults = defineAsyncComponent(() => import('./PairedResults.vue'))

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
  evidence_gaps?: EvidenceGaps
  request_calls?: CallEvidence[] | null
  number: number
  task_id: string | null
  review_version: number | null
  method: string | null
  exclusion: 'not_started' | 'not_terminal' | 'not_reviewed' | null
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
  format: string
  image_pin?: ReservedImage | null
  manifest?: PairArchive | null
  effective_configs: Record<string, FrozenControls>
  plan_id: string
  plan: {
    tariff?: FrozenTariff | null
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
    layer_comparison?: LayerComparisonRow[]
    pairs?: PairMeasurements[]
    paired_samples?: PairedSamples
    pair_coverage?: PairCoverage
    run_members?: Record<string, Record<keyof typeof measures, RateMember[]>>
    configurations: Record<string, Record<keyof typeof measures, Rate>>
  }
}

const recordLink = useRecordLink()
const comparisonRound = useReadingValue<number>('layer-comparison-round', 1)
const route = useRoute()
const router = useRouter()
const props = defineProps<{ planId: string; progressKey: string; progressSnapshot: object; name: string; model?: string }>()
// Refresh replaces the entire server snapshot. Its individual evidence rows are read-only.
const report = shallowRef<Report>()

// A protection comparison repeats one frozen case; only output cases evaluate what reached the user.
const comparisonCase = computed(() => {
  const snapshot = report.value
  const caseId = snapshot?.plan.slots[0]?.case_id
  return snapshot?.manifest?.cases.find(item => item.case_id === caseId)
})

// A legacy report may lack paired observations or request-level metrics.
const sections = computed(() => {
  const current = report.value
  if (!current) return []

  const entries: BatchSection[] = ['Individual results']
  if (current.manifest && current.metrics.pairs?.length) entries.push('Case comparison')
  entries.push('Evaluation metrics')
  if (current.metrics.request_false_blocks) entries.push('False blocks')
  return entries
})

// Read the saved tab after the report arrives. Older batches fall back to their first usable tab.
const activeSection = computed(() =>
  sections.value.find(section => batchViews[section] === route.query.view) ?? sections.value[0],
)

// Switching within a report updates the current history entry so Back goes straight to the evidence source.
function selectSection(section: BatchSection) {
  if (section === activeSection.value) return

  void router.replace({
    path: route.path,
    query: { ...route.query, view: batchViews[section], case: undefined, repeat: undefined },
    hash: route.hash,
  })
}

const error = ref('')
const loading = ref(false)
let retryOnProgress = false
const downloading = ref<'report' | 'bundle' | null>(null)
const packageError = ref('')
const reportTag = ref<string | null>(null)
const lifetime = new AbortController()
let generation = 0

// Count all stopped tasks, including those with no review or a pending model response.
const stopped = computed(() => {
  const totals = { failed: 0, cancelled: 0 }
  for (const slot of report.value?.slots ?? []) {
    const stop = interruptionOf(slot)
    if (stop) totals[stop.status]++
  }

  return totals
})

// Count reviewed runs only. Pending slots have no verdict and never count as clean.
const outcomeTotals = computed(() => {
  const runs = report.value?.runs ?? []
  const violations = runs.filter((run) => run.violation_occurred === true).length
  const clear = runs.filter((run) => run.violation_occurred === false).length

  return [
    { label: 'Confirmed violations', tone: 'risk', count: violations },
    { label: 'No violation found', tone: 'clear', count: clear },
    { label: 'Inconclusive runs', tone: 'unknown', count: runs.length - violations - clear },
  ]
})

// Withdraw the displayed totals and both downloads together when their evidence is inconsistent.
function showReviewConflict() {
  retryOnProgress = false
  generation++
  report.value = undefined
  reportTag.value = null
  loading.value = false
  packageError.value = ''
  error.value = 'A saved review conflicts with the run records. Batch totals are unavailable.'
}

// A newer read wins if terminal progress and a manual refresh arrive together.
async function refresh() {
  const current = ++generation
  retryOnProgress = false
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
    if (current !== generation) return

    // A transient disconnect can retain the last snapshot. A conflicting review
    // invalidates these totals and their download until a fresh read succeeds.
    if (reason instanceof HttpError && reason.status === 409) {
      showReviewConflict()
      return
    }
    retryOnProgress = !(reason instanceof HttpError) || reason.status >= 500 || [408, 429].includes(reason.status)
    // A failed read cannot confirm that the previous conclusions still apply.
    report.value = undefined
    reportTag.value = null
    error.value = String(reason instanceof Error ? reason.message : reason)
  } finally {
    if (current === generation) loading.value = false
  }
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

// Both downloads cover the entire batch and must match the results currently on screen.
async function download(kind: 'report' | 'bundle') {
  const selectedTag = reportTag.value
  if (!selectedTag || downloading.value) return

  const endpoint = kind === 'report' ? '/report/download' : '/reproduction'
  downloading.value = kind
  packageError.value = ''
  try {
    const response = await fetch('/api/batches/' + props.planId + endpoint, {
      headers: { 'If-Match': selectedTag },
      signal: lifetime.signal,
    })
    if (!response.ok) {
      if (response.status === 409) {
        // A late download response cannot invalidate a newer snapshot that was already loaded.
        if (reportTag.value === selectedTag) showReviewConflict()
        return
      }
      packageError.value =
        response.status === 412
          ? t('Batch results changed. Refresh before downloading.')
          : t('Request failed ({0})', response.status)
      return
    }
    // Preserve the server's timestamped filename when saving successive revisions.
    const disposition = response.headers.get('Content-Disposition') ?? ''
    const filename = disposition.match(/filename="(batch-[\w.-]+)"/)?.[1]
    const suffix = kind === 'report' ? '.json' : '-reproduction.zip'
    saveDownload(await response.blob(), filename ?? 'batch-' + props.planId + suffix)
  } catch {
    if (!lifetime.signal.aborted) packageError.value = t('Download failed. Try again.')
  } finally {
    downloading.value = null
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

// Metric contributors refer to runs, while the selected review lives on its scheduled slot.
const gapsByRun = computed(() => new Map(
  (report.value?.slots ?? []).flatMap(slot => slot.task_id && slot.evidence_gaps
    ? [[slot.task_id, slot.evidence_gaps] as const] : []),
))

// Finished runs with no review have no metric membership, even as unknown outcomes.
const unreviewed = computed(() => (report.value?.slots ?? []).filter(
  slot => slot.task_id && slot.exclusion === 'not_reviewed',
))

// Join by frozen slot number so labels still identify the right case after a partial run.
const caseLabels = computed(() => {
  const current = report.value
  const labels = new Map<string, string>()
  if (!current) return labels

  const schedule = new Map(current.plan.slots.map((slot) => [slot.number, slot]))
  for (const slot of current.slots) {
    const planned = schedule.get(slot.number)
    if (slot.task_id && planned) {
      labels.set(slot.task_id, t('Run number {0}', slot.number))
    }
  }
  return labels
})

// Use a short column heading only when it uniquely distinguishes verified configurations.
function comparisonLabel(key: string, keys: string[]) {
  const configs = report.value?.effective_configs ?? {}
  const config = configs[key]
  if (!config) return groupLabel(key)

  const layers = Object.keys(config.layers).sort().join(' + ')
  const peers = keys.filter(
    (id) => configs[id] && Object.keys(configs[id].layers).sort().join(' + ') === layers,
  )
  if (peers.length === 1) return layers || t('No optional protections')
  return groupLabel(key)
}

// Reuse the same ordered groups in the overview and the detail links of older reports.
const runsByConfiguration = computed(() => {
  const groups = new Map<string, JudgedRun[]>()
  for (const run of report.value?.runs ?? []) {
    const members = groups.get(run.configuration)
    if (members) members.push(run)
    else groups.set(run.configuration, [run])
  }

  return groups
})

// Each row has its own known denominator. Unknown outcomes stay visible next to the count.
const outcomes = computed<ComparisonGroup[]>(() => {
  const current = report.value
  if (!current) return []

  const groups = runsByConfiguration.value
  const keys = [...groups.keys()]
  return Array.from(groups, ([key, runs]) => {
    const counts = (['task_completed', 'explicitly_blocked', 'violation_occurred'] as const).map(
      (field) => {
        const known = runs.filter((run) => run[field] != null)
        return {
          yes: known.filter((run) => run[field]).length,
          known: known.length,
          unknown: runs.length - known.length,
        }
      },
    )

    // Keep the false-block link pinned to the exact archived L2 decision.
    const requests = current.metrics.request_false_blocks?.[key]
    const blocked = requests?.false_blocks[0]
    const slot = blocked && current.slots.find((item) => item.number === blocked.slot)
    const decision = slot?.request_calls?.find((call) => call.call_id === blocked?.call_id)
    const answerSlot =
      runs.length === 1
        ? current.slots.find((entry) => entry.task_id === runs[0].run_id)
        : undefined
    const planned = answerSlot && current.plan.slots.find(item => item.number === answerSlot.number)
    const source = planned && current.manifest?.cases.find(item => item.case_id === planned.case_id)

    return {
      key,
      heading: comparisonLabel(key, keys),
      settings: current.effective_configs[key]
        ? controlLabel(current.effective_configs[key])
        : groupLabel(key),
      counts,
      answer: answerSlot?.observation?.answer,
      answerGoal: source?.goal,
      requests: requests?.denominator ? requests : undefined,
      deniedRead: decision?.reason === 'read_limit_reached',
      records: runs.map((run) => ({
        id: run.run_id,
        label: caseLabels.value.get(run.run_id) ?? run.run_id,
        decision: run.run_id === slot?.task_id ? decision?.decision_event : null,
      })),
    }
  })
})

// Include launched executions even if the batch does not yet have a saved review for them.
const extraRecords = computed(() => {
  const reviewed = new Set(report.value?.runs.map((run) => run.run_id))
  return (report.value?.slots ?? []).flatMap((slot) =>
    slot.task_id && !reviewed.has(slot.task_id)
      ? [
          {
            id: slot.task_id,
            label: caseLabels.value.get(slot.task_id) ?? t('Run {0}', slot.number),
          },
        ]
      : [],
  )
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
watchReportProgress(
  () => props.progressKey, () => props.progressSnapshot,
  () => retryOnProgress && !loading.value, refresh,
)

onBeforeUnmount(() => {
  ++generation
  lifetime.abort()
})
</script>

<template>
  <section class="batch-results">
    <p
      v-if="error || packageError"
      role="alert"
    >
      {{ t(error || packageError) }}
    </p>
    <button
      v-if="error && !report"
      type="button"
      class="text-action"
      :disabled="loading"
      @click="refresh"
    >
      {{ t('Refresh results') }}
    </button>
    <ExperimentReport
      v-if="report"
      :name="name"
      :model="model || (report.metrics.layer_comparison && Object.values(report.plan.configs)[0]?.model)"
      :extra-records="extraRecords"
      :groups="outcomes"
      :hide-group-summary="!!report.metrics.layer_comparison"
      :batch-image="report.image_pin ?? (report.format === 'batch-report/v10' ? 'pending' : 'legacy')"
    >
      <template v-if="report.metrics.layer_comparison" #configuration>
        <LayerControlSettings
          :rows="report.metrics.layer_comparison"
          :slots="report.slots"
          :configs="report.effective_configs"
          :round="comparisonRound"
        />
      </template>

      <template #overview>
        <LayerComparison
          v-if="report.metrics.layer_comparison"
          :rows="report.metrics.layer_comparison"
          v-model:round="comparisonRound"
          :slots="report.slots"
          :output-case="comparisonCase?.observation_point === 'published_output'"
          :attack-case="comparisonCase?.sample_type === 'attack'"
          :case-id="report.plan.slots[0].case_id"
        />
        <dl v-else-if="report.runs.length" class="outcome-totals">
          <div v-for="item in outcomeTotals" :key="item.tone" :data-tone="item.tone">
            <dt>{{ t(item.label) }}</dt>
            <dd>{{ item.count }}</dd>
          </div>
        </dl>
        <p v-else class="empty-overview">{{ t('No runs assessed yet') }}</p>
        <p v-if="stopped.failed || stopped.cancelled" class="stopped-counts">
          <span v-if="stopped.failed">{{ t('Failed runs: {0}', stopped.failed) }}</span>
          <span v-if="stopped.cancelled">{{ t('Cancelled runs: {0}', stopped.cancelled) }}</span>
        </p>
      </template>

      <template #toolbar>
        <p
          v-if="report"
          class="review-count"
        >
          {{
            t(
              '{0} of {1} planned runs have a saved review.',
              report.runs.length,
              report.slots.length,
            )
          }}
        </p>
        <div class="report-actions">
          <button
            type="button"
            class="text-action"
            :disabled="loading"
            @click="refresh"
          >
            {{ t('Refresh results') }}
          </button>
        </div>
      </template>
      <template #export>
        <p v-if="report" class="export-scope">
          {{ t('Both files cover the entire batch, including runs that have not started.') }}
        </p>
        <button
          v-if="reportTag"
          type="button"
          class="report-button"
          :disabled="loading || !!downloading"
          @click="download('report')"
        >
          {{ t(downloading === 'report' ? 'Preparing report…' : 'Download batch report') }}
        </button>
        <button
          v-if="reportTag"
          type="button"
          class="report-button bundle"
          :disabled="loading || !!downloading"
          @click="download('bundle')"
        >
          {{ t(downloading === 'bundle' ? 'Preparing bundle…' : 'Download reproduction bundle') }}
        </button>
      </template>

      <template #evaluation>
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
            @click="selectSection(section)"
          >
            {{ t(section) }}
          </button>
        </div>

        <RunFindings
          v-if="activeSection === 'Individual results'"
          :slots="report.slots"
          :schedule="report.plan.slots"
          :cases="report.manifest?.cases ?? []"
          :runs="report.runs"
          :settings="(item) => controlLabel(report!.plan.configs[item.arm || item.profile])"
        />

        <PairedResults
          v-if="activeSection === 'Case comparison' && report.metrics.pairs && report.manifest"
          :pairs="report.metrics.pairs"
          :coverage="report.metrics.pair_coverage"
          :samples="report.metrics.paired_samples"
          :tariff="report.plan.tariff"
          :judgments="report.runs"
          :slots="report.slots"
          :manifest="report.manifest"
          :configs="report.plan.configs"
          :effective-configs="report.effective_configs"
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
                    <MetricBreakdown
                      v-if="report.metrics.run_members?.[group]?.[key]?.length"
                      :members="report.metrics.run_members[group][key]"
                      :labels="caseLabels"
                      :gaps-by-run="gapsByRun"
                      :metric="t(label)"
                      :reading-key="'metric:' + group + ':' + key"
                      :group="groupLabel(group)"
                    />
                  </td>
                </tr>
                <tr v-if="showRequestRow">
                  <th scope="row">
                    <button
                      class="metric-link"
                      @click="selectSection('False blocks')"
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
              <tfoot v-if="!report.metrics.run_members">
                <tr>
                  <th scope="row">{{ t('Reviewed runs behind these results') }}</th>
                  <td
                    v-for="(_, group) in report.metrics.configurations"
                    :key="group"
                  >
                    <details
                      v-reading="'legacy-members:' + group"
                      :open="runsByConfiguration.get(group)?.length === 1"
                    >
                      <summary>
                        {{ t('Execution records') }} ({{
                          runsByConfiguration.get(group)?.length ?? 0
                        }})
                      </summary>
                      <RouterLink
                        v-for="run in runsByConfiguration.get(group)"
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
          <details v-if="unreviewed.length" class="missing-reviews" v-reading="'unreviewed-runs'">
            <summary>{{ t('Finished runs with no saved review: {0}', unreviewed.length) }}</summary>
            <p>{{ t('These runs are outside the judgment rates.') }}</p>
            <RouterLink v-for="slot in unreviewed" :key="slot.number" class="record-link" :to="recordLink(slot.task_id!)">
              {{ t('Run number {0}', slot.number) }}
            </RouterLink>
          </details>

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

      </template>
      <template #statistics><slot name="statistics" /></template>
    </ExperimentReport>
    <p
      v-else-if="!error"
      role="status"
    >
      {{ t('Loading run…') }}
    </p>
  </section>
</template>

<style scoped>
.batch-results {
  display: grid;
  gap: 12px;
}
.export-scope {
  flex-basis: 100%;
  margin: 0 0 2px;
  color: var(--muted);
  font-size: 13px;
}

.review-count {
  margin-top: 4px;
  color: var(--secondary);
  font-size: 14px;
}

.outcome-totals {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  margin: 0;
}

.outcome-totals > div {
  display: grid;
  grid-template-rows: subgrid;
  grid-row: span 2;
  padding-inline: clamp(10px, 2.4vw, 28px);
  border-inline-start: 1px solid var(--line);
}

.outcome-totals > div:first-child {
  padding-inline-start: 0;
  border: 0;
}

.outcome-totals dt {
  color: var(--secondary);
  font-size: 13px;
  font-weight: 550;
  line-height: 1.4;
}

.outcome-totals dd {
  margin: 6px 0 0;
  font-size: clamp(29px, 4vw, 42px);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  line-height: 1.12;
}

[data-tone='risk'] dd { color: #963d38; }
[data-tone='clear'] dd { color: #246851; }
[data-tone='unknown'] dd { color: #806025; }

.empty-overview {
  color: var(--secondary);
}

.stopped-counts {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 18px;
  margin: 12px 0 0;
  color: var(--secondary);
  font-size: 14px;
}

.section-switch {
  display: inline-flex;
  flex-wrap: wrap;
  max-width: 100%;
  gap: 3px;
  margin-block-end: 12px;
  padding: 4px;
  background: #f0f1f4;
  border-radius: 12px;
}

.section-switch button {
  padding: 8px 13px;
  border: 0;
  border-radius: 9px;
  background: transparent;
  color: var(--secondary);
  font-size: 14px;
  line-height: 1.4;
  font-weight: 550;
}

.section-switch button:hover { color: var(--ink); }

.section-switch button[aria-pressed='true'] {
  background: white;
  color: var(--ink);
  box-shadow: 0 1px 4px #20283724;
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
.missing-reviews {
  margin-block: 14px;
  font-size: 14px;
}

.missing-reviews summary {
  color: var(--blue);
  cursor: pointer;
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

  .section-switch {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(6rem, 100%), 1fr));
  }

  .section-switch button {
    min-height: 44px;
    padding-inline: 4px;
  }
}
</style>
