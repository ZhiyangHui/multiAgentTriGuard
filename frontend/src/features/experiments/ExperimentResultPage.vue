<!-- One result destination for every history entry and every newly launched experiment. -->
<script setup lang="ts">
import { t } from '../../lib/i18n'
import type { ExperimentKind } from '../../app/experimentRoutes'
import BatchPlanner from './BatchPlanner.vue'
import SingleResult from './SingleResult.vue'

defineProps<{ kind: ExperimentKind; id: string }>()
</script>

<template>
  <header class="page-title">
    <RouterLink class="report-back" to="/experiments">{{ t('Experiment history') }}</RouterLink>
    <h1>{{ t('Experiment results') }}</h1>
  </header>

  <BatchPlanner
    v-if="kind === 'batch'"
    :key="id"
    :plan-id="id"
  />
  <SingleResult
    v-else
    :key="id"
  />
</template>

<style scoped>
.page-title .report-back {
  margin-bottom: 12px;
  font-size: 14px;
}
</style>
