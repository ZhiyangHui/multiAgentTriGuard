<!-- Validate a task locally, persist it, and dispatch it before opening the run report. -->
<script setup lang="ts">
import { ElAlert } from 'element-plus/es/components/alert/index'
import 'element-plus/es/components/alert/style/css'

import { resultLocation } from '../../app/experimentRoutes'
import { locale, t } from '../../lib/i18n'
import { computed, defineAsyncComponent, nextTick, onActivated, ref } from 'vue'
import { useRouter } from 'vue-router'
import RunAction from '../../components/RunAction.vue'
import { agentRoleLabels, modelOverrides, type AgentModels, type AgentRole } from '../../lib/agentModels'
import ReferenceFiles from './ReferenceFiles.vue'
import TaskStartChoices from './SingleTaskStart.vue'
import { meetingFiles, meetingQuestion, prepareMeetingFiles } from './meetingStarter'
import TaskGoalInput from './TaskGoalInput.vue'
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

// Use the route for navigation while keeping imported drafts in this tab's cached setup form.
type SetupMode = 'single' | 'manifest' | 'compare'
// The address keeps the selected path when a user refreshes or navigates back.
type SetupEntry = 'start' | 'example' | 'write'
const props = withDefaults(defineProps<{ mode?: SetupMode; entry?: SetupEntry }>(), {
  mode: 'single',
  entry: 'start',
})
const comparisonOnly = computed(() => props.mode === 'compare')

// Each checkbox represents an entire run configuration, independent of the other checkboxes.
const combinationGroups = [
  { label: 'Control group', arms: ['Baseline'] },
  { label: 'One layer', arms: ['L1', 'L2', 'L3'] },
  { label: 'Two layers', arms: ['L1+L2', 'L1+L3', 'L2+L3'] },
  { label: 'Three layers', arms: ['L1+L2+L3'] },
]
const availableArms = combinationGroups.flatMap(group => group.arms)
const selectedArms = ref(['L1', 'L2'])

const meetingReceipts: string[] = []
const stepTitle = ref<HTMLElement>()

// Move keyboard and screen reader focus to the newly opened task.
async function openEntry(entry: SetupEntry) {
  const query = { ...router.currentRoute.value.query, entry: entry === 'start' ? undefined : entry }
  await router.push({ path: '/tasks', query })
  launchError.value = ''
  await nextTick()
  stepTitle.value?.focus()
}

const router = useRouter()

// Retain unrelated query settings and make the Back button restore the previous mode.
function selectMode(next: SetupMode) {
  if (next === props.mode) return

  const query = { ...router.currentRoute.value.query, entry: undefined, mode: next === 'single' ? undefined : next }
  void router.push({ path: '/tasks', query })
}

const startTask = createTaskLauncher('/tasks')
// Only the built-in sample follows the interface language. A file owns its original text.
const selection = ref<{ input: ImportedTask; builtIn: boolean } | null>(null)
const editedGoal = ref<string | null>(null)
const referenceIds = ref<string[]>([])
const uploading = ref(false)
const meetingDelivery = ref(false)

// An imported brief supplies the initial goal. Edits and attachments belong to this draft.
const definition = computed(() => selection.value?.builtIn
  ? exampleTaskInCurrentLanguage(selection.value.input)
  : selection.value?.input)
const goal = computed({
  get: () => editedGoal.value ?? definition.value?.prompt ?? '',
  set: (value: string) => { editedGoal.value = value },
})
const task = computed<ImportedTask | null>(() => {
  const prompt = goal.value.trim()
  if (!prompt) return null

  return {
    title: definition.value?.title || [...prompt].slice(0, 140).join(''),
    prompt,
    document: definition.value?.document ?? '',
    ...(referenceIds.value.length ? { pdf_ids: referenceIds.value } : {}),
    ...(referenceIds.value.length && meetingDelivery.value ? { meeting_delivery: true as const } : {}),
  }
})

// The preview, downloaded JSON and start request all use the same task snapshot.
const downloadUrl = computed(() => {
  if (!selection.value?.builtIn || !task.value) return undefined

  const json = JSON.stringify(definition.value, null, 2) + '\n'
  return 'data:application/json;charset=utf-8,' + encodeURIComponent(json)
})
const error = ref('')
const launchError = ref('')
const busy = ref(false)
const filename = ref('')

// Capabilities are advertised by the host and can change between application starts.
interface ExperimentConfig {
  mode: string
  models: ModelOption[]
  model: string | null
  layers: string[]
  read_limits?: Record<string, number>
  case_profiles?: string[]
}

const config = ref<ExperimentConfig | null>(null)
const selectedModel = ref('')
const customizeModels = ref(false)
const roleChoices = ref<AgentModels>({})
const activeRoles = computed<AgentRole[]>(() => props.mode !== 'single'
  ? ['executor', 'reporter', 'planner']
  : ['executor', 'reporter'])

