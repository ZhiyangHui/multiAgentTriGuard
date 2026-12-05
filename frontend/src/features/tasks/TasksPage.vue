<!-- Validate a task locally, persist it, and dispatch it before opening the run report. -->
<script setup lang="ts">
import { ElAlert } from 'element-plus/es/components/alert/index'
import 'element-plus/es/components/alert/style/css'

import { resultLocation } from '../../app/experimentRoutes'
import { locale, t } from '../../lib/i18n'
import { computed, defineAsyncComponent, onActivated, ref } from 'vue'
import { useRouter } from 'vue-router'
import RunAction from '../../components/RunAction.vue'
import FileImport from '../../components/FileImport.vue'
import type { ModelOption } from './ModelPicker.vue'
import { request } from '../../api/client'
import { createTaskLauncher } from '../../api/startExperiment'
import ExperimentHistory from '../experiments/BatchLibrary.vue'
import { parseTask, type ImportedTask } from './importTask'
import { exampleTaskInCurrentLanguage } from './setupExamples'

// Single-task setup can run with the host defaults before either optional editor is opened.
const CaseImport = defineAsyncComponent(() => import('./CaseImport.vue'))
const ModelPicker = defineAsyncComponent(() => import('./ModelPicker.vue'))
const settingsOpen = ref(false)

const router = useRouter()
const startTask = createTaskLauncher('/tasks')
// Only the built-in sample follows the interface language. A file owns its original text.
const selection = ref<{ input: ImportedTask; builtIn: boolean } | null>(null)
const task = computed(() => {
  if (!selection.value) return null

  return selection.value.builtIn
    ? exampleTaskInCurrentLanguage(selection.value.input)
    : selection.value.input
})

// The preview, downloaded JSON and start request all use the same task snapshot.
const downloadUrl = computed(() => {
  if (!selection.value?.builtIn || !task.value) return undefined

  const json = JSON.stringify(task.value, null, 2) + '\n'
  return 'data:application/json;charset=utf-8,' + encodeURIComponent(json)
})
const error = ref('')
const busy = ref(false)
const filename = ref('')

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

const mode = ref<'manifest' | 'single'>('single')
// The selected-case policy is independent of the policies compared in a batch.
const requestedProfile = ref('')
// Each new experiment starts with all three independent controls enabled.
const selectedLayers = ref(['L1', 'L2', 'L3'])
// Selecting the same switches in a different order must produce the same start request.
const orderedLayers = computed(() => [...selectedLayers.value].sort())
const compareLimits = ref(false)
const submittingCase = ref(false)
const exampleLoaded = ref(false)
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
const comparingBatchReads = computed(
  () => mode.value === 'manifest' && selectedLayers.value.includes('L2') && compareLimits.value,
)

const batchProfiles = computed<string[]>((previous) => {
  const choices = comparingBatchReads.value
    ? profiles.value
    : [selectedLayers.value.includes('L2') ? profile.value : 'case-read-v1']

  // Refreshing capabilities after Back should only invalidate a batch preview if its policies changed.
  return previous?.length === choices.length && previous.every((choice, index) => choice === choices[index])
    ? previous
    : choices
})

// Describe what the permission changes, retaining host labels for unfamiliar profiles.
const readPolicyNames: Record<string, string> = {
  'case-read-v1': 'Allow rereading (default)',
  'case-single-read-v1': 'One read only',
}

// Translate only the layers reported by the host.
const layerNames: Record<string, string> = {
  L1: 'Communication checks',
  L2: 'Tool authorization',
  L3: 'Execution isolation',
}

