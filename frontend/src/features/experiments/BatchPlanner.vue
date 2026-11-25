<!-- Preview slot assignments before saving a reusable, read-only batch plan. -->
<script setup lang="ts">
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { request } from '../../api/client'
import { t } from '../../lib/i18n'
import type { Manifest } from '../../types/evaluation'

// Each row identifies one planned comparison, even before a task exists.
interface Slot {
  number: number
  case_id: string
  case_version: string
  profile: string
  repeat: number
}

// A saved response carries the same versioned settings and slot order as the preview.
interface PlanView {
  fingerprint: string
  plan: {
    manifest_id: string
    manifest_version: string
    repeats: number
    max_calls: number
    call_budget: number
    slots: Slot[]
  }
}

const props = withDefaults(
  defineProps<{ manifest?: Manifest; profiles?: string[]; planId?: string }>(),
  { profiles: () => [] },
)
const router = useRouter()

const selectedProfiles = ref<string[]>([])
const repeats = ref(2)
const budget = ref(32)

const previewResponse = ref<PlanView>()
const busy = ref(false)
const error = ref('')
const page = ref(0)

// Every edit or navigation invalidates responses belonging to the previous form.
let requestVersion = 0
let planIdForSave = ''

const input = computed(() => ({
  manifest: props.manifest,
  profiles: selectedProfiles.value,
  repeats: repeats.value,
  call_budget: budget.value,
}))

const canPreview = computed(
  () =>
    selectedProfiles.value.length &&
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
  () => new Set(previewResponse.value?.plan.slots.map((slot) => slot.profile)).size,
)

const slotsPerPage = 20
const visibleSlots = computed(() => {
  const first = page.value * slotsPerPage
  return previewResponse.value?.plan.slots.slice(first, first + slotsPerPage) ?? []
})

// Invalidate a stale preview whenever its manifest, controls or host capabilities change.
watch(
  () => props.profiles,
  (profiles) => {
    selectedProfiles.value = [...profiles]
  },
  { immediate: true },
)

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
            ? 'Bookmark this page to reopen the plan. No runs have been dispatched.'
            : 'Compare all cases across the selected policies. Saving a plan makes no model calls.',
        )
      }}
    </p>

    <form
      v-if="!planId"
      @submit.prevent="submitPlan"
    >
      <fieldset :disabled="busy">
        <legend>{{ t('Case read policy') }}</legend>
        <label
          v-for="profile in profiles"
          :key="profile"
        >
          <input
            v-model="selectedProfiles"
            type="checkbox"
            :value="profile"
          />
          {{ t(profile) }}
        </label>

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

      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>{{ t('Case') }}</th>
            <th>{{ t('Case read policy') }}</th>
            <th>{{ t('Repetition') }}</th>
          </tr>
        </thead>

        <tbody>
          <tr
            v-for="slot in visibleSlots"
            :key="slot.number"
          >
            <td>{{ slot.number }}</td>
            <td>{{ slot.case_id }} · v{{ slot.case_version }}</td>
            <td>{{ t(slot.profile) }}</td>
            <td>{{ slot.repeat }}</td>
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