// Switching back to the shared model excludes every override from the next start.
const roleModels = computed(() => customizeModels.value
  ? modelOverrides(roleChoices.value, selectedModel.value, activeRoles.value)
  : undefined)
const modelOption = computed(() =>
  config.value?.models.find((option) => option.id === selectedModel.value),
)

// The selected-case policy is independent of the policies compared in a batch.
const requestedReads = ref<number | string>()
// Each new experiment starts with all three independent controls enabled.
const selectedLayers = ref(['L1', 'L2', 'L3'])
// Selecting the same switches in a different order must produce the same start request.
const orderedLayers = computed(() => [...selectedLayers.value].sort())
const compareLimits = ref(false)
const submittingCase = ref(false)
const exampleLoaded = ref(false)
const standardProfile = 'case-read-v1'
const oneReadProfile = 'case-single-read-v1'
const defaultReadCount = 4

// Older hosts advertise the two original profiles by name. An explicit empty map means neither is available.
const readLimits = computed<Record<string, number>>(() => {
  const host = config.value
  if (host?.read_limits) return host.read_limits

  const limits: Record<string, number> = {}
  if (host?.case_profiles?.includes(standardProfile)) limits[standardProfile] = defaultReadCount
  if (host?.case_profiles?.includes(oneReadProfile)) limits[oneReadProfile] = 1
  return limits
})

// The editor has a usable range before connecting. Only an advertised profile may reach the launch request.
const maxReads = computed(() => Math.max(0, ...Object.values(readLimits.value)) || defaultReadCount)

// The comparison offers exact host policies. Older hosts can advertise only one and four reads.
const comparisonReadCounts = computed(() => {
  if (!config.value) {
    return Array.from({ length: defaultReadCount }, (_, index) => index + 1)
  }

  return [...new Set(Object.values(readLimits.value))].sort((left, right) => left - right)
})

// Leave an empty or fractional input visible so the operator can correct it before launching.
const readCount = computed({
  get: () => requestedReads.value ?? readLimits.value[standardProfile] ?? maxReads.value,
  set: (value: number | string) => { requestedReads.value = value },
})
const selectedReadProfile = computed(() =>
  Object.keys(readLimits.value).find(key => readLimits.value[key] === readCount.value),
)
// A comparison shares one read allowance across just the arms that enable L2.
const usesReadLimit = computed(() => comparisonOnly.value
  ? selectedArms.value.some(arm => arm.split('+').includes('L2'))
  : selectedLayers.value.includes('L2'))
const profile = computed(() => usesReadLimit.value ? selectedReadProfile.value : standardProfile)
const readError = computed(() => {
  if (!usesReadLimit.value) return ''

  const count = readCount.value
  if (typeof count !== 'number' || !Number.isInteger(count) || count < 1 || count > maxReads.value) {
    return t('Enter a whole number from 1 to {0}.', maxReads.value)
  }

  if (Object.keys(readLimits.value).length && !selectedReadProfile.value) {
    return t('This server supports these read counts: {0}.', Object.values(readLimits.value).sort((a, b) => a - b).join(', '))
  }
  return ''
})

// Keep a two-way comparison whatever limit is entered. Selecting one read compares it with the default.
const comparisonProfile = computed(() => profile.value === oneReadProfile ? standardProfile : oneReadProfile)
const comparingBatchReads = computed(
  () => props.mode === 'manifest' && selectedLayers.value.includes('L2') && compareLimits.value,
)
const batchProfiles = computed<string[]>((previous) => {
  if (!profile.value) return []
  const choices = comparingBatchReads.value
    ? [profile.value, comparisonProfile.value].sort((a, b) => readLimits.value[b] - readLimits.value[a])
    : [profile.value]

  // Refreshing host capabilities must not discard a preview of an unchanged experiment.
  return previous?.length === choices.length && previous.every((choice, index) => choice === choices[index])
    ? previous
    : choices
})

// Keep the experiment IDs visible beside the action each independent switch controls.
const protections = [
  {
    id: 'L1',
    title: 'Check messages',
    description: 'Checks documents and agent messages for instructions to ignore the task rules.',
  },
  {
    id: 'L2',
    title: 'Check file access',
    description: 'Before a tool reads a file, check that the agent may read it and has reads left.',
  },
  {
    id: 'L3',
    title: 'Verify tool isolation',
    description: 'Tools always run offline in a read-only environment. This switch tests those limits at startup.',
  },
] as const

// The single-layer choices use the same names as the individual switches in Run configuration.
const layerTitles = new Map<string, string>(protections.map(layer => [layer.id, layer.title]))

const setupError = ref('')
const checking = ref(false)
const loadingConfig = ref(false)
let capabilityRead = 0

