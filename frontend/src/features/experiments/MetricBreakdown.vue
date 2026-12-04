<!-- Explain how each reviewed run contributes to one metric for one configuration. -->
<script setup lang="ts">
import { vReading } from '../../app/readingHistory'
import { ref } from 'vue'
import { useRecordLink } from '../../app/experimentRoutes'
import type { EvidenceGaps } from '../../types/evaluation'
import { t } from '../../lib/i18n'
import { memberExplanation, type RateMember } from './metricBreakdown'

defineProps<{
  members: RateMember[]
  labels: Map<string, string>
  gapsByRun: Map<string, EvidenceGaps>
  metric: string
  group: string
  readingKey: string
}>()
const recordLink = useRecordLink()
const expanded = ref(false)

// Render long lists only while the native disclosure is open.
function toggle(event: Event) {
  expanded.value = (event.currentTarget as HTMLDetailsElement).open
}
</script>

<template>
  <details
    class="breakdown"
    v-reading="readingKey"
    @toggle="toggle"
  >
    <summary :aria-label="[t('Calculation details'), metric, group].join(' · ')">
      {{ t('Calculation details') }} ({{ members.length }})
    </summary>
    <ul v-if="expanded">
      <li
        v-for="member in members"
        :key="member.run_id"
      >
        <RouterLink :to="recordLink(member.run_id)">
          {{ labels.get(member.run_id) ?? member.run_id }}
        </RouterLink>
        <div>{{ memberExplanation(member, gapsByRun.get(member.run_id)) }}</div>
        <small>
          {{
            t(
              member.value === null
                ? 'Excluded from the denominator'
                : member.value
                  ? 'Counts in the numerator and denominator'
                  : 'Counts in the denominator only',
            )
          }}
        </small>
      </li>
    </ul>
  </details>
</template>

<style scoped>
.breakdown {
  margin-top: 8px;
  font-size: 14px;
}

summary {
  color: var(--blue);
  width: fit-content;
  padding-block: 4px;
}

ul {
  margin: 4px 0;
  list-style: none;
  padding: 0;
  white-space: normal;
}

li {
  border-top: 1px solid var(--line);
  padding-block: 8px;
  overflow-wrap: anywhere;
}

small {
  color: var(--secondary);
}
</style>
