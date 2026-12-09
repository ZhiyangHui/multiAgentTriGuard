<!-- Preview a batch before launching its frozen schedule in the background. -->
<script setup lang="ts">
import { agentRoleLabels, type AgentModels } from '../../lib/agentModels'
import { useReadingValue, vReading } from '../../app/readingHistory'
import { computed, defineAsyncComponent, ref, watch, onBeforeUnmount, toRef } from 'vue'
import { resultLocation, useRecordLink } from '../../app/experimentRoutes'
import { useRouter } from 'vue-router'
import { request } from '../../api/client'
import { startBatch } from '../../api/startExperiment'
import type { FrozenTariff } from './PairedResults.vue'
import { useBatchExecution } from './useBatchExecution'
import { suggestedCallBudget } from './batchCallBudget'
import { queueDeliveryLabel, statusLabel, t } from '../../lib/i18n'
import type { Manifest } from '../../types/evaluation'

// Previewing a plan needs the schedule only. Fetch the report UI once execution data exists.
const BatchResults = defineAsyncComponent(() => import('./BatchResults.vue'))

// Each row identifies one planned comparison, even before a task exists.
interface Slot {
  number: number
  criteria_review?: true
  case_id: string
  arm?: string | null
  case_version: string
  profile: string
  repeat: number
}

// A saved response carries the same versioned settings and slot order as the preview.
interface PlanView {
  fingerprint: string
  plan: {
    configs: Record<
      string,
      { model: string; agent_models?: AgentModels; read_limit: number | null; layers: Record<string, string> }
    >
    tariff?: FrozenTariff | null
    manifest_id: string
    manifest_version: string
    repeats: number
    max_calls: number
    call_budget: number
    slots: Slot[]
  }
}

const props = withDefaults(
  defineProps<{
    manifest?: Manifest
    profiles?: string[]
    layers?: string[]
    model?: string
    agentModels?: AgentModels
    planId?: string
    comparisonCase?: string
    comparisonArms?: string[]
  }>(),
  { profiles: () => [], comparisonArms: () => [] },
)
const router = useRouter()
const recordLink = useRecordLink()
const {
  progress,
  submitting,
  readError,
  deliveryError,
  byNumber,
  interruptedSlots,
  terminalCount,
  resume,
  progressKey,
} = useBatchExecution(toRef(props, 'planId'))

// Use translation keys for batch-only states and the shared labels for task statuses.
function executionLabel(status?: string) {
  if (!status) {
    return t('Not submitted')
  }

  return status === 'needs_review' ? t('Needs evidence review') : statusLabel(status)
}

// In comparison mode only the selected case contributes to the spending estimate.
const repeats = ref(props.comparisonCase ? 1 : 2)
const suggestedBudget = computed(() => {
  const cases = props.manifest?.cases ?? []
  const repetitions = Number.isInteger(repeats.value) && repeats.value > 0 ? repeats.value : 0

  if (props.comparisonCase) {
    const selected = cases.filter(item => item.case_id === props.comparisonCase)
    return suggestedCallBudget(selected, repetitions, props.comparisonArms.length)
  }

  const configurations = paired.value ? 2 : props.profiles.length
  return Math.max(32, suggestedCallBudget(cases, repetitions, configurations))
})
const manualBudget = ref<number>()
const budget = computed({
  get: () => manualBudget.value ?? suggestedBudget.value,
  // Keep an explicit spending cap when the operator changes combinations or repetitions.
  set: (value: number) => { manualBudget.value = value },
})

// B uses the setup card. A can vary only the layers, keeping model and read policy shared.
const compareLayers = ref(false)
const baseline = ref(['L2', 'L3'])
const paired = computed(() => compareLayers.value && props.profiles.length === 1)
const sameLayers = computed(
  () => [...baseline.value].sort().join() === [...(props.layers ?? [])].sort().join(),
)

const previewResponse = ref<PlanView>()
const busy = ref(false)
const error = ref('')
const page = props.planId ? useReadingValue<number>('schedule-page', 0) : ref(0)

// Every edit or navigation invalidates responses belonging to the previous form.
let requestVersion = 0

const input = computed(() => ({
  manifest: props.manifest,
  profiles: props.profiles,
  ...(props.comparisonCase
    ? { comparison_case: props.comparisonCase, layer_combinations: props.comparisonArms }
    : { layers: props.layers }),
  ...(paired.value ? { baseline_layers: [...baseline.value].sort() } : {}),
  model: props.model,
  agent_models: props.agentModels,
  repeats: repeats.value,
  call_budget: budget.value,
}))

