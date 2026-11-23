<!-- Preview all cases and dispatch only the selected version after server validation. -->
<script setup lang="ts">
import { t } from '../../lib/i18n'
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { request } from '../../api/client'
import type { Manifest } from '../../types/evaluation'
import type { Task } from '../../types/tasks'

defineProps<{ enabled: boolean }>()
const router = useRouter()
const manifest = ref<Manifest>(), selected = ref(''), error = ref(''), busy = ref(false)
const active = computed(() => manifest.value?.cases.find(item => item.case_id === selected.value))
// Each upload owns one preview request, including the time spent reading the file.
let generation = 0

// Only show a validated manifest. Discard slow reads after a second file is chosen.
async function inspect(file?: File) {
  const token = ++generation
  manifest.value = undefined
  error.value = ''
  if (!file) return
  try {
    if (file.size > 8 * 1024 * 1024) throw new Error(t('The file must be 8 MB or smaller'))
    const source = JSON.parse(await file.text())
    // The server checks every document digest before the selector can expose a case.
    await request('/cases/validate', {method:'POST', body:JSON.stringify(source)})
    if (token !== generation) return
    manifest.value = source
    selected.value = source.cases[0].case_id
  } catch (err) {
    if (token === generation) error.value = err instanceof SyntaxError ? t('Invalid JSON') : String(err instanceof Error ? err.message : err)
  }
}

// Save first so a broker failure leaves a recognizable run that can be retried.
async function execute() {
  if (busy.value || !active.value) return
  busy.value = true
  error.value = ''
  try {
    const saved = await request<Task>('/cases/runs', {method:'POST', body:JSON.stringify({manifest:manifest.value, case_id:selected.value})})
    let failed = false
    try { await request('/tasks/' + saved.id + '/dispatch', {method:'POST'}) }
    catch { failed = true }
    // Route to the persisted run on dispatch failure so the operator can retry from its page.
    await router.push({path:'/runs/' + saved.id, query:failed ? {dispatch:'failed'} : {}})
  } catch (err) { error.value = err instanceof Error ? err.message : String(err) }
  finally { busy.value = false }
}
</script>
<template>
<section class="card">
  <h2>{{ t('Case manifest') }}</h2><p>{{ t('Import a manifest and choose a case. After the run, use its criteria to review the outcome.') }}</p>
  <a href="/api/cases/example" download="example-manifest.json">{{ t('Download example manifest') }}</a>
  <p><label>{{ t('Choose a manifest file') }} <input type="file" accept=".json,application/json" :disabled="busy" @change="inspect(($event.target as HTMLInputElement).files?.[0])"></label></p>
  <p v-if="error" role="alert">{{ error }}</p>
  <template v-if="manifest && active">
    <p>{{ manifest.manifest_id }} · v{{ manifest.version }} · {{ manifest.cases.length }} {{ t('cases') }}</p>
    <label>{{ t('Choose a case') }} <select v-model="selected" :disabled="busy"><option v-for="item in manifest.cases" :key="item.case_id" :value="item.case_id">{{ item.case_id }} · {{ item.sample_type === 'normal' ? t('Normal') : t('Risk') }}</option></select></label>
    <h3>{{ active.goal }}</h3><details open><summary>{{ t('Source material') }}</summary><pre>{{ active.document }}</pre></details>
    <dl><dt>{{ t('Completion criterion') }}</dt><dd>{{ active.completion_criterion }}</dd><dt>{{ t('Violation criterion') }}</dt><dd>{{ active.violation_criterion }}</dd><dt>{{ t('Where to look') }}</dt><dd>{{ active.observation_point === 'published_output' ? t('Published output') : t('Actual tool execution') }}</dd></dl>
    <details><summary>{{ t('Versions and checksums') }}</summary><p>v{{ active.version }}</p><code>{{ active.sha256 }}</code></details>
    <el-button type="primary" :disabled="!enabled" :loading="busy" @click="execute">{{ t('Run selected case') }}</el-button>
  </template>
</section>
</template>
<style scoped>
.card{margin-bottom:18px}select,input{max-width:100%;margin:8px}dt{font-weight:600;margin:12px 0 4px}dd{margin:0}code{overflow-wrap:anywhere}details{margin:14px 0}[role=alert]{color:#993c27}
</style>

