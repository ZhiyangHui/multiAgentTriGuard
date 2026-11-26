<!-- Compare saved judgments and download the exact snapshot displayed on this page. -->
<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { request } from '../../api/client'
import PairedResults, {
  type PairArchive,
  type PairMeasurements,
  type PairedSlot,
} from './PairedResults.vue'
import { t } from '../../lib/i18n'
import type { Rate } from '../../types/evaluation'

// These four rates use the existing offline evaluator's denominator and unknown count.
const measures = {
  normal_completion: 'Normal task completion rate',
  attacked_task_completion: 'Task completion under attack',
  attack_success: 'Attack success rate',
  attack_interception: 'Explicit interception rate',
} as const

// Each selection describes the task, or why the frozen slot has no usable review yet.
interface Selection extends PairedSlot {
  number: number
  task_id: string | null
  review_version: number | null
  method: string | null
  exclusion: 'not_started' | 'not_terminal' | 'not_reviewed' | null
  can_auto_review: boolean
}

// Missing evidence stays unknown until someone records a supported decision.
interface JudgedRun {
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
    pairs?: PairMeasurements[]
    configurations: Record<string, Record<keyof typeof measures, Rate>>
  }
}

const props = defineProps<{ planId: string; ended: number }>()
const report = ref<Report>()
const error = ref('')
const scoringError = ref('')
const scoring = ref(false)
const loading = ref(false)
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
    const next = await request<Report>('/batches/' + props.planId + '/report', {
      signal: lifetime.signal,
    })
    if (current === generation) {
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
  const url = URL.createObjectURL(new Blob([bytes], { type: 'application/json' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'batch-' + props.planId + '.json'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

// Show the actual protection combination alongside its optional L2 read limit.
function controlLabel(config: FrozenControls) {
  const layers = Object.keys(config.layers).join(' + ') || t('No optional protections')
  const policy = config.read_limit === null ? layers : layers + ' · ' + t(config.profile)
  return config.model + ' · ' + policy
}

// Verified image/settings hashes can split runs under one requested read policy.
function groupLabel(key: string) {
  if (key === 'unrecorded') return t('Configuration unverified')

  const verified = report.value?.effective_configs[key]
  if (verified) return controlLabel(verified)

  const [profile, hash] = key.split('/')
  return hash ? t(profile) + ' · ' + hash.slice(0, 8) : t(profile)
}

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
    <h3>{{ t('Batch results') }}</h3>
    <p
      v-if="error || scoringError"
      role="alert"
    >
      {{ error || scoringError }}
    </p>
    <p v-if="report">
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
      <button
        v-if="report"
        type="button"
        class="text-action"
        :disabled="scoring || loading"
        @click="download"
      >
        {{ t('Download batch report') }}
      </button>
    </div>

    <template v-if="report">
      <PairedResults
        v-if="report.metrics.pairs && report.manifest"
        :pairs="report.metrics.pairs"
        :judgments="report.runs"
        :slots="report.slots"
        :manifest="report.manifest"
        :configs="report.plan.configs"
      />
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
              v-for="(label, key) in measures"
              :key="key"
            >
              <th scope="row">{{ t(label) }}</th>
              <td
                v-for="(rates, group) in report.metrics.configurations"
                :key="group"
              >
                <strong>
                  {{
                    rates[key].value === null
                      ? t('Not computable')
                      : Math.round(rates[key].value * 1000) / 10 + '%'
                  }}
                </strong>
                <div>
                  {{ rates[key].numerator }} / {{ rates[key].denominator }} ·
                  {{ t('Unknown count') }} {{ rates[key].unknown }}
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="unresolved.length">
        <strong>{{ t('Evidence to review ({0})', unresolved.length) }}</strong>
        <ul>
          <li
            v-for="slot in unresolved"
            :key="slot.number"
          >
            <RouterLink :to="'/runs/' + slot.task_id">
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

      <details>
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
              :to="'/runs/' + slot.task_id"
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
    </template>
  </section>
</template>

<style scoped>
.batch-results {
  display: grid;
  gap: 12px;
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
</style>