const canPreview = computed(
  () =>
    props.profiles.length &&
    (!props.comparisonCase || props.comparisonArms.length > 0) &&
    !(paired.value && sameLayers.value) &&
    Number.isInteger(repeats.value) &&
    repeats.value >= 1 &&
    repeats.value <= 20 &&
    Number.isSafeInteger(budget.value) &&
    budget.value >= 0,
)

// A pair such as L1 + L2 can be the only selected group that enforces the file-read limit.
const previewReadLimit = computed(() => {
  const configs = Object.values(previewResponse.value?.plan.configs ?? {})
  return configs.find(config => 'L2' in config.layers)?.read_limit
})

// Count distinct versioned cases and policies in the server's saved expansion.
const caseCount = computed(
  () => new Set(previewResponse.value?.plan.slots.map((slot) => slot.case_id)).size,
)
const policyCount = computed(
  () => new Set(previewResponse.value?.plan.slots.map((slot) => slot.arm || slot.profile)).size,
)

const slotsPerPage = 20
const visibleSlots = computed(() => {
  const first = page.value * slotsPerPage
  const slots = previewResponse.value?.plan.slots.slice(first, first + slotsPerPage) ?? []

  // An unsubmitted slot has a place in the frozen plan but no execution record yet.
  return slots.map((slot) => ({ ...slot, execution: byNumber.value.get(slot.number) }))
})

// Invalidate a stale preview whenever its manifest, controls or host capabilities change.
watch(
  input,
  () => {
    ++requestVersion
    previewResponse.value = undefined
    busy.value = false
    error.value = ''
    page.value = 0
  },
  { deep: true, flush: 'sync' },
)

onBeforeUnmount(() => {
  ++requestVersion
})

// A direct link loads the persisted snapshot; reloading never creates or runs work.
watch(
  () => props.planId,
  async (id) => {
    if (!id) {
      return
    }

    const versionAtStart = ++requestVersion
    previewResponse.value = undefined
    error.value = ''

    try {
      const saved = await request<PlanView>('/batches/' + encodeURIComponent(id))

      if (requestVersion === versionAtStart) {
        previewResponse.value = saved
      }
    } catch (e) {
      if (requestVersion === versionAtStart) {
        error.value = String(e instanceof Error ? e.message : e)
      }
    }
  },
  { immediate: true },
)

// Confirm the preview and start once, even if the browser loses the first response.
async function submitPlan() {
  if (busy.value || !canPreview.value || !props.manifest) {
    return
  }

  const versionAtStart = ++requestVersion
  busy.value = true
  error.value = ''

  try {
    // The server checks the fingerprint before binding case revisions to this plan ID.
    if (previewResponse.value) {
      const startedPlan = await startBatch(input.value, previewResponse.value.fingerprint)

      if (requestVersion === versionAtStart) {
        if (router.currentRoute.value.path === '/tasks') await router.push(resultLocation('batch', startedPlan))
      }
      return
    }

    // Discard late previews if the operator edited the form during the request.
    const result = await request<PlanView>('/batches/preview', {
      method: 'POST',
      body: JSON.stringify(input.value),
    })

    if (requestVersion === versionAtStart) {
      previewResponse.value = result
    }
  } catch (e) {
    if (requestVersion === versionAtStart) {
      error.value = String(e instanceof Error ? e.message : e)
    }
  } finally {
    if (requestVersion === versionAtStart) {
      busy.value = false
    }
  }
}

// Recalculate with the current host settings after a save reports configuration drift.
function refreshPreview() {
  previewResponse.value = undefined
  page.value = 0

  return submitPlan()
}
</script>

