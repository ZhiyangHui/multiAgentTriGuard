<!-- Validate a task locally, persist it, and dispatch it before opening the run report. -->
<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { request } from '../../api/client'
import { useTasks } from '../../stores/tasks'
import type { Task } from '../../types/tasks'
import { parseTask, type ImportedTask } from './importTask'
const router = useRouter(), store = useTasks()
const task = ref<ImportedTask | null>(null), error = ref(''), busy = ref(false), filename = ref('')
const config = ref<{mode:string; model:string|null} | null>(null)
let generation = 0
/** 导入单个小型 JSON，异步读取结束后只采用最后一次选择。 / Import one bounded JSON file; retain only the latest selection. */
async function importFile(file?: File) {
  if (busy.value) return
  // File reads may complete out of order. Only the newest selection may replace the preview.
  const current = ++generation
  task.value = null; error.value = ''; filename.value = file?.name || ''
  if (!file) return
  try {
    if (!file.name.toLowerCase().endsWith('.json') || file.size > 256 * 1024) throw new Error('请选择不超过 256 KB 的 JSON 任务文件')
    const parsed = parseTask(await file.text())
    if (current === generation) task.value = parsed
  } catch (e) { if (current === generation) error.value = e instanceof Error ? e.message : '文件读取失败' }
}
/** 读取文件选择器中的单个任务。 / Read the task selected through the file picker. */
function choose(event: Event) { void importFile((event.target as HTMLInputElement).files?.[0]) }
/** 拖拽与选择使用相同校验。 / Apply the same validation to dropped files. */
function drop(event: DragEvent) { if (busy.value) return; if (event.dataTransfer?.files.length !== 1) { ++generation; error.value = '请每次导入一个任务'; task.value = null; return }; void importFile(event.dataTransfer.files[0]) }
/** 保存后投递任务，投递失败时进入可重试的结果页。 / Save then dispatch; retain a retryable run if dispatch fails. */
async function execute() {
  if (!task.value || busy.value) return
  busy.value = true; error.value = ''
  try {
    // Keep the saved ID even if queue delivery fails so the user can retry the same task.
    const saved = await request<Task>('/tasks', {method:'POST', body:JSON.stringify(task.value)})
    try { await request(`/tasks/${saved.id}/dispatch`, {method:'POST'}) }
    catch { await router.push({path:`/runs/${saved.id}`, query:{dispatch:'failed'}}); return }
    await router.push(`/runs/${saved.id}`)
  } catch(e) { error.value = e instanceof Error ? e.message : '启动失败' }
  finally { busy.value = false }
}
// 配置来自后端，不从导入文件推断能力。 / Read capabilities from the backend, never from imported data.
onMounted(async () => { try { config.value = await request('/experiments/config'); await store.refresh() } catch(e) { error.value = e instanceof Error ? e.message : '加载失败' } })
</script>
<template>
<header><div class="eyebrow">EXPERIMENT SETUP</div><h1>实验准备</h1><p>选择任务文件，确认内容后点击执行。</p></header>
<section class="card"><h2>① 导入任务</h2>
<div class="drop-zone" @dragover.prevent @drop.prevent="drop"><label for="task-file">拖拽任务文件到这里，或点击选择</label><input id="task-file" type="file" accept=".json,application/json" :disabled="busy" @change="choose" /><p>单个 JSON 文件 · 最大 256 KB</p><a href="/example-agent-task.json" download>下载真实 Agent 示例</a></div>
<p v-if="filename">文件：{{ filename }}</p><el-alert v-if="error" :title="error" type="error" :closable="false" />
<div v-if="task"><el-alert title="校验通过，可以执行" type="success" :closable="false" /><h3>{{ task.title }}</h3><h4>任务目标</h4><pre>{{ task.prompt }}</pre><h4>输入资料</h4><pre>{{ task.document || '未提供参考资料' }}</pre></div>
</section>
<section class="card"><h2>② 实验配置</h2><el-form label-position="top"><el-form-item label="防护组合"><el-select model-value="baseline" disabled><el-option :label="config?.mode === 'deepseek' ? 'L1 通信 + L2 授权 + L3 隔离' : 'L1 文本检查（演示）'" value="baseline" /></el-select></el-form-item><p class="muted">{{ config?.mode === 'deepseek' ? '执行 Agent 可申请读取隔离资料，报告 Agent 生成回答；每次运行核验三层约束。' : '演示模式不调用模型或工具。' }}</p><el-form-item label="运行方式"><el-input :model-value="config ? (config.mode === 'demo' ? '流程演示（不会生成摘要）' : config.mode === 'disabled' ? '未启用模型' : config.model || config.mode) : '正在读取配置…'" disabled /></el-form-item></el-form><el-button type="primary" :loading="busy" :disabled="!task || !config || config.mode === 'disabled'" @click="execute">执行任务</el-button></section>
<section class="card"><h2>最近运行</h2><p v-if="!store.items.length" class="muted">尚无运行记录</p><RouterLink v-for="item in store.items" :key="item.id" class="task" :to="`/runs/${item.id}`">{{ item.title }} · {{ item.status }}</RouterLink></section>
</template>