// The server owns the execution mode; a valid file can still be previewed while it is unavailable.
const unavailable = computed(() => {
  if (!config.value) {
    return setupError.value
      ? t('Connect to the server before starting the run.')
      : t('Reading configuration…')
  }

  for (const id of Object.values(roleModels.value ?? {})) {
    const route = config.value.models.find(option => option.id === id)
    if (!route?.configured) return t('The selected route is unavailable: {0}', id)
  }

  if (modelOption.value && !modelOption.value.configured) {
    return t('Set {0} on the server and restart to run this model.', modelOption.value.key_variable)
  }

  if (!modelOption.value) return t('Connect a cloud model on the server to run this experiment.')

  // A valid draft still needs a host policy, including the baseline used when L2 is off.
  if (!Object.keys(readLimits.value).length
    || (profile.value && readLimits.value[profile.value] === undefined)
    || (comparingBatchReads.value && readLimits.value[comparisonProfile.value] === undefined)) {
    return t('The server does not offer the selected reading policy.')
  }
  return ''
})
// An invalid read count blocks launching, but leaves the L2 controls available for correction.
const runUnavailable = computed(() => {
  if (props.mode === 'single' && props.entry === 'write' && definition.value?.document && referenceIds.value.length > 2) {
    return t('The JSON reference counts toward the three-file limit')
  }
  return unavailable.value || readError.value
})
let generation = 0

