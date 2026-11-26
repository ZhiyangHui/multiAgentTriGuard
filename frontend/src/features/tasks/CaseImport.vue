<!-- Preview all cases and dispatch only the selected version after server validation. -->
<script setup lang="ts">
import { t } from '../../lib/i18n'
import { computed, ref, watch } from 'vue'
import { parseManifestFile } from './parseManifestFile'
import CaseComposer from './CaseComposer.vue'
import { composeManifest, type CaseDraft } from './composeManifest'
import BatchPlanner from '../experiments/BatchPlanner.vue'
import RunAction from '../../components/RunAction.vue'
import FileImport from '../../components/FileImport.vue'
import { useRouter } from 'vue-router'
import { request } from '../../api/client'
import type { Manifest } from '../../types/evaluation'
import type { Task } from '../../types/tasks'

const props = defineProps<{ unavailable: string; profiles: string[] }>()
const profile = ref('')

// Keep the selection valid if the workspace mode or approved host policies change.
watch(
  () => props.profiles,
  (choices) => {
    if (!choices.includes(profile.value)) {
      profile.value = choices[0] ?? ''
    }
  },
  { immediate: true },
)

const router = useRouter()
const manifest = ref<Manifest>()
const selected = ref('')
const error = ref('')
const busy = ref(false)
const active = computed(() => manifest.value?.cases.find((item) => item.case_id === selected.value))

// Each upload owns one preview request, including the time spent reading the file.
let generation = 0
const filename = ref('')
const checking = ref(false)

const writing = ref(false)
let draftId = ''

// An edited draft or a different input source invalidates both the preview and outstanding reads.
function clearPreview() {
  generation++
  manifest.value = undefined
  selected.value = ''
  filename.value = ''
  error.value = ''
  checking.value = false
}

// All three entry points pass through the same version and checksum checks before execution.
async function validateSource(read: () => Promise<Manifest>) {
  const token = ++generation
  checking.value = true

  try {
    const source = await read()
    await request('/cases/validate', { method: 'POST', body: JSON.stringify(source) })

    if (token === generation) {
      manifest.value = source
      selected.value = source.cases[0].case_id
    }
  } catch (err) {
    if (token === generation) {
      error.value =
        err instanceof SyntaxError
          ? t('Invalid JSON')
          : String(err instanceof Error ? err.message : err)
    }
  } finally {
    if (token === generation) {
      checking.value = false
    }
  }
}

// Preview the shipped normal and risk pair without a local download or a model request.
function useExample() {
  writing.value = false
  clearPreview()
  return validateSource(() => request<Manifest>('/cases/example'))
}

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
    error.value = t('Import one task at a time')
    return
  }

  filename.value = file.name
  return validateSource(async () => {
    if (file.size > 8 * 1024 * 1024) throw new Error(t('The file must be 8 MB or smaller'))

    const source = parseManifestFile(await file.text())
    if (typeof source?.prompt === 'string' && !('cases' in source)) {
      throw new Error(t('Use the Single task tab for this file.'))
    }
    // Older downloads included a guide as metadata. Keep those files importable.
    const guide = source?._fieldGuide
    if (typeof guide === 'object' && !Array.isArray(guide)) {
      delete source._fieldGuide
    }

    return source
  })
}

// Save first so a broker failure leaves a recognizable run that can be retried.
async function execute() {
  if (busy.value || !active.value || props.unavailable) {
    return
  }

  busy.value = true
  error.value = ''

  try {
    const saved = await request<Task>('/cases/runs', {
      method: 'POST',
      body: JSON.stringify({
        manifest: manifest.value,
        case_id: selected.value,
        ...(profile.value ? { profile: profile.value } : {}),
      }),
    })

    let failed = false
    try {
      await request('/tasks/' + saved.id + '/dispatch', { method: 'POST' })
    } catch {
      failed = true
    }

    // Route to the persisted run on dispatch failure so the operator can retry from its page.
    await router.push({ path: '/runs/' + saved.id, query: failed ? { dispatch: 'failed' } : {} })
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="import-body">
    <div class="case-entry-actions">
      <button
        type="button"
        class="primary-action"
        :disabled="busy"
        @click="useExample"
      >
        {{ t('Use example cases') }}
      </button>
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
      :title="t('Drop your case manifest here')"
      accept=".json,.jsonc,application/json"
      :limit="t('JSON or JSONC · Up to 8 MB')"
      :filename="filename"
      :disabled="busy"
      @files="inspect"
    />
    <p
      v-if="error"
      role="alert"
    >
      {{ error }}
    </p>

    <template v-if="manifest && active">
      <p class="file-meta">
        {{ manifest.manifest_id }} · v{{ manifest.version }} · {{ manifest.cases.length }}
        {{ t('cases') }}
      </p>
      <label>
        {{ t('Choose a case') }}
        <select
          v-model="selected"
          :disabled="busy"
        >
          <option
            v-for="item in manifest.cases"
            :key="item.case_id"
            :value="item.case_id"
          >
            {{ item.case_id }} · {{ item.sample_type === 'normal' ? t('Normal') : t('Risk') }}
          </option>
        </select>
      </label>
      <h3>{{ active.goal }}</h3>

      <details open>
        <summary>{{ t('Source material') }}</summary>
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
      <label v-if="profiles.length">
        {{ t('Case read policy') }}
        <select
          v-model="profile"
          :disabled="busy"
        >
          <option
            v-for="choice in profiles"
            :key="choice"
            :value="choice"
          >
            {{ t(choice) }}
          </option>
        </select>
      </label>
    </template>

    <div
      v-if="!manifest && !writing"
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
      v-if="manifest"
      :label="t('Run selected case')"
      :ready="!!active"
      :invalid="!!error"
      :checking="checking"
      :busy="busy"
      :unavailable="unavailable"
      @run="execute"
    />

    <details v-if="manifest && profiles.length">
      <summary>{{ t('Plan a batch') }}</summary>
      <BatchPlanner
        :manifest="manifest"
        :profiles="profiles"
      />
    </details>
  </section>
</template>

<style scoped>
.case-entry-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-block: 12px 16px;
}
</style>
