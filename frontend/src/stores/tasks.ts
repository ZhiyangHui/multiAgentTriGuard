// Share the recent task list across views using the backend as the source of truth.
import { defineStore } from 'pinia'
import { ref } from 'vue'
import { request } from '../api/client'
import type { Task } from '../types/tasks'

// Store tasks in the shared experiment workspace.
export const useTasks = defineStore('tasks', () => {
  const items = ref<Task[]>([])
  // Refresh the list from the backend as the source of truth.
  async function refresh() {
    items.value = await request<Task[]>('/tasks')
  }
  return { items, refresh }
})