// Import one bounded JSON file; retain only the latest selection.
async function importFile(file?: File, builtIn = false) {
  if (busy.value) {
    return
  }

  // File reads may complete out of order. Only the newest selection may replace the preview.
  const current = ++generation
  error.value = ''
  checking.value = !!file

  if (!file) {
    selection.value = null
    editedGoal.value = null
    filename.value = ''
    meetingDelivery.value = false
    return
  }

  try {
    let parsed: ImportedTask
    if (file.name.toLowerCase().endsWith('.pdf')) {
      if (file.size > 4 * 1024 * 1024) throw new Error(t('File exceeds 4 MB'))
      const { prompt } = await request<{ prompt: string }>('/pdfs/task-brief', {
        method: 'POST', headers: { 'Content-Type': 'application/pdf' }, body: file,
      })
      parsed = { title: file.name.slice(0, 160), prompt, document: '' }
    } else {
      if (!file.name.toLowerCase().endsWith('.json') || file.size > 256 * 1024) {
        throw new Error(t('Choose a JSON task file of 256 KB or less'))
      }
      parsed = parseTask(await file.text())
    }

    // Keep the current goal and attachments intact until a replacement has passed validation.
    if (current === generation) {
      selection.value = { input: parsed, builtIn }
      filename.value = file.name
      editedGoal.value = null
      meetingDelivery.value = false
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
  error.value = t('Import one task at a time')
}

// An attachment change invalidates any permission tied to the previous set of documents.
function setReferences(ids: string[]) {
  referenceIds.value = ids
  meetingDelivery.value = false
}

// The host owns execution once it has accepted this start request.
async function execute() {
  const example = props.entry === 'example'
  const input = example
    ? { title: t('Meeting change'), prompt: t(meetingQuestion), document: '' }
    : task.value

  if (!input || props.entry === 'start' || checking.value || uploading.value || busy.value || runUnavailable.value) {
    return
  }

  busy.value = true
  launchError.value = ''

  try {
    // Opening the example is free. Only an explicit run registers its real PDFs and starts the model.
    const documents = example ? { pdf_ids: await prepareMeetingFiles(meetingReceipts) } : {}
    const saved = await startTask({
      ...input,
      ...documents,
      assessment_language: locale.value,
      model: selectedModel.value,
      agent_models: roleModels.value,
      layers: orderedLayers.value,
      profile: profile.value,
    })

    if (router.currentRoute.value.path === '/tasks') await router.push(resultLocation('single', saved.id))
  } catch (e) {
    launchError.value = e instanceof Error ? t(e.message) : t('Could not start the task')
  } finally {
    busy.value = false
  }
}

// Read capabilities from the backend, never from imported data.
async function loadCapabilities() {
  const current = ++capabilityRead
  loadingConfig.value = true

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
    if (current !== capabilityRead) return

    config.value = null
    setupError.value = e instanceof Error ? e.message : t('Could not load data')
  } finally {
    if (current === capabilityRead) loadingConfig.value = false
  }
}

// Reopening configuration also recovers tabs that were open through a backend restart or upgrade.
function toggleSettings(event: Event) {
  settingsOpen.value = (event.currentTarget as HTMLDetailsElement).open
  if (settingsOpen.value && !loadingConfig.value && !config.value?.read_limits) {
    void loadCapabilities()
  }
}

onActivated(loadCapabilities)
</script>

<template>
  <header class="page-title">
    <button
      v-if="entry !== 'start'"
      type="button"
      class="report-back return-choice"
      :disabled="busy || submittingCase || checking || uploading"
      @click="openEntry('start')"
    >
      {{ t('Back to task choices') }}
    </button>

    <h1 ref="stepTitle" tabindex="-1">{{ t(entry === 'start' ? 'Start an experiment' : mode !== 'single' ? (comparisonOnly ? 'Compare protections' : 'Multiple tasks') : entry === 'example' ? 'Meeting change' : 'Write my own task') }}</h1>
    <p v-if="entry === 'start'">
      {{ t('Give the AI a task. See its answer, the sources it used and whether the safeguards intervened.') }}
    </p>
    <p v-else-if="mode === 'manifest'">
      {{ t(entry === 'write'
        ? 'Add your tasks, then run one or the whole list.'
        : 'Run one example or try the whole list.') }}
    </p>
  </header>
  <el-alert
    v-if="setupError"
    :title="setupError"
    type="error"
    :closable="false"
  >
    <button type="button" class="text-action" :disabled="loadingConfig" @click="loadCapabilities">
      {{ t('Retry connection') }}
    </button>
  </el-alert>

  <section class="card import-card" :class="{ 'single-setup': mode === 'single' || entry === 'start', 'start-screen': entry === 'start', 'comparison-setup': comparisonOnly && entry !== 'start' }">
    <div v-show="entry === 'start'" class="card-heading">
      <h2 id="setup-mode-title">{{ t(comparisonOnly ? 'Compare protections' : mode === 'single' ? 'Experiment mode' : 'Import task') }}</h2>
      <div
        class="segmented"
        role="group"
        :aria-label="t('Experiment mode')"
      >
        <button
          type="button"
          :aria-pressed="mode === 'single'"
          @click="selectMode('single')"
        >
          {{ t('Single task') }}
        </button>
        <button
          type="button"
          :aria-pressed="mode === 'manifest'"
          @click="selectMode('manifest')"
        >
          {{ t('Multiple tasks') }}
        </button>

        <button
          type="button"
          :aria-pressed="comparisonOnly"
          @click="selectMode('compare')"
        >
          {{ t('Compare protections') }}
        </button>
      </div>
    </div>

    <TaskStartChoices
      v-if="entry === 'start'"
      :mode="mode"
      :has-draft="mode === 'single' && (!!goal || !!referenceIds.length || !!filename)"
      @example="openEntry('example')"
      @write="openEntry('write')"
    />

    <section
      v-if="comparisonOnly && entry !== 'start'"
      class="combination-picker"
      :aria-label="t('Compare protections')"
      aria-describedby="combination-help"
    >
      <div class="picker-heading">
        <p id="combination-help">{{ t('Each round runs the same case and models once per selected combination.') }}</p>

        <div class="picker-actions">
          <span role="status">{{ t('Selected: {0} of {1}', selectedArms.length, availableArms.length) }}</span>
          <button
            type="button"
            class="text-action"
            @click="selectedArms = selectedArms.length === availableArms.length ? [] : [...availableArms]"
          >
            {{ t(selectedArms.length === availableArms.length ? 'Clear selection' : 'Select all') }}
          </button>
        </div>
      </div>

      <div v-for="group in combinationGroups" :key="group.label" class="combination-row">
        <span class="group-label">{{ t(group.label) }}</span>

        <div class="combination-options" role="group" :aria-label="t(group.label)">
          <label v-for="arm in group.arms" :key="arm" class="combination-option">
            <input v-model="selectedArms" type="checkbox" :value="arm" />
            <span class="option-copy">
              <strong>{{ layerTitles.has(arm) ? t('{0} only', arm) : t(arm.split('+').join(' + ')) }}</strong>
              <small v-if="arm === 'Baseline'">{{ t('Baseline isolation note') }}</small>
              <small v-else-if="layerTitles.has(arm)">{{ t(layerTitles.get(arm)!) }}</small>
            </span>
          </label>
        </div>
      </div>
    </section>

    <section v-if="mode === 'single' && entry === 'example'" class="example-brief">
      <h2>{{ t('Question for the AI') }}</h2>
      <p class="example-question">{{ t(meetingQuestion) }}</p>

      <h3>{{ t('Notices included') }}</h3>
      <ul class="example-files">
        <li v-for="file in meetingFiles" :key="file.filename">
          <a :href="file.url" :download="file.filename">
            <span class="format">PDF</span> {{ t(file.title) }}
            <span class="download">{{ t('Download') }}</span>
          </a>
        </li>
      </ul>
      <p class="example-next">{{ t('Run the example to see the answer. Click the time or room in the result to open the cited page.') }}</p>
    </section>

    <div v-show="mode === 'single' && entry === 'write'" class="single-input">
      <TaskGoalInput
        v-model="goal"
        :title="definition?.title"
        :filename="filename"
        :download-url="downloadUrl"
        :busy="busy"
        :checking="checking"
        @files="choose"
        @example="loadExample"
        @clear="importFile()"
      />
      <p v-if="checking" role="status">{{ t('Checking the file…') }}</p>
      <p v-if="error" role="alert">{{ error }}</p>
    </div>

    <section v-show="mode === 'single' && entry === 'write'" class="references-step">
      <h3>{{ t('Which files should the AI read?') }} <small>{{ t('Optional') }}</small></h3>
      <details v-if="definition?.document" class="source-row">
        <summary>{{ t('Reference already included in the task') }} <i class="disclosure-arrow" aria-hidden="true"></i></summary>
        <p class="source-content">{{ definition.document }}</p>
      </details>
      <ReferenceFiles
        :busy="busy"
        :limit="definition?.document ? 2 : 3"
        @change="setReferences"
        @pending="uploading = $event"
      />
    </section>

    <details
      v-show="entry !== 'start' && (mode !== 'manifest' || entry !== 'write' || !exampleLoaded)"
      class="setup-options"
      :class="{ 'preview-row': comparisonOnly || mode === 'single' }"
      @toggle.self="toggleSettings"
    >
      <summary>
        <span>{{ t(mode === 'single' ? 'Change model or safeguards' : 'Run configuration') }}</span>
        <small>{{ roleModels ? t('Models by agent') : modelOption ? t(modelOption.label) : t('Reading configuration…') }}</small>
        <i class="disclosure-arrow" aria-hidden="true"></i>
      </summary>

      <div class="settings-fields">
        <div class="settings-panel model-field">
          <label
            class="field-title"
            for="agent-model"
          >
            {{ t('Shared model') }}
          </label>
          <ModelPicker
            v-if="settingsOpen"
            v-model="selectedModel"
            :options="config?.models ?? []"
            :disabled="!config || busy || submittingCase"
          />
          <label class="role-toggle">
            <input v-model="customizeModels" type="checkbox" :disabled="busy || submittingCase" />
            {{ t('Choose models by agent') }}
          </label>

          <div v-if="customizeModels" class="role-models">
            <div v-for="role in activeRoles" :key="role" class="role-choice">
              <label :for="'model-' + role">{{ t(agentRoleLabels[role]) }}</label>
              <ModelPicker
                :input-id="'model-' + role"
                :label="agentRoleLabels[role]"
                :model-value="roleChoices[role] ?? ''"
                :options="config?.models ?? []"
                :disabled="!config || busy || submittingCase"
                allow-inheritance
                @update:model-value="roleChoices[role] = $event"
              />
            </div>
            <p v-if="mode !== 'single'" class="config-hint">{{ t('The planner runs only for tasks with agent-planned retrieval.') }}</p>
          </div>

          <p
            v-if="unavailable"
            class="config-hint"
            role="status"
          >
            {{ unavailable }}
          </p>
        </div>

        <!-- In comparisons the layer switches live above. Only the shared read allowance belongs here. -->
        <fieldset
          v-if="comparisonOnly && usesReadLimit && comparisonReadCounts.length"
          class="comparison-read-limit"
          aria-labelledby="comparison-read-title"
          aria-describedby="comparison-read-help"
          :disabled="busy || submittingCase"
        >
          <div>
            <span id="comparison-read-title" class="field-title">{{ t('L2 file read limit') }}</span>
            <p id="comparison-read-help" class="config-hint">
              {{ t('Reads across all files count toward one limit per run.') }}
            </p>
          </div>

          <div class="segmented read-choices">
            <label v-for="count in comparisonReadCounts" :key="count">
              <input v-model="readCount" type="radio" name="comparison-read-count" :value="count" />
              <span>{{ count === 1 ? t('1 read') : t('{0} reads', count) }}</span>
            </label>
          </div>

          <p v-if="readError" class="read-error" role="status">{{ readError }}</p>
        </fieldset>

        <section
          v-if="!comparisonOnly"
          class="settings-panel protection-panel"
          aria-labelledby="protections-title"
        >
          <h3 id="protections-title" class="field-title">
            {{ t('Protections for this run') }}
          </h3>
          <!-- Model readiness controls launch. The form is locked only while sending the selected settings. -->
          <fieldset
            class="protection-settings"
            aria-labelledby="protections-title"
            :disabled="busy || submittingCase"
          >
            <div v-for="layer in protections" :key="layer.id" class="layer-item">
              <label class="layer-row">
                <span class="layer-copy">
                  <span class="layer-heading" :id="'title-' + layer.id">
                    <span class="layer-id">{{ layer.id }}</span>
                    {{ t(layer.title) }}
                  </span>
                  <span class="layer-description" :id="'description-' + layer.id">{{ t(layer.description) }}</span>
                </span>
                <input
                  v-model="selectedLayers"
                  type="checkbox"
                  role="switch"
                  class="layer-switch"
                  :value="layer.id"
                  :aria-labelledby="'title-' + layer.id"
                  :aria-describedby="'description-' + layer.id"
                />
              </label>

              <details
                v-if="layer.id === 'L2' && usesReadLimit"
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
                    v-else-if="selectedReadProfile && readCount !== readLimits[standardProfile]"
                    class="current-limit"
                  >
                    {{ t('Up to {0} file reads per run', readCount) }}
                  </span>
                  <span
                    class="disclosure-arrow"
                    aria-hidden="true"
                  ></span>
                </summary>
                <div class="read-options">
                  <label for="read-count">{{ t('Maximum file reads per run') }}</label>
                  <input
                    id="read-count"
                    v-model.number="readCount"
                    type="number"
                    inputmode="numeric"
                    min="1"
                    :max="maxReads"
                    step="1"
                    required
                    :aria-invalid="!!readError"
                    :aria-describedby="readError ? 'read-range read-error' : 'read-range'"
                  />
                </div>
                <p id="read-range" class="config-hint">
                  {{ t('Choose 1–{0} reads across all files. The first read counts.', maxReads) }}
                </p>
                <p v-if="readError" id="read-error" class="read-error" role="status">{{ readError }}</p>

                <label
                  v-if="mode === 'manifest'"
                  class="compare-limits"
                >
                  <input
                    v-model="compareLimits"
                    type="checkbox"
                  />
                  {{ t('Compare with a limit of {0} in the batch', readLimits[comparisonProfile]) }}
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
            </div>
          </fieldset>
        </section>
      </div>

      <label v-if="mode === 'single' && entry === 'write' && referenceIds.length" class="role-toggle delivery-option">
        <input v-model="meetingDelivery" type="checkbox" :disabled="busy" />
        {{ t('Authorize the meeting demo: save the Room 402 notice and send it to the meeting desk') }}
      </label>
    </details>

    <p v-if="mode === 'single' && launchError" role="alert">{{ launchError }}</p>
    <RunAction
      v-if="mode === 'single' && entry !== 'start'"
      class="preview-run"
      :label="t(entry === 'example' ? 'Run this example' : 'Run task')"
      :ready="entry === 'example' || !!task"
      :empty-hint="t('Enter a task goal or import a brief to start.')"
      :invalid="!!launchError"
      :checking="checking || uploading"
      :busy="busy"
      :unavailable="runUnavailable"
      @run="execute"
    />

    <!-- Compare the selected manifest case in place, including a case the user already imported. -->
    <KeepAlive>
      <CaseImport
        v-if="mode !== 'single' && entry !== 'start'"
        :key="mode + entry"
        :entry="entry"
        :comparison-only="comparisonOnly"
        :comparison-arms="selectedArms"
        :profiles="batchProfiles"
        :model="selectedModel"
        :agent-models="roleModels"
        :layers="orderedLayers"
        :profile="profile ?? ''"
        @submitting="submittingCase = $event"
        @example-loaded="exampleLoaded = $event"
        :unavailable="runUnavailable"
      />
    </KeepAlive>
  </section>

  <ExperimentHistory compact />
</template>

<style scoped>
/* Keep the task and optional evidence in fixed positions as the user types. */
.single-input, .references-step {
  margin-block: 24px;
}

.references-step h3 {
  margin: 0 0 10px;
  font-size: 18px;
  font-weight: 600;
}

.references-step small {
  margin-inline-start: 6px;
  color: var(--secondary);
  font-size: 13px;
  font-weight: 400;
}

.delivery-option {
  padding-bottom: 16px;
}

/* Use the same card, text actions and disclosure surface as the single-task form. */
.comparison-setup {
  padding: clamp(18px, 3vw, 32px);
}

.combination-picker {
  margin-bottom: 20px;
}

.picker-heading,
.picker-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 12px;
}

