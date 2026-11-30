// Map shareable run URLs and the experiment setup screen to their feature components.
import { createRouter, createWebHistory } from 'vue-router'
import ExperimentHistory from '../features/experiments/BatchLibrary.vue'
import ExperimentResultPage from '../features/experiments/ExperimentResultPage.vue'
import { resultLocation } from './experimentRoutes'
import RunPage from '../features/runs/RunPage.vue'
import TasksPage from '../features/tasks/TasksPage.vue'

// Separate setup and run routes; redirect the root to experiment setup.
export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/batches', redirect: '/experiments' },
    { path: '/experiments', component: ExperimentHistory },
    {
      path: '/experiments/:kind(single|batch)/:id',
      name: 'experiment-result',
      component: ExperimentResultPage,
      props: true,
    },
    {
      path: '/experiments/:kind(single|batch)/:experimentId/records/:id',
      name: 'execution-record',
      component: RunPage,
    },

    // Preserve old bookmarks and keep an explicit host decision focused on the evidence page.
    { path: '/batches/:id', redirect: (to) => resultLocation('batch', String(to.params.id)) },
    {
      path: '/runs/:id',
      redirect: (to) =>
        to.query.record
          ? {
              name: 'execution-record',
              params: { kind: 'single', experimentId: to.params.id, id: to.params.id },
              query: to.query,
            }
          : { ...resultLocation('single', String(to.params.id)), query: to.query },
    },
    { path: '/', redirect: '/tasks' },
    { path: '/tasks', component: TasksPage },
  ],
})
