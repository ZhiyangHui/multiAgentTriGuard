// Map shareable run URLs and the experiment setup screen to their feature components.
import { createRouter, createWebHistory } from 'vue-router'
import BatchPlanner from '../features/experiments/BatchPlanner.vue'
import RunPage from '../features/runs/RunPage.vue'
import TasksPage from '../features/tasks/TasksPage.vue'

// Separate setup and run routes; redirect the root to experiment setup.
export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/batches/:planId', component: BatchPlanner, props: true },
    { path: '/runs/:id', component: RunPage },
    { path: '/', redirect: '/tasks' },
    { path: '/tasks', component: TasksPage },
  ],
})
