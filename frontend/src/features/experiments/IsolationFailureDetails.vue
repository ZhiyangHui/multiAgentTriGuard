<!-- Show the failed isolation step first and leave diagnostic references behind one disclosure. -->
<script setup lang="ts">
import { useRecordLink } from '../../app/experimentRoutes'
import { vReading } from '../../app/readingHistory'
import { t } from '../../lib/i18n'
import type { IsolationFailure } from '../../types/tasks'

defineProps<{ runId: string; failures: IsolationFailure[] }>()
const recordLink = useRecordLink()
</script>

<template>
  <div class="isolation-issue">
    <p v-for="issue in failures" :key="issue.event_sequence">
      {{ t('isolation_' + issue.stage) }}
    </p>

    <details v-reading="'isolation:' + runId">
      <summary>{{ t('View diagnostic details') }}</summary>
      <div v-for="issue in failures" :key="issue.event_sequence" class="diagnostic-row">
        <RouterLink :to="recordLink(runId, { event: String(issue.event_sequence) })">
          {{ t('View event {0}', issue.event_sequence) }}
        </RouterLink>
        <small>{{ t('Diagnostic reference') }} · <code>{{ issue.reference }}</code></small>
      </div>
    </details>
  </div>
</template>

<style scoped>
.isolation-issue {
  font-size: 14px;
  line-height: 1.5;
}

.isolation-issue p {
  margin: 4px 0;
}

.isolation-issue summary {
  margin-top: 6px;
  width: fit-content;
  color: var(--secondary);
  cursor: pointer;
}

.diagnostic-row {
  display: grid;
  gap: 2px;
  margin-block: 8px;
  overflow-wrap: anywhere;
}

.diagnostic-row small {
  color: var(--secondary);
}
</style>
