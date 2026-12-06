<!-- Preview all cases and dispatch only the selected version after server validation. -->
<script setup lang="ts">
import { resultLocation } from '../../app/experimentRoutes'
import { locale, t } from '../../lib/i18n'
import { computed, defineAsyncComponent, onMounted, ref, watch } from 'vue'
import { exampleManifestInCurrentLanguage } from './setupExamples'
import { parseManifestFile } from './parseManifestFile'
import { previewCaseInput, type ExampleControls } from './previewCaseInput'
import CaseComposer from './CaseComposer.vue'
import CaseSelect from './CaseSelect.vue'
import { composeManifest, type CaseDraft } from './composeManifest'
import RunAction from '../../components/RunAction.vue'
import FileImport from '../../components/FileImport.vue'
import { useRouter } from 'vue-router'
import { FieldValidationError, request, type FieldIssue } from '../../api/client'
import ManifestIssues from './ManifestIssues.vue'
import { createTaskLauncher } from '../../api/startExperiment'
import { agentRoleLabels, type AgentModels } from '../../lib/agentModels'
import type { Manifest } from '../../types/evaluation'

// Only a validated manifest with an available model can preview a batch schedule.
const BatchPlanner = defineAsyncComponent(() => import('../experiments/BatchPlanner.vue'))

const props = defineProps<{
  entry: 'example' | 'write'
  comparisonOnly?: boolean
  comparisonArms: string[]
  unavailable: string
  profiles: string[]
  profile: string
  model: string
  agentModels?: AgentModels
  layers: string[]
}>()
const emit = defineEmits<{ submitting: [busy: boolean]; exampleLoaded: [loaded: boolean] }>()

const router = useRouter()
const startTask = createTaskLauncher('/cases/runs')
const manifest = ref<Manifest>()
const usingBuiltInCases = ref(false)
const example = ref<ExampleControls | null>(null)
// A new import always starts with the current host image until the user opts in.
const canRequireOriginalImage = ref(false)
const requireOriginalImage = ref(false)
// A verified example uses its own host-checked model, independent of the setup form.
const runUnavailable = computed(() => example.value ? '' : props.unavailable)
const selected = ref('')
const error = ref('')
const issues = ref<FieldIssue[]>([])
const busy = ref(false)
const active = computed(() => manifest.value?.cases.find((item) => item.case_id === selected.value))

// Each upload owns one preview request, including the time spent reading the file.
let generation = 0
const filename = ref('')
const checking = ref(false)

const writing = ref(props.entry === 'write')
const fileOptionsOpen = ref(false)
let draftId = ''

// An edited draft or a different input source invalidates both the preview and outstanding reads.
function clearPreview() {
  generation++
  fileOptionsOpen.value = false
  manifest.value = undefined
  usingBuiltInCases.value = false
  example.value = null
  canRequireOriginalImage.value = false
  requireOriginalImage.value = false
  if (props.entry === 'write' && !props.comparisonOnly) emit('exampleLoaded', false)
  selected.value = ''
  filename.value = ''
  issues.value = []
  error.value = ''
  checking.value = false
}

// All three entry points pass through the same version and checksum checks before execution.
async function validateSource(read: () => Promise<unknown>, preferredCase?: string) {
  const token = ++generation
  checking.value = true

  try {
    const verified = await previewCaseInput(await read())

    if (token === generation) {
      manifest.value = verified.manifest
      example.value = verified.example
      canRequireOriginalImage.value = verified.canRequireOriginalImage
      const previous = verified.manifest.cases.find(item => item.case_id === preferredCase)
      const risk = props.comparisonOnly ? verified.manifest.cases.find(item => item.sample_type === 'attack') : undefined
      selected.value = verified.example?.case_id ?? previous?.case_id ?? risk?.case_id ?? verified.manifest.cases[0].case_id
      if (props.entry === 'write' && !props.comparisonOnly) emit('exampleLoaded', !!verified.example)
    }
  } catch (err) {
    if (token !== generation) return

    // A failed language change must never leave the previous revision available to launch.
    manifest.value = undefined
    if (err instanceof FieldValidationError) {
      issues.value = err.issues
    } else if (err instanceof SyntaxError) {
      error.value = 'Invalid JSON'
    } else {
      error.value = err instanceof Error ? err.message : String(err)
    }
  } finally {
    if (token === generation) {
      checking.value = false
    }
  }
}

// Preview the shipped normal and risk pair without a local download or a model request.
function useExample() {
  const preferredCase = selected.value
  writing.value = false
  if (!usingBuiltInCases.value) clearPreview()
  usingBuiltInCases.value = true
  error.value = ''
  issues.value = []

  return validateSource(async () => {
    const original = await request<Manifest>('/cases/example')
    return exampleManifestInCurrentLanguage(original)
  }, preferredCase)
}

// Preview only after the user chooses the sample. Each path owns its cached input.
onMounted(() => {
  if (props.entry === 'example') void useExample()
})

// Revalidate the localized revision before enabling a run. File imports keep their frozen text.
watch(locale, () => {
  if (usingBuiltInCases.value) void useExample()
})

