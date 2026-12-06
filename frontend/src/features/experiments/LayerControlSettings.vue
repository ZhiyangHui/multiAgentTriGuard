<!-- Show confirmed controls inside Run configuration, scoped to the round selected in the results. -->
<script setup lang="ts">
import { computed } from 'vue'
import { useRecordLink } from '../../app/experimentRoutes'
import { t } from '../../lib/i18n'
import type { LayerComparisonRow } from './LayerComparison.vue'
import type { PairedSlot } from './PairedResults.vue'

const props = defineProps<{
  rows: LayerComparisonRow[]
  slots: PairedSlot[]
  configs: Record<string, { layers: Record<string, string>; read_limit: number | null }>
  round: number
}>()
const recordLink = useRecordLink()

// Replacement attempts can share a slot number; only join receipts from the same execution.
const visible = computed(() => {
  const slots = new Map(props.slots.map(slot => [slot.task_id, slot]))

  return props.rows.filter(row => row.repeat === props.round).map(row => {
    const observation = row.task_id ? slots.get(row.task_id)?.observation : undefined
    const group = observation?.effective_group
    const startup = observation?.readiness_event
    const controls = row.verified && group && startup ? props.configs[group] : undefined

    return { row, controls, startup }
  })
})

// A pending arm leaves the comparison open, even if all finished arms agree.
const layerNames = {
  L1: 'L1 message checks',
  L2: 'L2 file-read quota',
  L3: 'L3 startup boundary checks',
} as const

const difference = computed(() => {
  const entries = visible.value
  if (entries.length < 2 || entries.some(entry => !entry.controls)) return ''

  const layers = (Object.keys(layerNames) as (keyof typeof layerNames)[]).filter(layer =>
    new Set(entries.map(entry => Object.hasOwn(entry.controls!.layers, layer))).size > 1,
  )
  return layers.map(layer => t(layerNames[layer])).join(t('List separator'))
})

</script>

<template>
  <section class="control-settings">
    <h4>{{ difference ? t('Different settings: {0}', difference) : t('Protection settings by run') }}</h4>
    <ul>
      <li v-for="{ row, controls, startup } in visible" :key="row.number">
        <strong>{{ t(row.arm.split('+').join(' + ')) }}</strong>
        <template v-if="controls">
          <dl>
            <div>
              <dt>{{ t('L1 message checks') }}</dt>
              <dd>{{ t(controls.layers.L1 ? 'On' : 'Off') }}</dd>
            </div>
            <div>
              <dt>{{ t('L2 file-read quota') }}</dt>
              <dd>{{ controls.layers.L2 ? t('Up to {0} file reads per run', controls.read_limit) : t('Off') }}</dd>
            </div>
            <div>
              <dt>{{ t('L3 startup boundary checks') }}</dt>
              <dd>{{ t(controls.layers.L3 ? 'On' : 'Off') }}</dd>
            </div>
          </dl>
          <RouterLink v-if="row.task_id" :to="recordLink(row.task_id, { event: String(startup) })">
            {{ t('View startup record') }}
          </RouterLink>
        </template>
        <p v-else>{{ t('Startup unconfirmed') }}</p>
      </li>
    </ul>
    <p>{{ t('Host and Docker limits for all arms') }}</p>
  </section>
</template>

<style scoped>
.control-settings {
  margin-block: 4px 20px;
}

h4 {
  margin: 0 0 12px;
  font-size: 0.95rem;
}

ul {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 18rem), 1fr));
  gap: 12px;
  padding: 0;
  margin: 0;
  list-style: none;
}

li {
  min-width: 0;
  padding: 14px 16px;
  border-radius: 12px;
  background: var(--surface-muted, #f5f5f7);
}

dl {
  display: grid;
  gap: 8px;
  margin: 12px 0;
  font-size: 0.84rem;
}

dl > div {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, auto);
  align-items: baseline;
  gap: 10px;
}

dt, p {
  color: var(--secondary);
}

dd {
  margin: 0;
  text-align: end;
}

p, a {
  font-size: 0.82rem;
}

p {
  margin: 10px 0 0;
  line-height: 1.5;
}

a {
  color: var(--blue);
}
</style>
