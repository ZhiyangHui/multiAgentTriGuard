import { defineStore } from 'pinia'
import { ref } from 'vue'
import { request } from '../api/client'
import type { Task } from '../types/tasks'
/**
 * 保存任务列表和当前会话令牌，页面刷新后不保留凭据。
 * Store tasks and the session token without persisting credentials across page reloads.
 */
export const useTasks = defineStore('tasks', () => {
  const token = ref('') // 令牌只驻留内存。 / Memory only: no persistent browser token storage.
  const items = ref<Task[]>([])
  /**
   * 从后端重新读取列表，以后端状态为准。
   * Refresh the list from the backend as the source of truth.
   */
  async function refresh() { items.value = await request<Task[]>('/tasks', token.value) }
  return { token, items, refresh }
})
