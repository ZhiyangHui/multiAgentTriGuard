import { createRouter, createWebHistory } from 'vue-router'
import TasksPage from '../features/tasks/TasksPage.vue'
// 当前只开放已实现的任务页，根路径统一跳转到任务入口。
// Expose the implemented tasks page and redirect the root path to it.
export const router = createRouter({ history: createWebHistory(), routes: [
  { path: '/', redirect: '/tasks' }, { path: '/tasks', component: TasksPage },
] })
