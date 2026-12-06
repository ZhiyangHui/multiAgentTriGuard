// Map shareable run URLs and the experiment setup screen to their feature components.
import { createRouter, createWebHistory } from 'vue-router'
import { resultLocation } from './experimentRoutes'
import { installReadingHistory } from './readingHistory'

// Load each screen on navigation so inspecting a run does not require the task editor.
export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/batches', redirect: '/experiments' },
    { path: '/experiments', component: () => import('../features/experiments/BatchLibrary.vue') },
    {
      path: '/experiments/:kind(single|batch)/:id',
      name: 'experiment-result',
      component: () => import('../features/experiments/ExperimentResultPage.vue'),
      props: true,
    },
    {
      path: '/experiments/:kind(single|batch)/:experimentId/records/:id',
      name: 'execution-record',
      component: () => import('../features/runs/RunPage.vue'),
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
    {
      path: '/tasks',
      component: () => import('../features/tasks/TasksPage.vue'),
      // A shared link opens the chosen setup mode without submitting an experiment.
      props: ({ query }) => ({
        entry: query.entry === 'write' || query.entry === 'example' ? query.entry : 'start',
        mode: query.mode === 'compare' || query.mode === 'manifest' ? query.mode : 'single',
      }),
    },
  ],
})

installReadingHistory(router)