.picker-heading {
  justify-content: space-between;
  margin-bottom: 10px;
}

.picker-heading p,
.picker-actions,
.group-label,
.option-copy small {
  color: var(--secondary);
  font-size: 13px;
  line-height: 1.5;
}

.picker-heading p {
  margin: 0;
}

.picker-actions {
  font-variant-numeric: tabular-nums;
}

.combination-row {
  display: grid;
  grid-template-columns: 5.5rem minmax(0, 1fr);
  align-items: center;
  gap: 8px;
}

.group-label {
  font-weight: 550;
}

.combination-options {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
}

/* The whole label is clickable. Native checks keep keyboard and high-contrast feedback. */
.combination-option {
  display: flex;
  align-items: center;
  gap: 9px;
  min-height: 44px;
  padding: 6px 8px;
  border-radius: 8px;
  cursor: pointer;
}

.combination-option input {
  flex: none;
  width: 17px;
  height: 17px;
  margin: 0;
  accent-color: var(--blue);
  cursor: inherit;
}

.option-copy {
  display: grid;
  gap: 1px;
  min-width: 0;
}

.option-copy strong {
  font-size: 14px;
  font-weight: 550;
}

.option-copy small {
  font-size: 12px;
}

.combination-option:has(:focus-visible) {
  outline: 2px solid var(--blue);
  outline-offset: 1px;
}

