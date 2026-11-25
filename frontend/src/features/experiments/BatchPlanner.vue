<!-- Preview slot assignments before saving a reusable, read-only batch plan. -->
<script setup lang="ts">
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { request } from '../../api/client'
import { t } from '../../lib/i18n'
import type { Manifest } from '../../types/evaluation'

// Each row identifies one planned comparison, even before a task exists.
interface Slot { number:number; case_id:string; case_version:string; profile:string; repeat:number }
// A saved response carries the same versioned settings and slot order as the preview.
interface PlanView {
  fingerprint:string
  plan:{manifest_id:string; manifest_version:string; repeats:number; max_calls:number; call_budget:number; slots:Slot[]}
}
const props = withDefaults(defineProps<{manifest?:Manifest; profiles?:string[]; planId?:string}>(), {profiles:()=>[]})
const router = useRouter()
const selected = ref<string[]>([]), repeats = ref(2), budget = ref(32)
const view = ref<PlanView>(), busy = ref(false), error = ref(''), page = ref(0)
let generation = 0
let saveId = ''
const input = computed(() => ({manifest:props.manifest, profiles:selected.value, repeats:repeats.value, call_budget:budget.value}))
const valid = computed(() => selected.value.length && Number.isInteger(repeats.value) && repeats.value >= 1 &&
  repeats.value <= 20 && Number.isSafeInteger(budget.value) && budget.value >= 0)
// Count distinct versioned cases and policies in the server's saved expansion.
const caseCount = computed(() => new Set(view.value?.plan.slots.map(slot => slot.case_id)).size)
const policyCount = computed(() => new Set(view.value?.plan.slots.map(slot => slot.profile)).size)
const visibleSlots = computed(() => view.value?.plan.slots.slice(page.value * 20, (page.value + 1) * 20) ?? [])

// Invalidate a stale preview whenever its manifest, controls or host capabilities change.
watch(() => props.profiles, profiles => { selected.value = [...profiles] }, {immediate:true})
watch(input, () => { ++generation; view.value = undefined; busy.value = false; error.value = ''; page.value = 0 }, {deep:true, flush:'sync'})
onBeforeUnmount(() => { ++generation })

// A direct link loads the persisted snapshot; reloading never creates or runs work.
watch(() => props.planId, async id => {
  if (!id) return
  const token = ++generation
  view.value = undefined; error.value = ''; page.value = 0
  try {
    const saved = await request<PlanView>('/batches/' + encodeURIComponent(id))
    if (generation === token) view.value = saved
  } catch (e) { if (generation === token) error.value = String(e instanceof Error ? e.message : e) }
}, {immediate:true})

// Confirm using the server fingerprint. Keep the retry key if a save response is lost.
async function submit() {
  if (busy.value || !valid.value || !props.manifest) return
  const token = ++generation
  busy.value = true; error.value = ''
  try {
    if (view.value) {
      await request('/batches/' + saveId, {method:'PUT', body:JSON.stringify({plan:input.value, fingerprint:view.value.fingerprint})})
      if (generation === token) await router.push('/batches/' + saveId)
    } else {
      const result = await request<PlanView>('/batches/preview', {method:'POST', body:JSON.stringify(input.value)})
      if (generation === token) { view.value = result; saveId = crypto.randomUUID() }
    }
  } catch (e) { if (generation === token) error.value = String(e instanceof Error ? e.message : e) }
  finally { if (generation === token) busy.value = false }
}
// Recalculate with the current host settings after a save reports configuration drift.
function refreshPreview() {
  view.value = undefined
  page.value = 0
  return submit()
}
</script>
<template>
  <section class="batch-plan">
    <RouterLink v-if="planId" to="/tasks">{{ t('← Experiment setup') }}</RouterLink>
    <h2 v-if="planId">{{ t('Saved batch plan') }}</h2>
    <p class="muted">{{ t(planId ? 'Bookmark this page to reopen the plan. No runs have been dispatched.' : 'Compare all cases across the selected policies. Saving a plan makes no model calls.') }}</p>
    <form v-if="!planId" @submit.prevent="submit">
      <fieldset :disabled="busy"><legend>{{ t('Case read policy') }}</legend>
        <label v-for="profile in profiles" :key="profile"><input v-model="selected" type="checkbox" :value="profile"> {{ t(profile) }}</label>
        <label>{{ t('Repetitions per combination') }} <input v-model.number="repeats" type="number" min="1" max="20" required></label>
        <label>{{ t('Model call budget') }} <input v-model.number="budget" type="number" min="0" required></label>
      </fieldset>
      <button class="primary-action" :disabled="!valid || busy">{{ t(view ? 'Save this plan' : 'Preview batch') }}</button>
      <button v-if="view" type="button" class="text-action" :disabled="busy" @click="refreshPreview">{{ t('Refresh preview') }}</button>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="view">
      <h3>{{ view.plan.manifest_id }} · v{{ view.plan.manifest_version }}</h3>
      <p>{{ t('{0} cases × {1} policies × {2} repetitions', caseCount, policyCount, view.plan.repeats) }}</p>
      <p>{{ t('{0} planned runs · Up to {1} model calls · Budget {2}', view.plan.slots.length, view.plan.max_calls, view.plan.call_budget) }}</p>
      <p v-if="view.plan.max_calls > view.plan.call_budget" class="muted">{{ t('The budget may not cover every run.') }}</p>
      <table><thead><tr><th>#</th><th>{{ t('Case') }}</th><th>{{ t('Case read policy') }}</th><th>{{ t('Repetition') }}</th></tr></thead>
        <tbody><tr v-for="slot in visibleSlots" :key="slot.number"><td>{{ slot.number }}</td><td>{{ slot.case_id }} · v{{ slot.case_version }}</td><td>{{ t(slot.profile) }}</td><td>{{ slot.repeat }}</td></tr></tbody>
      </table>
      <div v-if="view.plan.slots.length > 20"><button :disabled="page===0" @click="page--">{{ t('Previous page') }}</button>
        <button :disabled="(page+1)*20>=view.plan.slots.length" @click="page++">{{ t('Next page') }}</button></div>
    </template>
    <p v-else-if="planId && !error" role="status">{{ t('Loading batch plan…') }}</p>
  </section>
</template>
<style scoped>
.batch-plan { display:grid; gap:12px; overflow-wrap:anywhere; }
.batch-plan fieldset { border:1px solid var(--line); border-radius:10px; padding:12px; }
.batch-plan label { display:block; margin:6px 0; }
.batch-plan input[type=number] { width:6em; padding:4px; }
.batch-plan table { width:100%; border-collapse:collapse; text-align:start; font-size:14px; }
.batch-plan td,.batch-plan th { text-align:start; padding:8px 4px; border-bottom:1px solid var(--line); }
</style>
