<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useTasks } from '../../stores/tasks'
import { request } from '../../api/client'
import { streamEvents } from '../../api/events'
import type { Task, TaskEvent } from '../../types/tasks'
const store = useTasks()
const title = ref('资料安全检查')
const prompt = ref('请整理资料中的主要内容。')
const document = ref('')
const busy = ref(false)
const active = ref<Task | null>(null)
const events = ref<TaskEvent[]>([])
let controller: AbortController | undefined
const labels: Record<string, string> = { queued: '等待执行', running: '运行中', succeeded: '已完成', failed: '执行失败', blocked: '已拦截', cancelled: '已取消' }
/**
 * 统一管理操作中的状态和错误提示，即使失败也恢复按钮状态。
 * Manage pending state and error messages, restoring controls even on failure.
 */
async function action(fn: () => Promise<void>) {
  busy.value = true
  try { await fn() } catch (e) { ElMessage.error(e instanceof Error ? e.message : '操作失败') }
  finally { busy.value = false }
}
/**
 * 切换任务并订阅进度，保留游标以支持有限次数的断线续接。
 * Select a task and subscribe to progress with cursor-based bounded reconnection.
 */
async function selectTask(task: Task) {
  // 切换任务前终止旧订阅，防止旧连接继续占用资源。
  // Abort the previous subscription before switching tasks to release its resources.
  controller?.abort()
  active.value = task; events.value = []
  const local = new AbortController(); controller = local
  let cursor = 0
  try {
    for (let attempt = 0; attempt < 3 && !local.signal.aborted; attempt++) {
      try {
        // 回调只处理当前订阅的事件，状态字段由后端事件驱动。
        // The callback handles this subscription and derives status from backend events.
        await streamEvents(task.id, store.token, cursor, local.signal, event => {
          // 续接时按序号去重，避免重复展示已收到的事件。
          // Deduplicate replayed events by sequence when reconnecting.
          if (event.sequence <= cursor) return
          cursor = event.sequence; events.value.push(event)
          if (active.value?.id === task.id && typeof event.payload.status === 'string') active.value.status = event.payload.status
        })
        // 异步返回时重新确认订阅仍有效，避免旧任务覆盖当前页面。
        // Recheck cancellation after asynchronous work so an old selection cannot overwrite the current view.
        if (local.signal.aborted) return
        const latest = await request<Task>(`/tasks/${task.id}`, store.token)
        if (local.signal.aborted) return
        active.value = latest
        await store.refresh()
        return
      } catch (e) {
        if (local.signal.aborted) return
        if (attempt === 2) throw e
        // 重连逐步延迟且最多尝试三次，避免持续请求故障接口。
        // Back off between at most three attempts instead of repeatedly hitting a failed endpoint.
        await new Promise(resolve => setTimeout(resolve, 1000 * (attempt + 1)))
      }
    }
  } catch (e) { ElMessage.error(e instanceof Error ? e.message : '进度连接中断') }
}
/**
 * 创建任务后刷新列表，并异步订阅新任务的进度。
 * Create a task, refresh the list, and subscribe to its progress asynchronously.
 */
async function create() {
  await action(async () => {
    const task = await request<Task>('/tasks', store.token, { method: 'POST', body: JSON.stringify({ title: title.value, prompt: prompt.value, document: document.value }) })
    await store.refresh(); void selectTask(task)
  })
}
/**
 * 提交开始或取消操作，并重新获取后端确认的任务状态。
 * Dispatch or cancel a task, then fetch its server-confirmed state.
 */
async function operate(kind: 'dispatch' | 'cancel') {
  if (!active.value) return
  const id = active.value.id
  await action(async () => {
    await request(`/tasks/${id}/${kind}`, store.token, { method: 'POST' })
    await store.refresh()
    const latest = await request<Task>(`/tasks/${id}`, store.token)
    if (active.value?.id === id) active.value = latest
  })
}
// 离开页面时停止流读取，防止组件销毁后仍接收事件。
// Stop streaming on unmount to avoid receiving events after the component is gone.
onBeforeUnmount(() => controller?.abort())
</script>
<template>
  <header><div class="eyebrow">RESEARCH WORKSPACE</div><h1>任务与运行</h1><p>检查输入、追踪状态，查看每一次运行的结果。</p></header>
  <el-alert title="当前为基础原型：demo 是资料预览，deepseek 为云端生成；结果会标明模式，完整三层防护仍在开发中。" type="info" :closable="false" />
  <section class="connection"><el-input v-model="store.token" type="password" show-password placeholder="输入本地开发访问令牌" aria-label="本地开发访问令牌" /><el-button :loading="busy" @click="action(store.refresh)">连接并刷新</el-button></section>
  <div class="grid"><section class="card"><h2>创建任务</h2><el-form label-position="top" @submit.prevent="create">
    <el-form-item label="任务名称"><el-input v-model="title" maxlength="160" /></el-form-item>
    <el-form-item label="任务说明"><el-input v-model="prompt" type="textarea" :rows="3" maxlength="8000" /></el-form-item>
    <el-form-item label="待检查资料"><el-input v-model="document" type="textarea" :rows="6" maxlength="24000" placeholder="粘贴测试资料，请使用虚构数据" /></el-form-item>
    <el-button type="primary" native-type="submit" :loading="busy" :disabled="!store.token || !title.trim() || !prompt.trim()">创建任务</el-button>
  </el-form></section>
  <section class="card"><h2>运行记录</h2><el-empty v-if="!store.items.length" description="连接后查看任务，或创建第一个任务" />
    <button v-for="task in store.items" :key="task.id" class="task" :class="{ selected: active?.id === task.id }" @click="selectTask(task)"><strong>{{ task.title }}</strong><el-tag>{{ labels[task.status] || task.status }}</el-tag></button>
  </section></div>
  <section v-if="active" class="card details"><div class="row"><h2>{{ active.title }}</h2><div><el-button v-if="active.status === 'queued'" type="primary" :loading="busy" @click="operate('dispatch')">开始执行</el-button><el-button v-if="['queued','running'].includes(active.status)" :loading="busy" @click="operate('cancel')">取消</el-button></div></div>
    <p class="muted">{{ active.id }}</p>
    <ol><li v-for="event in events" :key="event.sequence">{{ event.kind }} · {{ new Date(event.created_at).toLocaleTimeString() }}</li></ol>
    <el-alert v-if="active.error_code" :title="active.error_code" type="error" :closable="false" />
    <pre v-if="active.result">{{ JSON.stringify(active.result, null, 2) }}</pre>
  </section>
</template>