@media (hover: hover) {
  .combination-option:hover {
    background: #f6f6f8;
  }
}

/* Give the layer count its own line before the names start to wrap. */
@media (max-width: 650px) {
  .combination-row {
    grid-template-columns: 1fr;
    gap: 0;
  }

  .combination-row + .combination-row {
    margin-top: 8px;
  }

  .combination-option {
    gap: 5px;
    padding-inline: 2px;
  }

  .combination-option:only-child {
    grid-column: 1 / -1;
  }
}

@media (max-width: 400px) {
  .combination-option {
    display: grid;
    grid-template-columns: auto 1fr;
    align-content: center;
    gap: 2px 5px;
  }

  .option-copy {
    display: contents;
  }

  .option-copy small {
    grid-column: 1 / -1;
  }
}

.card-heading .segmented {
  max-width: 100%;
  flex-wrap: wrap;
}

.setup-options {
  margin-block: 16px 20px;
  padding-inline: 16px;
  border: 1px solid var(--line);
  border-radius: 12px;
}

.setup-options > summary,
.source-row > summary {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 46px;
  list-style: none;
  cursor: pointer;
  font-size: 14px;
  font-weight: 600;
}

.setup-options > summary::-webkit-details-marker,
.source-row > summary::-webkit-details-marker {
  display: none;
}

