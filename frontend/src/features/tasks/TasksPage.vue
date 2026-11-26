<!-- Validate a task locally, persist it, and dispatch it before opening the run report. -->
<script setup lang="ts">
import { languageTag, t, statusLabel } from '../../lib/i18n'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import RunAction from '../../components/RunAction.vue'
import FileImport from '../../components/FileImport.vue'
import CaseImport from './CaseImport.vue'
import { request } from '../../api/client'
import { useTasks } from '../../stores/tasks'
import type { Task } from '../../types/tasks'
import { parseTask, type ImportedTask } from './importTask'

const router = useRouter()
const store = useTasks()
const task = ref<ImportedTask | null>(null)
const error = ref('')
const busy = ref(false)
const filename = ref('')

// Capabilities are advertised by the host and can change between application starts.
interface ExperimentConfig {
  mode: string
  model: string | null
  case_profiles?: string[]
}

const config = ref<ExperimentConfig | null>(null)
const mode = ref<'manifest' | 'single'>('manifest')
const expanded = ref(false)
const setupError = ref('')
const checking = ref(false)

// The server owns the execution mode; a valid file can still be previewed while it is unavailable.
const unavailable = computed(() => {
  if (!config.value) {
    return setupError.value
      ? t('Reconnect to the server and refresh to run.')
      : t('Reading configuration…')
  }

  return config.value.mode === 'disabled'
    ? t('Execution is disabled. Start the server in demo or model mode.')
    : ''
})
let generation = 0

// Import one bounded JSON file; retain only the latest selection.
async function importFile(file?: File) {
  if (busy.value) {
    return
  }

  // File reads may complete out of order. Only the newest selection may replace the preview.
  const current = ++generation
  task.value = null
  error.value = ''
  filename.value = file?.name || ''
  checking.value = !!file

  if (!file) {
    return
  }

  try {
    if (!file.name.toLowerCase().endsWith('.json') || file.size > 256 * 1024) {
      throw new Error(t('Choose a JSON task file of 256 KB or less'))
    }

    const parsed = parseTask(await file.text())
    if (current === generation) {
      task.value = parsed
    }
  } catch (e) {
    if (current === generation) {
      error.value =
        e instanceof SyntaxError
          ? t('Invalid JSON')
          : e instanceof Error
            ? e.message
            : t('Could not read the file')
    }
  } finally {
    if (current === generation) {
      checking.value = false
    }
  }
}

// Reject multi-file drops before a pending preview can replace the current error.
function choose(files: File[]) {
  if (files.length === 1) {
    void importFile(files[0])
    return
  }

  ++generation
  checking.value = false
  task.value = null
  filename.value = ''
  error.value = t('Import one task at a time')
}

// Save then dispatch; retain a retryable run if dispatch fails.
async function execute() {
  if (!task.value || busy.value || unavailable.value) {
    return
  }

  busy.value = true
  error.value = ''

  try {
    // Keep the saved ID even if queue delivery fails so the user can retry the same task.
    const saved = await request<Task>('/tasks', {
      method: 'POST',
      body: JSON.stringify(task.value),
    })

    try {
      await request(`/tasks/${saved.id}/dispatch`, { method: 'POST' })
    } catch {
      await router.push({ path: `/runs/${saved.id}`, query: { dispatch: 'failed' } })
      return
    }

    await router.push(`/runs/${saved.id}`)
  } catch (e) {
    error.value = e instanceof Error ? e.message : t('Could not start the task')
  } finally {
    busy.value = false
  }
}

// Read capabilities from the backend, never from imported data.
onMounted(async () => {
  try {
    config.value = await request('/experiments/config')
    await store.refresh()
  } catch (e) {
    setupError.value = e instanceof Error ? e.message : t('Could not load data')
  }
})
</script>

