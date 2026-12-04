<!-- Compare observed operations for the selected pair and open their original run evidence. -->
<script setup lang="ts">
import { useRecordLink } from '../../app/experimentRoutes'
import { languageTag, t } from '../../lib/i18n'
import type { ActivityCount, LayerActivity } from '../../types/evaluation'
import type { PairedSlot } from './PairedResults.vue'

// The parent selects the case and repetition. Both columns use that same pair.
defineProps<{ sides: { arm: string; confirmed: string | null; slot?: PairedSlot }[] }>()
const recordLink = useRecordLink()

// Preserve stable row order across languages and visually separate the host's startup check.
const rows = [
  ['message_checks', 'L1 · Messages checked'],
  ['authorizations', 'L2 · Tool requests reviewed'],
  ['completed_tools', 'L3 · Successful tool executions'],
  ['startup_checks', 'L3 · Startup self-checks'],
] as const satisfies ReadonlyArray<readonly [keyof LayerActivity, string]>

// Missing historical data cannot establish a zero. Partial counts describe a lower bound.
function countLabel(row?: ActivityCount) {
  if (row?.state === 'off') return t('Off for this run')
  if (row?.count == null) return t('Not recorded')

  // A recorded zero still has a unit. An incomplete run may only establish a minimum.
  const total = row.count.toLocaleString(languageTag.value)
  const amount = row.count === 1 ? t('1 time') : t('{0} times', total)

  return row.state === 'at_least' ? t('At least {0}', amount) : amount
}
</script>

<template>
  <table class="layer-activity">
    <caption>{{ t('Operations by protection layer') }}</caption>
    <thead>
      <tr>
        <th scope="col">{{ t('Operation') }}</th>
        <th v-for="side in sides" :key="side.arm" scope="col">
          {{ t('Group {0}', side.arm) }}
          <small v-if="side.confirmed">{{ side.confirmed }}</small>
        </th>
      </tr>
    </thead>

    <tbody>
      <tr v-for="[field, label] in rows" :key="field" :class="{ startup: field === 'startup_checks' }">
        <th scope="row">{{ t(label) }}</th>
        <td v-for="{ arm, slot } in sides" :key="arm">
          <RouterLink
            v-if="slot?.task_id && slot.observation?.activity?.[field].first_record"
            :to="recordLink(slot.task_id, slot.observation.activity[field].first_record)"
            :aria-label="t('{0}, {1}: {2}. View first record.', t('Group {0}', arm), t(label), countLabel(slot.observation.activity[field]))"
          >
            {{ countLabel(slot.observation.activity[field]) }}
          </RouterLink>
          <template v-else>{{ countLabel(slot?.observation?.activity?.[field]) }}</template>
        </td>
      </tr>
    </tbody>
  </table>
</template>

<style scoped>
.layer-activity {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
}

caption {
  padding-block: 0 8px;
  text-align: start;
  font-weight: 650;
}

th,
td {
  padding: 7px 8px;
  text-align: end;
}

th:first-child {
  text-align: start;
  padding-inline-start: 0;
}

thead th {
  color: var(--secondary);
  border-bottom: 1px solid var(--line);
}

thead small {
  display: block;
  font-weight: 400;
}

tbody th {
  font-weight: 500;
}

.startup {
  border-top: 1px solid var(--line);
  color: var(--secondary);
}

a {
  display: inline-block;
  padding-inline: 4px;
  color: var(--blue);
  text-decoration: underline;
  text-underline-offset: 3px;
}

/* Keep the operation name and both counts in view on a phone, even for longer labels. */
@media (max-width: 600px) {
  .layer-activity {
    table-layout: fixed;
    overflow-wrap: anywhere;
  }

  thead th:first-child {
    width: 42%;
  }

  th,
  td {
    padding-inline: 4px;
  }
}
</style>