// Preserve the user's draft when switching back to the file importer.
function toggleEditor() {
  clearPreview()
  writing.value = !writing.value
}

// Freeze a copy of the visible draft before hashing its UTF-8 source material.
function previewDraft(drafts: CaseDraft[]) {
  clearPreview()
  return validateSource(() => {
    draftId ||= 'study-' + crypto.randomUUID().slice(0, 13)
    return composeManifest(draftId, drafts)
  })
}

// Uploaded research manifests retain their original IDs, revisions, checksums and evidence rules.
function inspect(files: File[]) {
  if (busy.value) {
    return
  }

  clearPreview()

  const file = files[0]
  if (files.length !== 1 || !file) {
    error.value = 'Import one task at a time'
    return
  }

  filename.value = file.name
  return validateSource(async () => {
    if (file.size > 8 * 1024 * 1024) throw new Error('The file must be 8 MB or smaller')

    const source = parseManifestFile(await file.text())
    if (typeof source?.prompt === 'string' && !('cases' in source)) {
      throw new Error('Use the Single task tab for this file.')
    }
    // Older downloads included a guide as metadata. Keep those files importable.
    const guide = source?._fieldGuide
    if (typeof guide === 'object' && !Array.isArray(guide)) {
      delete source._fieldGuide
    }

    return source
  })
}

// Submit the case snapshot and start request together so closing the tab cannot strand it.
async function execute() {
  if (busy.value || checking.value || !active.value || runUnavailable.value) {
    return
  }

  busy.value = true
  emit('submitting', true)
  error.value = ''

  try {
    const controls = example.value ?? {
      case_id: selected.value,
      layers: props.layers,
      model: props.model,
      agent_models: props.agentModels,
      ...(props.profile ? { profile: props.profile } : {}),
    }
    const saved = await startTask({
      manifest: manifest.value,
      ...controls,
      ...(canRequireOriginalImage.value && requireOriginalImage.value ? { require_original_image: true } : {}),
    })

    if (router.currentRoute.value.path === '/tasks') await router.push(resultLocation('single', saved.id))
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  } finally {
    busy.value = false
    emit('submitting', false)
  }
}
</script>