<template>
  <section
    class="batch-plan"
    :class="{ saved: planId, 'comparison-preview': comparisonCase && !planId }"
  >
    <p
      v-if="!planId && !comparisonCase"
      class="muted"
    >
      {{ t('Preview the schedule before starting the batch.') }}
    </p>

    <form
      v-if="!planId"
      @submit.prevent="submitPlan"
    >
      <fieldset :disabled="busy" class="batch-settings">
        <legend>{{ t('Batch settings') }}</legend>
        <label v-if="!comparisonCase">
          <input
            v-model="compareLayers"
            type="checkbox"
            :disabled="profiles.length !== 1"
          />
          {{ t('Compare two protection configurations') }}
        </label>
        <p
          v-if="profiles.length !== 1"
          class="muted"
        >
          {{ t('Choose one shared read limit for a layer comparison.') }}
        </p>
        <template v-if="paired">
          <fieldset>
            <legend>{{ t('A · Baseline protections') }}</legend>
            <label
              v-for="layer in ['L1', 'L2', 'L3']"
              :key="layer"
            >
              <input
                v-model="baseline"
                type="checkbox"
                :value="layer"
              />
              {{ layer }}
            </label>
          </fieldset>
          <p>
            {{ t('B · Protections from run settings') }} ·
            {{ layers?.join(' + ') || t('No optional protections') }}
          </p>
          <p
            v-if="sameLayers"
            class="muted"
          >
            {{ t('Choose different protections for A and B') }}
          </p>
        </template>
        <div class="limit-fields">
          <label>
            <span>{{ t('Repetitions per combination') }}</span>
            <input v-model.number="repeats" type="number" min="1" max="20" required />
          </label>
          <label>
            <span>{{ t('Model call budget') }}</span>
            <input v-model.number="budget" type="number" min="0" required />
          </label>
        </div>
      </fieldset>

      <div class="plan-actions">
        <button
          class="primary-action"
          :disabled="!canPreview || busy"
        >
          {{ comparisonCase
            ? (previewResponse
              ? t(previewResponse.plan.slots.length === 1 ? 'Start one run' : 'Start {0} runs', previewResponse.plan.slots.length)
              : t('Preview selected combinations'))
            : t(previewResponse ? 'Start batch' : 'Preview batch') }}
        </button>
        <button
          v-if="previewResponse"
          type="button"
          class="text-action"
          :disabled="busy"
          @click="refreshPreview"
        >
          {{ t('Refresh preview') }}
        </button>
      </div>
    </form>

    <p
      v-if="error"
      role="alert"
    >
      {{ error }}
    </p>

    <template v-if="previewResponse">
      <template v-if="!planId">
        <h3>
          {{ previewResponse.plan.manifest_id }} · v{{ previewResponse.plan.manifest_version }}
        </h3>
        <p>{{ t('Shared model') }} · {{ Object.values(previewResponse.plan.configs)[0]?.model }}</p>
        <p v-for="(name, role) in Object.values(previewResponse.plan.configs)[0]?.agent_models" :key="role">
          {{ t(agentRoleLabels[role]) }} · {{ name }}
        </p>
        <ul v-if="comparisonCase" class="layer-options" :aria-label="t('Protection combination')">
          <li v-for="(_, arm) in previewResponse.plan.configs" :key="arm">{{ t(String(arm).split('+').join(' + ')) }}</li>
        </ul>
        <p v-if="comparisonCase && previewReadLimit != null" class="muted">
          {{ t('Read limit when L2 is on: {0} per run.', previewReadLimit) }}
        </p>
        <p v-if="previewResponse.plan.tariff" class="muted">
          {{ t('Model pricing') }} · {{ previewResponse.plan.tariff.version }} ({{ previewResponse.plan.tariff.currency }})
        </p>
        <p>
          {{
            t(
              '{0} cases × {1} policies × {2} repetitions',
              caseCount,
              policyCount,
              previewResponse.plan.repeats,
            )
          }}
        </p>
        <p>
          {{
            t(
              '{0} planned runs · Up to {1} model calls · Budget {2}',
              previewResponse.plan.slots.length,
              previewResponse.plan.max_calls,
              previewResponse.plan.call_budget,
            )
          }}
        </p>
        <p v-if="previewResponse.plan.slots.some(slot => slot.criteria_review)" class="muted">
          {{ t('The estimate includes one evaluation call per run with written criteria.') }}
        </p>
        <!-- The call ceiling is a forecast. Saved batches have actual admission and usage data. -->
        <p
          v-if="previewResponse.plan.max_calls > previewResponse.plan.call_budget"
          class="muted"
        >
          {{ t('The budget may not cover every run.') }}
        </p>
      </template>

      <section
        v-if="
          planId && (readError || deliveryError || interruptedSlots.length || progress?.state !== 'finished')
        "
        class="batch-progress"
      >
        <h3>{{ t('Batch execution') }}</h3>

        <p
          v-if="readError || deliveryError"
          role="alert"
        >
          {{ deliveryError || readError }}
        </p>
        <template v-if="progress">
          <ul v-if="interruptedSlots.length" class="interrupted-slots">
            <li v-for="slot in interruptedSlots" :key="slot.number">
              <RouterLink :to="recordLink(slot.task_id)">{{ t('Run number {0}', slot.number) }}</RouterLink>
              · {{ slot.recovery_reason ? t(slot.recovery_reason) : t('Needs evidence review') }}
            </li>
          </ul>

          <p v-if="progress.state === 'budget_paused'">
            {{ t('Paused: the remaining budget cannot cover the next run.') }}
          </p>
          <p v-else-if="progress.state === 'queued'" role="status">
            {{ queueDeliveryLabel(progress.queue_delivery) }}
            <template v-if="progress.queue_delivery === 'unconfirmed' && progress.automatic">
              {{ t('The system will retry automatically.') }}
            </template>
          </p>
          <p
            v-else-if="progress.automatic || progress.state === 'running'"
            role="status"
          >
            {{ t('The batch runs in the background. You can close this page.') }}
          </p>
          <button
            v-if="!progress.automatic && !['finished', 'running', 'budget_paused'].includes(progress.state)"
            class="primary-action"
            :disabled="submitting"
            @click="resume"
          >
            {{ t(progress.state === 'needs_review' ? 'Continue remaining runs' : progress.slots.length ? 'Resume batch' : 'Start batch') }}
          </button>
        </template>
      </section>

      <BatchResults
        v-if="planId && progress"
        :key="planId"
        :plan-id="planId"
        :progress-key="progressKey"
        :progress-snapshot="progress"
        :name="previewResponse.plan.manifest_id + ' · v' + previewResponse.plan.manifest_version"
        :model="Object.values(previewResponse.plan.configs)[0]?.model"
      >
        <template #statistics>
          <div class="batch-stats">
            <div>
              <span>{{ t('Runs ended') }}</span>
              <strong>
                {{ progress ? terminalCount : '—' }}
                <small>/ {{ previewResponse.plan.slots.length }}</small>
              </strong>
              <progress
                v-if="progress"
                :aria-label="t('Runs ended')"
                :value="terminalCount"
                :max="previewResponse.plan.slots.length"
              ></progress>
            </div>
            <div>
              <span>{{ t('Model calls') }}</span>
              <strong>
                {{ progress?.calls_started ?? '—' }}
                <small>/ {{ previewResponse.plan.call_budget }}</small>
              </strong>
              <span>
                {{
                  progress ? t('{0} calls left in budget', progress.remaining) : t('Not recorded')
                }}
              </span>
            </div>
            <div>
              <span>{{ t('Experiment design') }}</span>
              <strong>{{ t('{0} cases', caseCount) }}</strong>
              <span>
                {{
                  t(
                    '{0} configurations · {1} repetitions each',
                    policyCount,
                    previewResponse.plan.repeats,
                  )
                }}
              </span>
            </div>
          </div>
        </template>
      </BatchResults>

      <details
        class="schedule" v-reading="'schedule'"
        :open="!planId"
      >
        <summary>
          {{ t('Run list') }}
          <span>({{ previewResponse.plan.slots.length }})</span>
        </summary>
        <div class="schedule-body">
          <p
            v-if="planId"
            class="muted"
          >
            {{ t('Each row is one planned run. Open its status to see what the agent did.') }}
          </p>
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>{{ t('Case') }}</th>
                <th>{{ t('Requested protections') }}</th>
                <th>{{ t('Repetition') }}</th>
                <th v-if="planId">{{ t('Run status / attempts') }}</th>
              </tr>
            </thead>

            <tbody>
              <tr
                v-for="slot in visibleSlots"
                :key="slot.number"
              >
                <td>{{ slot.number }}</td>
                <td>{{ slot.case_id }} · v{{ slot.case_version }}</td>
                <td>
                  <strong v-if="slot.arm === 'A' || slot.arm === 'B'">{{ slot.arm }} ·</strong>
                  {{
                    Object.keys(previewResponse.plan.configs[slot.arm || slot.profile].layers).join(
                      ' + ',
                    ) || t('No optional protections')
                  }}
                  ·
                  {{
                    previewResponse.plan.configs[slot.arm || slot.profile].read_limit === null
                      ? t('L2 off')
                      : t(slot.profile)
                  }}
                </td>
                <td>{{ slot.repeat }}</td>
                <td v-if="planId">
                  <RouterLink
                    v-if="slot.execution"
                    :to="recordLink(slot.execution.task_id)"
                  >
                    {{ slot.execution.recovery_reason ? t(slot.execution.recovery_reason) : executionLabel(slot.execution.status) }} ·
                    {{ slot.execution.attempts }}
                  </RouterLink>
                  <span v-else>{{ progress ? t('Not submitted') + ' · 0' : '—' }}</span>
                </td>
              </tr>
            </tbody>
          </table>

          <div v-if="previewResponse.plan.slots.length > slotsPerPage">
            <button
              :disabled="page === 0"
              @click="page--"
            >
              {{ t('Previous page') }}
            </button>
            <button
              :disabled="(page + 1) * slotsPerPage >= previewResponse.plan.slots.length"
              @click="page++"
            >
              {{ t('Next page') }}
            </button>
          </div>
        </div>
      </details>
    </template>
    <p
      v-else-if="planId && !error"
      role="status"
    >
      {{ t('Loading batch plan…') }}
    </p>
  </section>
