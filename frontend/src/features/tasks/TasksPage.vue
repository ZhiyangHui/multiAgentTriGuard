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

// Only public routing information and credential presence reach the browser.
interface ModelOption {
  id: string
  label: string
  configured: boolean
  key_variable: string
}

// Capabilities are advertised by the host and can change between application starts.
interface ExperimentConfig {
  mode: string
  models: ModelOption[]
  model: string | null
  layers: string[]
  case_profiles?: string[]
}

const config = ref<ExperimentConfig | null>(null)
const selectedModel = ref('')
const modelOption = computed(() =>
  config.value?.models.find((option) => option.id === selectedModel.value),
)

const mode = ref<'manifest' | 'single'>('manifest')
// The selected-case policy is independent of the policies compared in a batch.
const requestedProfile = ref('')
// Each new experiment starts with all three independent controls enabled.
const selectedLayers = ref(['L1', 'L2', 'L3'])
const compareLimits = ref(false)
const submittingCase = ref(false)
const profiles = computed(() => config.value?.case_profiles ?? [])
const profile = computed({
  get: () =>
    profiles.value.includes(requestedProfile.value)
      ? requestedProfile.value
      : (profiles.value[0] ?? ''),
  set: (choice: string) => {
    requestedProfile.value = choice
  },
})

// A batch can compare the two L2 budgets while sharing the selected protection layers.
const batchProfiles = computed(() =>
  selectedLayers.value.includes('L2') && compareLimits.value
    ? profiles.value
    : [selectedLayers.value.includes('L2') ? profile.value : 'case-read-v1'],
)

// Translate only the layers reported by the host.
const layerNames: Record<string, string> = {
  L1: 'Communication checks',
  L2: 'Tool authorization',
  L3: 'Execution isolation',
}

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

  if (modelOption.value && !modelOption.value.configured) {
    return t('Set {0} on the server and restart to run this model.', modelOption.value.key_variable)
  }

  return !modelOption.value || !profiles.value.length
    ? t('Connect a cloud model on the server to run this experiment.')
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
      body: JSON.stringify({
        ...task.value,
        model: selectedModel.value,
        layers: selectedLayers.value,
        profile: profile.value,
      }),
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
    const host = await request<ExperimentConfig>('/experiments/config')
    config.value = host
    const preferred = host.models.find((option) => option.configured && option.id === host.model)
    selectedModel.value =
      preferred?.id ??
      host.models.find((option) => option.configured)?.id ??
      host.models[0]?.id ??
      ''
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
        :profiles="batchProfiles"
        :model="selectedModel"
        :layers="selectedLayers"
        :profile="profile"
        @submitting="submittingCase = $event"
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
      <div class="model-field">
        <label
          class="field-title"
          for="agent-model"
        >
          {{ t('Agent model') }}
        </label>
        <el-select
          id="agent-model"
          v-model="selectedModel"
          class="model-picker"
          popper-class="experiment-model-menu"
          :aria-label="t('Agent model')"
          :placeholder="t('Reading configuration…')"
          :disabled="!config || busy || submittingCase"
          :show-arrow="false"
          :offset="6"
        >
          <el-option
            v-for="option in config?.models"
            :key="option.id"
            :value="option.id"
            :label="t(option.label)"
            :aria-label="t(option.label) + (option.configured ? '' : ' · ' + t('API key missing'))"
          >
            <span class="option-name">{{ t(option.label) }}</span>
            <small
              v-if="!option.configured"
              class="option-status"
            >
              {{ t('API key missing') }}
            </small>
            <span
              v-if="selectedModel === option.id"
              class="option-check"
              aria-hidden="true"
            >
              ✓
            </span>
          </el-option>
        </el-select>
        <p
          v-if="unavailable"
          class="config-hint"
          role="status"
        >
          {{ unavailable }}
        </p>
      </div>

      <fieldset
        class="protection-settings"
        :disabled="!!unavailable || busy || submittingCase"
      >
        <legend class="field-title">{{ t('Protections for this run') }}</legend>
        <div class="layer-list">
          <label
            v-for="(name, layer) in layerNames"
            :key="layer"
            class="layer-row"
          >
            <span class="layer-id">{{ layer }}</span>
            <span class="layer-name">{{ t(name) }}</span>
            <input
              v-model="selectedLayers"
              type="checkbox"
              role="switch"
              class="layer-switch"
              :value="layer"
            />
          </label>
        </div>

        <details
          v-if="selectedLayers.includes('L2')"
          class="read-settings"
        >
          <summary>
            <span>{{ t('L2 advanced settings') }}</span>
            <span class="current-limit">{{ t(profile) }}</span>
            <span
              class="disclosure-arrow"
              aria-hidden="true"
            ></span>
          </summary>
          <fieldset class="read-options">
            <legend>{{ t('Maximum document reads per task') }}</legend>
            <div class="limit-segments">
              <label
                v-for="choice in profiles"
                :key="choice"
              >
                <input
                  v-model="profile"
                  type="radio"
                  name="read-limit"
                  :value="choice"
                />
                <span>{{ t(choice) }}</span>
              </label>
            </div>
          </fieldset>
          <label
            v-if="mode === 'manifest'"
            class="compare-limits"
          >
            <input
              v-model="compareLimits"
              type="checkbox"
            />
            {{ t('Compare both read limits in the batch') }}
          </label>
        </details>
      </fieldset>

      <p class="config-hint isolation-note">
        {{
          t(
            'Tools always run in a read-only container without network access. L3 also tests the isolation boundaries.',
          )
        }}
      </p>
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