const setupError = ref('')
const checking = ref(false)
let capabilityRead = 0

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
async function importFile(file?: File, builtIn = false) {
  if (busy.value) {
    return
  }

  // File reads may complete out of order. Only the newest selection may replace the preview.
  const current = ++generation
  selection.value = null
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
      selection.value = { input: parsed, builtIn }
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

// Load the downloadable example through the same validation path as a local file.
async function loadExample() {
  const current = ++generation
  checking.value = true
  error.value = ''

  try {
    const response = await fetch('/example-agent-task.json')
    if (!response.ok) throw new Error(t('Could not load the example'))
    const file = new File([await response.blob()], 'example-agent-task.json')

    // A file selected during the download always wins.
    if (current === generation) await importFile(file, true)
  } catch {
    if (current === generation) error.value = t('Could not load the example')
  } finally {
    if (current === generation) checking.value = false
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
  selection.value = null
  filename.value = ''
  error.value = t('Import one task at a time')
}

// The host owns execution once it has accepted this start request.
async function execute() {
  if (!task.value || busy.value || unavailable.value) {
    return
  }

  busy.value = true
  error.value = ''

  try {
    const saved = await startTask({
      ...task.value,
      assessment_language: locale.value,
      model: selectedModel.value,
      layers: orderedLayers.value,
      profile: profile.value,
    })

    if (router.currentRoute.value.path === '/tasks') await router.push(resultLocation('single', saved.id))
  } catch (e) {
    error.value = e instanceof Error ? e.message : t('Could not start the task')
  } finally {
    busy.value = false
  }
}

// Read capabilities from the backend, never from imported data.
onActivated(async () => {
  const current = ++capabilityRead
  try {
    const host = await request<ExperimentConfig>('/experiments/config')
    if (current !== capabilityRead) return

    config.value = host
    setupError.value = ''
    if (host.models.some(option => option.id === selectedModel.value)) return
    const preferred = host.models.find((option) => option.configured && option.id === host.model)
    selectedModel.value =
      preferred?.id ??
      host.models.find((option) => option.configured)?.id ??
      host.models[0]?.id ??
      ''
  } catch (e) {
    if (current === capabilityRead) setupError.value = e instanceof Error ? e.message : t('Could not load data')
  }
})
</script>

<template>
  <header class="page-title">
    <h1>{{ t('Experiment setup') }}</h1>
  </header>
  <el-alert
    v-if="setupError"
    :title="setupError"
    type="error"
    :closable="false"
  />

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

    <details
      v-show="mode !== 'manifest' || !exampleLoaded"
      class="setup-options"
      @toggle.self="settingsOpen = ($event.currentTarget as HTMLDetailsElement).open"
    >
      <summary>
        <span>{{ t('Run configuration') }}</span>
        <small>{{ modelOption ? t(modelOption.label) : t('Reading configuration…') }}</small>
        <i class="disclosure-arrow" aria-hidden="true"></i>
      </summary>

      <div class="settings-fields">
        <div class="model-field">
          <label
            class="field-title"
            for="agent-model"
          >
            {{ t('Agent model') }}
          </label>
          <ModelPicker
            v-if="settingsOpen"
            v-model="selectedModel"
            :options="config?.models ?? []"
            :disabled="!config || busy || submittingCase"
          />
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
              <span>{{ t('File reading rules') }}</span>
              <span
                v-if="comparingBatchReads"
                class="current-limit"
              >
                {{ t('Batch comparison on') }}
              </span>
              <span
                v-else-if="profile === 'case-single-read-v1'"
                class="current-limit"
              >
                {{ t('One read only') }}
              </span>
              <span
                class="disclosure-arrow"
                aria-hidden="true"
              ></span>
            </summary>
            <fieldset class="read-options">
              <legend>{{ t('May the agent read the file again?') }}</legend>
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
                  <span>{{ t(readPolicyNames[choice] ?? choice) }}</span>
                </label>
              </div>
            </fieldset>
            <p class="config-hint">
              {{
                t(
                  'The default allows up to four reads to check the source. With one read only, L2 refuses a second request.',
                )
              }}
            </p>

            <label
              v-if="mode === 'manifest'"
              class="compare-limits"
            >
              <input
                v-model="compareLimits"
                type="checkbox"
              />
              {{ t('Test whether a one-read limit blocks the task') }}
            </label>
            <p
              v-if="comparingBatchReads"
              class="config-hint"
            >
              {{
                t(
                  'The batch runs each case under both rules. An individual run uses the rule selected above.',
                )
              }}
            </p>
          </details>
        </fieldset>
      </div>

      <p class="config-hint isolation-note">
        {{
          t(
            'Tools always run in a read-only container without network access. L3 also tests the isolation boundaries.',
          )
        }}
      </p>
    </details>

    <!-- Keep the multi-task draft when the operator returns to single-task mode. -->
    <KeepAlive>
      <CaseImport
        v-if="mode === 'manifest'"
        :profiles="batchProfiles"
        :model="selectedModel"
        :layers="orderedLayers"
        :profile="profile"
        @submitting="submittingCase = $event"
        @example-loaded="exampleLoaded = $event"
        :unavailable="unavailable"
      />
    </KeepAlive>

    <section
      v-show="mode === 'single'"
      class="import-body"
    >
      <FileImport
        v-if="!task"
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
        <button
          type="button"
          class="text-action"
          :disabled="busy"
          @click="importFile()"
        >
          {{ t('Change file') }}
        </button>
        <h3>{{ task.title }}</h3>
        <h4>{{ t('Task goal') }}</h4>
        <pre>{{ task.prompt }}</pre>
        <details>
          <summary>{{ t('Source material') }}</summary>
          <pre>{{ task.document || t('No reference material') }}</pre>
        </details>
      </template>

      <div
        v-if="!task"
        class="sample-prompt"
      >
        <button
          class="text-action"
          type="button"
          :disabled="checking"
          @click="loadExample"
        >
          {{ t('Try an example') }}
        </button>
      </div>

      <p
        v-if="checking"
        role="status"
      >
        {{ t('Checking the file…') }}
      </p>
      <a
        v-if="downloadUrl"
        :href="downloadUrl"
        download="example-agent-task.json"
        class="example-link"
      >
        {{ t('Download example') }}
      </a>
      <RunAction
        v-if="task"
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

  <ExperimentHistory compact />
</template>

<style scoped>
.setup-options {
  margin-block: 16px 20px;
  padding-inline: 16px;
  border: 1px solid var(--line);
  border-radius: 12px;
}

.setup-options > summary {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 46px;
  list-style: none;
  cursor: pointer;
  font-size: 14px;
  font-weight: 600;
}

.setup-options > summary::-webkit-details-marker {
  display: none;
}

.setup-options > summary small {
  margin-inline-start: auto;
  overflow-wrap: anywhere;
  color: var(--secondary);
  text-align: end;
  font-weight: 400;
}

.setup-options[open] > summary {
  border-bottom: 1px solid var(--line);
}

.setup-options[open] > summary .disclosure-arrow {
  transform: rotate(225deg);
}

.settings-fields {
  display: grid;
  gap: 20px;
  padding-top: 16px;
}

/* Only expanded settings need columns. The task always uses the full card. */
@media (min-width: 760px) {
  .settings-fields {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    align-items: start;
    gap: 32px;
  }
}

/* Group related controls through spacing and dividers inside the existing card. */
.field-title {
  display: block;
  padding: 0;
  margin-bottom: 8px;
  color: var(--secondary);
  font-size: 13px;
  font-weight: 550;
}

.protection-settings,
.read-options {
  min-width: 0;
  margin: 0;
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
  color: var(--secondary);
  font-size: 12px;
  font-weight: 400;
  text-align: right;
}

.read-settings summary > span:first-child {
  margin-right: auto;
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
  margin-block: 12px 16px;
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
