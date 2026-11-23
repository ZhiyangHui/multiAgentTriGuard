// Map shareable run URLs and the experiment setup screen to their feature components.
import { createRouter, createWebHistory } from 'vue-router'
import RunPage from '../features/runs/RunPage.vue'
import TasksPage from '../features/tasks/TasksPage.vue'
// Separate setup and run routes; redirect the root to experiment setup.
export const router = createRouter({ history: createWebHistory(), routes: [
  { path: '/runs/:id', component: RunPage }, { path: '/', redirect: '/tasks' }, { path: '/tasks', component: TasksPage },
] })