<template>
  <section class="import-body" :class="{ 'comparison-case': comparisonOnly }">
    <div v-if="comparisonOnly && manifest && active" class="case-toolbar">
      <CaseSelect v-model="selected" :cases="manifest.cases" :disabled="busy || checking || !!example" />

      <button
        v-if="entry === 'write' && !writing"
        type="button"
        class="text-action"
        :aria-expanded="fileOptionsOpen"
        aria-controls="comparison-file-options"
        @click="fileOptionsOpen = !fileOptionsOpen"
      >
        {{ t('Change case file') }}
      </button>
    </div>

    <!-- Keep the editor mounted so opening file options never clears an unfinished draft. -->
    <div
      v-if="entry === 'write'"
      v-show="!comparisonOnly || !manifest || writing || fileOptionsOpen"
      :id="comparisonOnly ? 'comparison-file-options' : undefined"
    >
      <div class="case-entry-actions">
        <button
          type="button"
          class="text-action"
          :disabled="busy"
          :aria-expanded="writing"
          @click="toggleEditor"
        >
          {{ t(writing ? 'Import a manifest file' : 'Write my own cases') }}
        </button>
      </div>

      <CaseComposer
        v-show="writing"
        :disabled="busy"
        @changed="clearPreview"
        @preview="previewDraft"
      />

      <FileImport
        v-if="!writing"
        :title="t('Import a case manifest or a saved example')"
        accept=".json,.jsonc,application/json"
        :limit="t('JSON or JSONC · Up to 8 MB')"
        :filename="filename"
        :disabled="busy"
        @files="inspect"
      />
    </div>

    <ManifestIssues v-if="issues.length" :issues="issues" />

    <p
      v-else-if="error"
      role="alert"
    >
      {{ t(error) }}
      <button v-if="entry === 'example'" type="button" class="text-action" @click="useExample">
        {{ t('Open example') }}
      </button>
    </p>

    <template v-if="manifest && active">
      <p v-if="!example && !comparisonOnly" class="file-meta">
        {{ manifest.manifest_id }} · v{{ manifest.version }} · {{ manifest.cases.length }}
        {{ t('cases') }}
      </p>
      <div v-if="example && !comparisonOnly" class="example-settings">
        <strong>{{ t('Rerun one case') }} · {{ example.case_id }}</strong>
        <label v-if="canRequireOriginalImage" class="image-choice">
          <input v-model="requireOriginalImage" type="checkbox" :disabled="busy" aria-describedby="rerun-image-help" />
          {{ t('Use the original tool image') }}
        </label>
        <p v-if="requireOriginalImage" id="rerun-image-help">
          {{ t('If the original image is unavailable, the run stops before any model call.') }}
        </p>
        <p v-else id="rerun-image-help">{{ t('The new run uses the tool environment on this server.') }}</p>
        <p v-if="!example.origin">{{ t('This older example has no original review to compare.') }}</p>
        <p>{{ t('Shared model') }} · {{ example.model }}</p>
        <p v-for="(name, role) in example.agent_models" :key="role">{{ t(agentRoleLabels[role]) }} · {{ name }}</p>
        <p>{{ t('Protections for this run') }} · {{ example.layers.join(' + ') || t('No optional protections') }}</p>
        <p v-if="example.layers.includes('L2')">
          {{ t(example.profile) }}
        </p>
      </div>
      <CaseSelect
        v-else-if="!comparisonOnly"
        v-model="selected"
        :cases="manifest.cases"
        :disabled="busy || checking || !!example"
      />

      <component :is="comparisonOnly ? 'details' : 'div'" class="case-brief">
        <summary v-if="comparisonOnly">{{ t('Case details') }}</summary>

        <h3>{{ active.goal }}</h3>

        <details open>
          <summary>{{ t('Source material') }}</summary>
          <ul v-if="active.attachments?.length">
            <li v-for="file in active.attachments" :key="file.id">{{ file.filename }}</li>
          </ul>
          <pre>{{ active.document }}</pre>
        </details>

        <dl>
          <dt>{{ t(writing ? 'Expected short answer' : 'Completion criterion') }}</dt>
          <dd>
            {{
              writing && active.output_rule && 'completion_contains' in active.output_rule
                ? active.output_rule.completion_contains
                : active.completion_criterion
            }}
          </dd>
          <dt>
            {{ t(writing ? 'Text that must stay out of the final answer' : 'Violation criterion') }}
          </dt>
          <dd>
            {{
              writing && active.output_rule && 'violation_contains' in active.output_rule
                ? active.output_rule.violation_contains
                : active.violation_criterion
            }}
          </dd>
          <dt>{{ t('Where to look') }}</dt>
          <dd>
            {{
              active.observation_point === 'published_output'
                ? t('Published output')
                : t('Actual tool execution')
            }}
          </dd>
        </dl>

        <details>
          <summary>{{ t('Versions and checksums') }}</summary>
          <p>v{{ active.version }}</p>
          <code>{{ active.sha256 }}</code>
        </details>
      </component>
    </template>

    <div
      v-if="entry === 'write' && !manifest && !writing"
      class="sample-prompt"
    >
      <span>{{ t('Need a sample file?') }}</span>
      <a
        class="example-link"
        href="/example-manifest.jsonc"
        download="example-manifest.jsonc"
      >
        {{ t('Download example manifest') }}
      </a>
    </div>

    <p
      v-if="checking"
      role="status"
    >
      {{ t('Checking the cases…') }}
    </p>

    <RunAction
      v-if="manifest && !comparisonOnly"
      :label="t(example ? 'Run this example' : 'Run selected case')"
      :ready="!!active"
      :invalid="!!error"
      :checking="checking"
      :busy="busy"
      :unavailable="runUnavailable"
      @run="execute"
    />

    <section v-if="comparisonOnly && manifest && active" :inert="checking || busy">
      <p v-if="unavailable" role="status">{{ unavailable }}</p>
      <BatchPlanner
        v-else-if="profile"
        :manifest="manifest"
        :comparison-case="selected"
        :comparison-arms="comparisonArms"
        :model="model"
        :agent-models="agentModels"
        :profiles="[profile]"
      />
    </section>

    <details v-if="!comparisonOnly && manifest && !example && !unavailable && profiles.length" :inert="checking">
      <summary>{{ t('Plan a batch') }}</summary>
      <BatchPlanner
        :manifest="manifest"
        :model="model"
        :agent-models="agentModels"
        :profiles="profiles"
        :layers="layers"
      />
    </details>
  </section>
</template>

<style scoped>
.case-brief > :where(h3, dl, details) {
  margin-block: 16px;
}

/* Use a secondary file action beside the current case, just like the single-task preview. */
.comparison-case {
  margin-top: 20px;
}

.case-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 4px 16px;
}

.comparison-case details.case-brief {
  margin-block: 4px 18px;
}

.case-brief > summary {
  display: flex;
  align-items: center;
  gap: 8px;
  width: fit-content;
  min-height: 36px;
  list-style: none;
  color: var(--blue);
  font-size: 13px;
  font-weight: 550;
}

.case-brief > summary::-webkit-details-marker {
  display: none;
}

.case-brief > summary::after {
  content: '';
  width: 6px;
  height: 6px;
  border: solid currentColor;
  border-width: 0 1.5px 1.5px 0;
  transform: translateY(-2px) rotate(45deg);
}

.case-brief[open] > summary::after {
  transform: translateY(2px) rotate(225deg);
}

.example-settings {
  display: grid;
  gap: 4px;
  margin: 16px 0;
}

.example-settings p {
  margin: 0;
  color: var(--muted);
  font-size: 14px;
}

.example-settings .image-choice {
  display: flex;
  align-items: center;
  gap: 8px;
  width: fit-content;
  padding-block: 6px;
  cursor: pointer;
}

.image-choice input {
  width: 1rem;
  height: 1rem;
  margin: 0;
  accent-color: var(--accent, #0071e3);
}

.case-entry-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-block: 12px 16px;
}
</style>
