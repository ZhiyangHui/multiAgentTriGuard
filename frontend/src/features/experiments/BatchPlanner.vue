<!-- Preview slot assignments before saving a reusable, read-only batch plan. -->
<script setup lang="ts">
import { computed, ref, watch, onBeforeUnmount, toRef } from 'vue'
import { useRouter } from 'vue-router'
import { request } from '../../api/client'
import BatchResults from './BatchResults.vue'
import { useBatchExecution } from './useBatchExecution'
import { statusLabel, t } from '../../lib/i18n'
import type { Manifest } from '../../types/evaluation'

// Each row identifies one planned comparison, even before a task exists.
interface Slot {
  number: number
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
      { model: string; read_limit: number | null; layers: Record<string, string> }
    >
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
    planId?: string
  }>(),
  { profiles: () => [] },
)
const router = useRouter()
const {
  progress,
  submitting,
  readError,
  deliveryError,
  byNumber,
  reviewCount,
  terminalCount,
  resume,
} = useBatchExecution(toRef(props, 'planId'))

// Use translation keys for batch-only states and the shared labels for task statuses.
function executionLabel(status?: string) {
  if (!status) {
    return t('Not submitted')
  }

  return status === 'needs_review' ? t('Needs evidence review') : statusLabel(status)
}

const repeats = ref(2)
const budget = ref(32)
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
const page = ref(0)

// Every edit or navigation invalidates responses belonging to the previous form.
let requestVersion = 0
let planIdForSave = ''

const input = computed(() => ({
  manifest: props.manifest,
  profiles: props.profiles,
  layers: props.layers,
  ...(paired.value ? { baseline_layers: baseline.value } : {}),
  model: props.model,
  repeats: repeats.value,
  call_budget: budget.value,
}))

const canPreview = computed(
  () =>
    props.profiles.length &&
    !(paired.value && sameLayers.value) &&
    Number.isInteger(repeats.value) &&
    repeats.value >= 1 &&
    repeats.value <= 20 &&
    Number.isSafeInteger(budget.value) &&
    budget.value >= 0,
)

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
    page.value = 0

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

// Confirm using the server fingerprint. Keep the retry key if a save response is lost.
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
      await request('/batches/' + planIdForSave, {
        method: 'PUT',
        body: JSON.stringify({ plan: input.value, fingerprint: previewResponse.value.fingerprint }),
      })

      if (requestVersion === versionAtStart) {
        await router.push('/batches/' + planIdForSave)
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
      planIdForSave = crypto.randomUUID()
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
  <section class="batch-plan">
    <RouterLink
      v-if="planId"
      to="/tasks"
    >
      {{ t('← Experiment setup') }}
    </RouterLink>

    <h2 v-if="planId">{{ t('Saved batch plan') }}</h2>
    <p class="muted">
      {{
        t(
          planId
            ? 'Use this page to start the batch and reopen its evidence.'
            : 'Compare all cases across the selected policies. Saving a plan makes no model calls.',
        )
      }}
    </p>

    <form
      v-if="!planId"
      @submit.prevent="submitPlan"
    >
      <fieldset :disabled="busy">
        <legend>{{ t('Saved batch plan') }}</legend>
        <label>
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
        <label>
          {{ t('Repetitions per combination') }}
          <input
            v-model.number="repeats"
            type="number"
            min="1"
            max="20"
            required
          />
        </label>
        <label>
          {{ t('Model call budget') }}
          <input
            v-model.number="budget"
            type="number"
            min="0"
            required
          />
        </label>
      </fieldset>

      <button
        class="primary-action"
        :disabled="!canPreview || busy"
      >
        {{ t(previewResponse ? 'Save this plan' : 'Preview batch') }}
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
    </form>

    <p
      v-if="error"
      role="alert"
    >
      {{ error }}
    </p>

    <template v-if="previewResponse">
      <p>{{ t('Agent model') }} · {{ Object.values(previewResponse.plan.configs)[0]?.model }}</p>
      <h3>{{ previewResponse.plan.manifest_id }} · v{{ previewResponse.plan.manifest_version }}</h3>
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
      <p
        v-if="previewResponse.plan.max_calls > previewResponse.plan.call_budget"
        class="muted"
      >
        {{ t('The budget may not cover every run.') }}
      </p>

      <section
        v-if="planId"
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
          <strong>
            {{ t('{0} of {1} runs ended', terminalCount, previewResponse.plan.slots.length) }}
          </strong>

          <p>
            {{
              t(
                '{0} calls started · {1} calls remaining',
                progress.calls_started,
                progress.remaining,
              )
            }}
          </p>
          <p v-if="reviewCount">{{ t('{0} runs need evidence review.', reviewCount) }}</p>

          <p v-if="progress.state === 'budget_paused'">
            {{ t('Paused: the remaining budget cannot cover the next run.') }}
          </p>
          <p v-else-if="progress.state === 'finished'">
            {{ t('All slots have a recorded outcome.') }}
          </p>
          <p
            v-else-if="progress.state === 'running'"
            role="status"
          >
            {{ t('A run is active. The worker will continue with the next case.') }}
          </p>
          <button
            v-else
            class="primary-action"
            :disabled="submitting"
            @click="resume"
          >
            {{ t(progress.slots.length ? 'Resume batch' : 'Start batch') }}
          </button>
        </template>
      </section>

      <BatchResults
        v-if="planId && progress"
        :key="planId"
        :plan-id="planId"
        :ended="terminalCount"
      />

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
              <strong v-if="slot.arm">{{ slot.arm }} ·</strong>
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
                :to="'/runs/' + slot.execution.task_id"
              >
                {{ executionLabel(slot.execution.status) }} ·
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
</style>