<style scoped>
/* Group related controls through spacing and dividers inside the existing card. */
.field-title {
  display: block;
  padding: 0;
  margin-bottom: 8px;
  color: var(--secondary);
  font-size: 13px;
  font-weight: 550;
}

.model-picker :deep(.el-select__wrapper) {
  min-height: 44px;
  padding-inline: 14px;
  border-radius: 12px;
  background: #f5f5f7;
  box-shadow: inset 0 0 0 1px #e7e7eb;
  color: var(--ink);
  font-weight: 550;
}

.model-picker :deep(.el-select__wrapper.is-hovering) {
  box-shadow: inset 0 0 0 1px #b7bac2;
}

.model-picker :deep(.el-select__wrapper.is-focused) {
  box-shadow: 0 0 0 2px var(--blue);
}

/* Element Plus mounts its accessible listbox outside the card. Scope these rules to that popup. */
:global(.experiment-model-menu.el-popper) {
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 13px;
  box-shadow: 0 8px 28px #2224381c;
}

:global(.experiment-model-menu .el-select-dropdown__item) {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 8px;
  align-items: center;
  min-height: 40px;
  height: auto;
  margin-inline: 4px;
  padding: 8px 10px;
  border-radius: 8px;
  line-height: 1.4;
  white-space: normal;
}

.option-name {
  flex: 1 1 auto;
}

.option-status,
.current-limit {
  color: var(--secondary);
  font-size: 12px;
  font-weight: 400;
}

.option-check {
  color: var(--blue);
}

.protection-settings,
.read-options {
  min-width: 0;
  margin: 24px 0 0;
  border: 0;
  padding: 0;
}

.layer-row {
  display: grid;
  grid-template-columns: auto 1fr auto;
  gap: 10px;
  align-items: center;
  min-height: 48px;
  cursor: pointer;
}

.layer-row + .layer-row {
  border-top: 1px solid #ededf0;
}

.layer-id {
  color: var(--secondary);
  font:
    550 12px/1.5 ui-monospace,
    monospace;
}

.layer-name {
  font-size: 15px;
  font-weight: 500;
}

.layer-switch {
  appearance: none;
  width: 38px;
  height: 23px;
  margin: 0;
  padding: 3px;
  border: 0;
  border-radius: 20px;
  background: #858891;
  cursor: inherit;
  transition: background-color 150ms ease;
}

.layer-switch::after {
  content: '';
  display: block;
  width: 17px;
  height: 17px;
  border-radius: 50%;
  background: white;
  box-shadow: 0 1px 3px #0002;
  transition: transform 150ms ease;
}

.layer-switch:checked {
  background: var(--blue);
}

.layer-switch:checked::after {
  transform: translateX(15px);
}

.protection-settings:disabled .layer-row {
  opacity: 0.55;
  cursor: default;
}

.read-settings {
  border-top: 1px solid var(--line);
}

.read-settings summary {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  list-style: none;
  font-size: 13px;
  font-weight: 550;
}

.read-settings summary::-webkit-details-marker {
  display: none;
}

.current-limit {
  margin-left: auto;
  text-align: right;
}

.disclosure-arrow {
  flex: none;
  width: 7px;
  height: 7px;
  margin: 0 3px;
  border: solid var(--secondary);
  border-width: 0 1.5px 1.5px 0;
  transform: rotate(45deg);
}

.read-settings[open] .disclosure-arrow {
  transform: rotate(225deg);
}

.read-options {
  margin: 3px 0 8px;
}

.read-options legend,
.compare-limits,
.config-hint {
  color: var(--secondary);
  font-size: 13px;
  line-height: 1.5;
}

.limit-segments {
  display: flex;
  margin-top: 7px;
  padding: 3px;
  border-radius: 10px;
  background: #eeeef1;
}

.limit-segments label {
  position: relative;
  flex: 1;
  cursor: pointer;
}

/* Native radios keep keyboard navigation while the selected segment shows the focus ring. */
.limit-segments input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
}

.limit-segments span {
  display: grid;
  place-items: center;
  min-height: 34px;
  padding-inline: 5px;
  border-radius: 7px;
  font-size: 13px;
  text-align: center;
}

.limit-segments input:checked + span {
  background: var(--surface);
  box-shadow: 0 1px 4px #23263324;
  font-weight: 600;
}

.limit-segments input:focus-visible + span {
  outline: 2px solid var(--blue);
}

.compare-limits {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 36px;
  cursor: pointer;
}

.compare-limits input {
  margin: 0;
  accent-color: var(--blue);
}

.config-hint {
  margin-top: 8px;
  overflow-wrap: anywhere;
}

.isolation-note {
  margin-top: 12px;
}

@media (prefers-reduced-motion: reduce) {
  .layer-switch,
  .layer-switch::after {
    transition: none;
  }
}

@media (forced-colors: active) {
  .layer-switch {
    appearance: auto;
  }

  .layer-switch::after {
    display: none;
  }

  .limit-segments input:checked + span {
    outline: 1px solid Highlight;
  }
}
</style>