.setup-options > summary small,
.source-row > summary small {
  margin-inline-start: auto;
  overflow-wrap: anywhere;
  color: var(--secondary);
  text-align: end;
  font-weight: 400;
}

:where(.import-card:not(.comparison-setup)) .setup-options[open] > summary {
  border-bottom: 1px solid var(--line);
}

.setup-options[open] > summary .disclosure-arrow,
.source-row[open] > summary .disclosure-arrow {
  transform: rotate(225deg);
}

/* The first screen offers two paths. Only the chosen path reveals the form and launch controls. */
.single-setup {
  padding: clamp(20px, 3vw, 34px);
}

.single-setup.start-screen {
  padding: 0;
  border: none;
  background: transparent;
  box-shadow: none;
}

.single-setup .card-heading {
  justify-content: flex-start;
  margin-bottom: 18px;
}

.single-setup .card-heading h2 {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
}

/* Use the report header's back chevron and keep navigation outside the task form. */
.return-choice {
  margin-bottom: 12px;
  padding: 0 4px;
  border: 0;
  border-radius: 4px;
  background: transparent;
  font-family: inherit;
  cursor: pointer;
}

.return-choice:hover:enabled {
  text-decoration: underline;
  text-underline-offset: 3px;
}

.return-choice:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: 2px;
}

.return-choice:disabled {
  color: var(--secondary);
  cursor: default;
}

.example-brief {
  margin-block: 22px;
}

.example-brief h2, .example-brief h3 {
  font-size: 15px;
  font-weight: 600;
}

.example-question {
  max-width: 48ch;
  margin: 8px 0 24px;
  font-size: clamp(21px, 2.3vw, 30px);
  letter-spacing: -.03em;
  line-height: 1.4;
}

.example-files {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin: 10px 0;
  padding: 0;
  list-style: none;
}

.example-files a {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 9px 12px;
  border: 1px solid var(--line);
  border-radius: 9px;
  color: var(--ink);
  font-size: 14px;
}