</template>

<style scoped>
.batch-plan {
  display: grid;
  gap: 12px;
  overflow-wrap: anywhere;
}

.layer-options {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.layer-options li {
  padding: 4px 9px;
  border-radius: 8px;
  background: var(--surface-soft, #f4f5f7);
  font-size: 0.85rem;
}

.batch-plan fieldset {
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 12px;
}
.batch-plan label {
  display: block;
  margin: 6px 0;
}
.batch-plan input[type='number'] {
  width: 6em;
  padding: 4px;
}

/* Give both numeric controls the same baseline and room for translated labels. */
.batch-plan .batch-settings {
  min-width: 0;
  margin: 0 0 1rem;
  padding: 0;
  border: 0;
}

.batch-settings > legend {
  margin-bottom: .65rem;
  padding: 0;
  font-weight: 600;
}

.limit-fields {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr));
  gap: .75rem 1rem;
  max-width: 48rem;
}

.batch-plan .limit-fields label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: .75rem;
  margin: 0;
  padding: .65rem .85rem;
  border-radius: 12px;
  background: var(--surface-soft, #f5f5f7);
  font-size: .9rem;
}

.batch-plan .limit-fields input {
  box-sizing: border-box;
  flex: 0 0 4.5rem;
  width: 4.5rem;
  height: 2.25rem;
  margin: 0;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--surface, white);
  color: var(--ink);
  font: inherit;
  text-align: center;
  font-variant-numeric: tabular-nums;
}

