<!-- Open the result of one experiment; its individual run records live on that result page. -->
<script setup lang="ts">
import { positivePosition, resultLocation } from '../../app/experimentRoutes'
import ReturnLink from '../../app/ReturnLink.vue'
import { computed, onActivated, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { request } from '../../api/client'
import { languageTag, statusLabel, t, taskDisplayTitle } from '../../lib/i18n'

// Both kinds have a stable result URL. A batch can exist before its first run starts.
interface ExperimentSummary {
  id: string
  kind: 'single' | 'batch'
  title: string
  planned: number
  ended: number
  status: string | null
  last_activity: string | null
}

const props = defineProps<{ compact?: boolean }>()
const route = useRoute()
const router = useRouter()
const pageSize = props.compact ? 4 : 20
const page = ref(0)
const entries = ref<ExperimentSummary[]>([])
const visible = computed(() => entries.value.slice(0, pageSize))
const loading = ref(true)
const error = ref('')
const lifetime = new AbortController()
let generation = 0
let returning = false

// Fetch one extra row so the interface only offers another page when it exists.
async function load(next: number) {
  const turn = ++generation
  loading.value = true
  error.value = ''

  try {
    const items = await request<ExperimentSummary[]>(
      `/experiments/history?limit=${pageSize + 1}&offset=${next * pageSize}`,
      { signal: lifetime.signal },
    )
    if (turn === generation) {
      entries.value = items
      page.value = next
    }
  } catch (cause) {
    if (turn === generation && !lifetime.signal.aborted) error.value = String(cause)
  } finally {
    if (turn === generation) loading.value = false
  }
}

// Pagination belongs to the list visit so returning from an experiment can load the same rows.
function changePage(index: number) {
  void router.replace({ path: route.path, query: { ...route.query, page: index ? String(index + 1) : undefined } })
}

watch(() => props.compact ? 1 : positivePosition(route.query.page) ?? 1, number => {
  if (props.compact || route.path === '/experiments') void load(number - 1)
}, { immediate: true })

// The compact list stays with the draft; refresh its server data when the operator comes back.
onDeactivated(() => { returning = true })
onActivated(() => {
  if (returning && props.compact) void load(0)
  returning = false
})
onBeforeUnmount(() => lifetime.abort())
</script>

<template>
  <section :class="{ history: compact }">
    <header :class="compact ? 'card-heading' : 'page-title'">
      <ReturnLink v-if="!compact" class="report-back" to="/tasks" label="Back to experiment setup" />
      <h2 v-if="compact">{{ t('Recent runs') }}</h2>
      <h1 v-else>{{ t('Experiment history') }}</h1>
      <RouterLink v-if="compact && entries.length > pageSize" to="/experiments">
        {{ t('View all experiments') }}
      </RouterLink>
    </header>

    <p v-if="loading" role="status">{{ t('Loading experiments…') }}</p>
    <div v-else-if="error" role="alert">
      <p>{{ error }}</p>
      <button class="text-action" @click="load(page)">{{ t('Refresh') }}</button>
    </div>
    <p v-else-if="!visible.length" class="card">{{ t('No experiments yet.') }}</p>

    <ul v-else class="batch-library">
      <li v-for="item in visible" :key="item.kind + item.id">
        <div class="batch-description">
          <h3>{{ item.kind === 'single' ? taskDisplayTitle(item.title) : item.title }}</h3>
          <p v-if="item.kind === 'batch'">{{ t('{0} of {1} runs finished', item.ended, item.planned) }}</p>
          <p v-else>{{ statusLabel(item.status!) }}</p>
          <small v-if="item.last_activity">
            {{ new Date(item.last_activity).toLocaleString(languageTag) }}
          </small>
        </div>

        <RouterLink class="open-result" :to="resultLocation(item.kind, item.id)">
          {{ t('View results') }}
        </RouterLink>
      </li>
    </ul>

    <nav v-if="!compact && (page || entries.length > pageSize)" class="history-pages">
      <button class="text-action" :disabled="loading || !page" @click="changePage(page - 1)">
        {{ t('Previous page') }}
      </button>
      <button class="text-action" :disabled="loading || entries.length <= pageSize" @click="changePage(page + 1)">
        {{ t('Next page') }}
      </button>
    </nav>
  </section>
</template>


<style scoped>
.batch-library {
  margin: 0;
  padding: 0 clamp(16px, 3vw, 28px);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 18px;
  list-style: none;
}

.batch-library li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px 22px;
  padding-block: 20px;
}
.batch-library li + li {
  border-top: 1px solid var(--line);
}

.batch-description {
  min-width: 0;
  overflow-wrap: anywhere;
}
.batch-description h3 {
  font-size: 18px;
  font-weight: 600;
}
.batch-description p,
.batch-description small {
  display: block;
  color: var(--secondary);
  margin-top: 4px;
}

.open-result {
  display: inline-flex;
  align-items: center;
  min-height: 44px;
  font-size: 14px;
}
.history-pages {
  display: flex;
  gap: 16px;
  margin-top: 12px;
}
</style>