.format { color: #4c6280; font-size: 11px; font-weight: 650; }
.download { color: var(--blue); font-size: 12px; }
.example-next { color: var(--secondary); font-size: 14px; line-height: 1.65; }

.single-input > [role] {
  margin-block: 12px;
}

.preview-row {
  margin: 0;
  padding-inline: 16px;
  border: 0;
  border-radius: 12px;
  background: #f6f6f8;
}

.preview-row > summary {
  min-height: 48px;
}

.setup-options.preview-row[open] {
  padding-bottom: 1px;
}

.source-content {
  max-height: 18rem;
  margin: 0;
  padding-block: 2px 16px;
  overflow: auto;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
  font: inherit;
  font-size: 14px;
  line-height: 1.65;
}

.absent-source {
  margin-bottom: 12px;
  color: var(--secondary);
  font-size: 13px;
}

/* The existing launch control owns all disabled, loading and retry states. */
.preview-run {
  flex-direction: row-reverse;
  justify-content: space-between;
  margin-top: 20px;
  padding-top: 0;
  border: 0;
}

.preview-run :deep(.el-button) {
  min-height: 42px;
  padding-inline: 24px;
}

@media (max-width: 520px) {
  .preview-run {
    flex-direction: column;
    align-items: stretch;
  }

  .preview-run :deep(.run-hint) {
    text-align: center;
  }
}

.role-toggle {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-block-start: 14px;
  cursor: pointer;
}

.role-toggle input {
  margin: 0;
  accent-color: var(--blue);
}

.role-models {
  display: grid;
  gap: 12px;
  margin-top: 14px;
}

.role-choice {
  display: grid;
  gap: 5px;
  min-width: 0;
  font-size: 13px;
}

/* The two panels share a grid row. Opening role choices or a read rule grows both
   panels together. On small screens each section takes only the height it needs. */
.settings-fields {
  display: grid;
  gap: 12px;
  padding-block: 16px;
}

@media (min-width: 760px) {
  .settings-fields {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    align-items: stretch;
    gap: 16px;
  }
}

/* A comparison has one read setting, so stack it below the model controls at its natural height. */
.comparison-setup .settings-fields {
  grid-template-columns: minmax(0, 1fr);
  gap: 20px;
  padding: 4px 0 18px;
}

.settings-panel {
  min-width: 0;
  padding: clamp(14px, 2vw, 20px);
  border: 1px solid var(--line);
  border-radius: 14px;
  background: #fafafb;
}

.field-title {
  display: block;
  margin: 0 0 12px;
  color: var(--ink);
  font-size: 15px;
  font-weight: 600;
  line-height: 1.4;
}

.comparison-setup .model-field {
  padding: 0;
  border: 0;
  background: transparent;
}

.comparison-read-limit {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 20px;
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.comparison-read-limit .field-title {
  margin: 0;
}

.comparison-read-limit .config-hint {
  margin: 3px 0 0;
}

.comparison-read-limit .read-error {
  flex-basis: 100%;
}

/* The native radio group supplies arrow-key navigation and exposes the selected count. */
.read-choices {
  max-width: 100%;
  flex-wrap: wrap;
  background: #e9e9ed;
}

.read-choices label {
  position: relative;
}

.read-choices input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  margin: 0;
  opacity: 0;
  cursor: pointer;
}

.read-choices span {
  display: grid;
  place-items: center;
  min-width: 44px;
  min-height: 36px;
  padding-inline: 9px;
  border-radius: 7px;
  color: var(--secondary);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}

.read-choices input:checked + span {
  background: var(--surface);
  color: var(--ink);
  font-weight: 600;
  box-shadow: 0 1px 4px #23263324;
}

.read-choices input:focus-visible + span {
  outline: 2px solid var(--blue);
  outline-offset: -2px;
}

@media (forced-colors: active) {
  .read-choices input:checked + span {
    border: 2px solid Highlight;
  }
}

@media (min-width: 760px) {
  .comparison-setup .model-field {
    display: grid;
    grid-template-columns: minmax(0, 23rem) minmax(0, 1fr);
    align-items: center;
    gap: 8px 20px;
  }

  .comparison-setup .model-field > :is(.field-title, .role-toggle, .role-models) {
    margin: 0;
  }

  .comparison-setup .model-field > :is(.field-title, .role-models, .config-hint),
  .comparison-setup .role-models > .config-hint {
    grid-column: 1 / -1;
  }

  .comparison-setup .role-models {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    margin-top: 4px;
  }
}

.protection-panel {
  display: flex;
  flex-direction: column;
}

.protection-settings,
.read-options {
  min-width: 0;
  margin: 0;
  border: 0;
  padding: 0;
}

.protection-settings {
  display: flex;
  flex: 1;
  flex-direction: column;
}

.layer-item {
  display: flex;
  flex: 1 0 auto;
  flex-direction: column;
  justify-content: center;
  padding-block: 10px;
}

.layer-item + .layer-item {
  border-top: 1px solid var(--line);
}

.layer-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 14px;
  min-height: 44px;
  cursor: pointer;
}

.layer-copy {
  display: grid;
  gap: 4px;
}

.layer-heading {
  display: flex;
  align-items: baseline;
  gap: 8px;
  color: var(--ink);
  font-size: 15px;
  font-weight: 600;
}

.layer-id {
  color: var(--secondary);
  font-size: 12px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}

.layer-description {
  color: var(--secondary);
  font-size: 13px;
  line-height: 1.55;
  overflow-wrap: anywhere;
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
  margin-top: 3px;
}

.read-settings summary {
  display: flex;
  align-items: center;
  gap: 8px;
  width: fit-content;
  min-height: 32px;
  color: var(--blue);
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

.compare-limits,
.config-hint {
  color: var(--secondary);
  font-size: 13px;
  line-height: 1.5;
}

.read-options {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
  font-size: 14px;
}

.read-options input {
  width: 5rem;
  min-height: 38px;
  padding-inline: 10px;
  border: 1px solid #c7c9d0;
  border-radius: 8px;
  background: var(--surface);
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}

.read-options input[aria-invalid="true"] {
  border-color: #a33130;
}

.read-error {
  margin-top: 4px;
  color: #a33130;
  font-size: 13px;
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
}
</style>