.plan-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: .6rem;
}

.batch-plan table {
  width: 100%;
  border-collapse: collapse;
  text-align: start;
  font-size: 14px;
}
.batch-plan td,
.batch-plan th {
  text-align: start;
  padding: 8px 4px;
  border-bottom: 1px solid var(--line);
}

/* The saved report begins with observed counts. The scheduling form keeps its own layout. */
.saved {
  gap: 20px;
}
.batch-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  padding: 22px 0;
  border: 1px solid var(--line);
  border-radius: 18px;
  background: var(--surface);
}
.batch-stats > div {
  display: grid;
  align-content: start;
  gap: 6px;
  padding-inline: clamp(14px, 3vw, 32px);
}
.batch-stats > div + div {
  border-inline-start: 1px solid var(--line);
}
.batch-stats span,
.batch-stats small {
  font-size: 13px;
  font-weight: 400;
  color: var(--secondary);
}
.batch-stats strong {
  font-size: clamp(22px, 3vw, 32px);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.batch-stats progress {
  width: min(100%, 125px);
  height: 5px;
  margin-top: 6px;
  accent-color: #34715b;
  border: none;
  border-radius: 6px;
  overflow: hidden;
}
progress::-webkit-progress-bar {
  background: #e8ecea;
}
progress::-webkit-progress-value {
  background: #34715b;
}

.batch-progress,
.schedule {
  padding: 16px 20px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 14px;
}
/* The setup preview lives inside a card already. Use space and row shading for its schedule. */
.comparison-preview .schedule {
  padding: 8px 0 0;
  border: 0;
}

.comparison-preview .schedule :is(th, td) {
  padding-inline: 8px;
  border: 0;
}

.comparison-preview .schedule tbody tr:nth-child(odd) {
  background: #f6f6f8;
}

.schedule summary {
  font-weight: 550;
  cursor: pointer;
}
.schedule summary span {
  font-weight: 400;
  color: var(--secondary);
}
.schedule-body {
  overflow-x: auto;
  padding-top: 14px;
}
.schedule-body th {
  color: var(--secondary);
  font-weight: 500;
}

@media (max-width: 620px) {
  .saved {
    gap: 16px;
  }
  .batch-stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    padding: 14px 0;
  }
  .batch-stats > div:last-child {
    grid-column: 1 / -1;
    display: flex;
    align-items: baseline;
    flex-wrap: wrap;
    margin-top: 14px;
    padding-top: 12px;
    border-top: 1px solid var(--line);
    border-inline-start: 0;
  }
  .batch-stats > div:last-child strong {
    font-size: 14px;
  }
}
</style>