<template>
  <header class="page-title">
    <h1>{{ t('Experiment setup') }}</h1>
    <p>{{ t('Prepare your input and preview it before running.') }}</p>
  </header>
  <el-alert
    v-if="setupError"
    :title="setupError"
    type="error"
    :closable="false"
  />

  <div class="setup-grid">
    <section class="card import-card">
      <div class="card-heading">
        <h2>{{ t('Import task') }}</h2>
        <div
          class="segmented"
          role="group"
          :aria-label="t('Import task')"
        >
          <button
            type="button"
            :aria-pressed="mode === 'single'"
            @click="mode = 'single'"
          >
            {{ t('Single task') }}
          </button>
          <button
            type="button"
            :aria-pressed="mode === 'manifest'"
            @click="mode = 'manifest'"
          >
            {{ t('Multiple tasks') }}
          </button>
        </div>
      </div>
      <p class="mode-hint">
        {{
          mode === 'manifest'
            ? t(
                'Choose one task from the list or run the whole batch. Each task has its own review criteria.',
              )
            : t('Run one question with its source material and read the answer.')
        }}
      </p>

      <CaseImport
        v-show="mode === 'manifest'"
        :profiles="config?.case_profiles ?? []"
        :unavailable="unavailable"
      />

      <section
        v-show="mode === 'single'"
        class="import-body"
      >
        <FileImport
          :title="t('Drop your task file here')"
          :limit="t('One JSON file · Up to 256 KB')"
          :filename="filename"
          :disabled="busy"
          @files="choose"
        />
        <p
          v-if="error"
          role="alert"
        >
          {{ error }}
        </p>

        <template v-if="task">
          <p class="file-meta">{{ t('File validated') }}</p>
          <h3>{{ task.title }}</h3>
          <h4>{{ t('Task goal') }}</h4>
          <pre>{{ task.prompt }}</pre>
          <h4>{{ t('Source material') }}</h4>
          <pre>{{ task.document || t('No reference material') }}</pre>
        </template>

        <div
          v-if="!task"
          class="sample-prompt"
        >
          <span>{{ t('Need a sample file?') }}</span>
          <a
            class="example-link"
            href="/example-agent-task.json"
            download
          >
            {{ t('Download agent task example') }}
          </a>
        </div>

        <RunAction
          :label="t('Run task')"
          :ready="!!task"
          :invalid="!!error"
          :checking="checking"
          :busy="busy"
          :unavailable="unavailable"
          @run="execute"
        />
      </section>
    </section>

    <section class="card environment">
      <h2>{{ t('Run configuration') }}</h2>
      <p class="caption">{{ t('Execution mode') }}</p>
      <strong class="model-name">
        {{
          config
            ? config.mode === 'demo'
              ? t('Workflow demo')
              : config.mode === 'disabled'
                ? t('Model disabled')
                : config.model || config.mode
            : t('Reading configuration…')
        }}
      </strong>

      <div class="environment-controls">
        <p class="caption">{{ t('Protection settings') }}</p>
        <ul v-if="config && config.mode !== 'disabled'">
          <li
            v-for="(entry, index) in config.mode === 'deepseek'
              ? ['Communication checks', 'Tool authorization', 'Execution isolation']
              : ['Communication checks']"
            :key="entry"
          >
            <span class="layer-tag">L{{ index + 1 }}</span>
            {{ t(entry) }}
          </li>
        </ul>
        <p v-else>{{ config ? t('Model disabled') : t('Reading configuration…') }}</p>
      </div>
    </section>
  </div>

  <section class="history">
    <div class="card-heading">
      <h2>{{ t('Recent runs') }}</h2>
      <button
        v-if="store.items.length > 4"
        class="text-action"
        :aria-expanded="expanded"
        @click="expanded = !expanded"
      >
        {{ expanded ? t('Show fewer') : t('View all runs') }}
      </button>
    </div>

    <div class="history-list">
      <p
        v-if="!store.items.length"
        class="muted"
      >
        {{ setupError ? t('Run history is unavailable.') : t('Your first run will appear here.') }}
      </p>
      <RouterLink
        v-for="item in expanded ? store.items : store.items.slice(0, 4)"
        :key="item.id"
        class="run-row"
        :to="`/runs/${item.id}`"
      >
        <span
          class="run-icon"
          aria-hidden="true"
        >
          ≡
        </span>
        <strong>{{ item.title }}</strong>
        <time :datetime="item.created_at">
          {{
            new Date(item.created_at).toLocaleString(languageTag, {
              month: 'short',
              day: 'numeric',
              hour: '2-digit',
              minute: '2-digit',
            })
          }}
        </time>
        <span
          class="run-status"
          :data-status="item.status"
        >
          {{ statusLabel(item.status) }}
        </span>
        <span class="row-next">
          {{ t('Open run') }}
          <span aria-hidden="true">›</span>
        </span>
      </RouterLink>
    </div>
  </section>
</template>
