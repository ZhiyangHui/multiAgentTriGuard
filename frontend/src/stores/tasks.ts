// Share the recent task list across views using the backend as the source of truth.
import { defineStore } from 'pinia'
import { ref } from 'vue'
import { request } from '../api/client'
import type { Task } from '../types/tasks'
/**
 * 保存共享实验空间中的任务列表。
 * Store tasks in the shared experiment workspace.
 */
export const useTasks = defineStore('tasks', () => {
  const items = ref<Task[]>([])
  /**
   * 从后端重新读取列表，以后端状态为准。
   * Refresh the list from the backend as the source of truth.
   */
  async function refresh() { items.value = await request<Task[]>('/tasks') }
  return { items, refresh }
})
