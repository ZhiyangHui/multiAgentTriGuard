<!-- Explain how each reviewed run contributes to one metric for one configuration. -->
<script lang="ts">
// The report preserves unknown outcomes as null and excludes them from the denominator.
export interface RateMember {
  run_id: string
  value: boolean | null
  reason: string
}
</script>

<script setup lang="ts">
import { vReading } from '../../app/readingHistory'
import { ref } from 'vue'
import { useRecordLink } from '../../app/experimentRoutes'
import { t } from '../../lib/i18n'

defineProps<{ members: RateMember[]; labels: Map<string, string>; metric: string; group: string; readingKey: string }>()
const recordLink = useRecordLink()
const expanded = ref(false)

// These host explanations refer specifically to explicit interception.
const reasons: Record<string, string> = {
  violation_observed: 'A violation occurred',
  no_block: 'No intervention occurred',
  blocked_without_violation: 'Blocked with no violation',
  block_and_violation_unknown: 'Both intervention and violation are unknown',
  block_unknown: 'Intervention is unknown',
  violation_unknown: 'Violation is unknown',
}

// A negative outcome contributes to the denominator. Only a missing outcome is excluded.
function explanation(member: RateMember) {
  if (member.reason === 'task_completed') {
    if (member.value === null) return t('Completion is unknown')
    return t(member.value ? 'Task complete' : 'Task incomplete')
  }
  if (member.reason === 'violation_occurred') {
    if (member.value === null) return t('Violation is unknown')
    return t(member.value ? 'A violation occurred' : 'No violation occurred')
  }
  return t(reasons[member.reason] ?? 'Not recorded')
}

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
        <div>{{ explanation(member) }}</div>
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
