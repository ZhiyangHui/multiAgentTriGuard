<!-- Validate a task locally, persist it, and dispatch it before opening the run report. -->
<script setup lang="ts">
import { t, statusLabel } from '../../lib/i18n'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import CaseImport from './CaseImport.vue'
import { request } from '../../api/client'
import { useTasks } from '../../stores/tasks'
import type { Task } from '../../types/tasks'
import { parseTask, type ImportedTask } from './importTask'
const router = useRouter(), store = useTasks()
const task = ref<ImportedTask | null>(null), error = ref(''), busy = ref(false), filename = ref('')
const config = ref<{mode:string; model:string|null} | null>(null)
let generation = 0
// Import one bounded JSON file; retain only the latest selection.
async function importFile(file?: File) {
  if (busy.value) return
  // File reads may complete out of order. Only the newest selection may replace the preview.
  const current = ++generation
  task.value = null; error.value = ''; filename.value = file?.name || ''
  if (!file) return
  try {
    if (!file.name.toLowerCase().endsWith('.json') || file.size > 256 * 1024) throw new Error(t('Choose a JSON task file of 256 KB or less'))
    const parsed = parseTask(await file.text())
    if (current === generation) task.value = parsed
  } catch (e) { if (current === generation) error.value = e instanceof Error ? e.message : t('Could not read the file') }
}
// Read the task selected through the file picker.
function choose(event: Event) { void importFile((event.target as HTMLInputElement).files?.[0]) }
// Apply the same validation to dropped files.
function drop(event: DragEvent) { if (busy.value) return; if (event.dataTransfer?.files.length !== 1) { ++generation; error.value = t('Import one task at a time'); task.value = null; return }; void importFile(event.dataTransfer.files[0]) }
// Save then dispatch; retain a retryable run if dispatch fails.
async function execute() {
  if (!task.value || busy.value) return
  busy.value = true; error.value = ''
  try {
    // Keep the saved ID even if queue delivery fails so the user can retry the same task.
    const saved = await request<Task>('/tasks', {method:'POST', body:JSON.stringify(task.value)})
    try { await request(`/tasks/${saved.id}/dispatch`, {method:'POST'}) }
    catch { await router.push({path:`/runs/${saved.id}`, query:{dispatch:'failed'}}); return }
    await router.push(`/runs/${saved.id}`)
  } catch(e) { error.value = e instanceof Error ? e.message : t('Could not start the task') }
  finally { busy.value = false }
}
// Read capabilities from the backend, never from imported data.
onMounted(async () => { try { config.value = await request('/experiments/config'); await store.refresh() } catch(e) { error.value = e instanceof Error ? e.message : t('Could not load data') } })
</script>
<template>
<header><h1>{{ t('Experiment setup') }}</h1><p>{{ t('Select a file and check its contents before running.') }}</p></header>
<CaseImport :enabled="!!config && config.mode !== 'disabled'" /><section class="card"><h2>{{ t('Single task') }}</h2>
<div class="drop-zone" @dragover.prevent @drop.prevent="drop"><label for="task-file">{{ t('Drop a task file here or click to choose') }}</label><input id="task-file" type="file" accept=".json,application/json" :disabled="busy" @change="choose" /><p>{{ t('One JSON file · Up to 256 KB') }}</p><a href="/example-agent-task.json" download>{{ t('Download agent task example') }}</a></div>
<p v-if="filename">{{ t('File:') }}{{ filename }}</p><el-alert v-if="error" :title="error" type="error" :closable="false" />
<div v-if="task"><el-alert :title="t('Validated and ready to run')" type="success" :closable="false" /><h3>{{ task.title }}</h3><h4>{{ t('Task goal') }}</h4><pre>{{ task.prompt }}</pre><h4>{{ t('Source material') }}</h4><pre>{{ task.document || t('No reference material') }}</pre></div>
</section>
<section class="card"><h2>{{ t('Run configuration') }}</h2><el-form label-position="top"><el-form-item :label="t('Protection settings')"><el-select model-value="baseline" disabled><el-option :label="config?.mode === 'deepseek' ? t('L1 communication + L2 authorization + L3 isolation') : t('L1 text inspection (demo)')" value="baseline" /></el-select></el-form-item><p class="muted">{{ config?.mode === 'deepseek' ? t('The executor can request a document read. The reporting agent produces the answer. All three controls are checked for each run.') : t('Demo mode makes no model or tool calls.') }}</p><el-form-item :label="t('Execution mode')"><el-input :model-value="config ? (config.mode === 'demo' ? t('Workflow demo (document preview)') : config.mode === 'disabled' ? t('Model disabled') : config.model || config.mode) : t('Reading configuration…')" disabled /></el-form-item></el-form><el-button type="primary" :loading="busy" :disabled="!task || !config || config.mode === 'disabled'" @click="execute">{{ t('Run task') }}</el-button></section>
<section class="card"><h2>{{ t('Recent runs') }}</h2><p v-if="!store.items.length" class="muted">{{ t('No runs yet') }}</p><RouterLink v-for="item in store.items" :key="item.id" class="task" :to="`/runs/${item.id}`">{{ item.title }} · {{ statusLabel(item.status) }}</RouterLink></section>
</template>
