<!-- Preview all cases and dispatch only the selected version after server validation. -->
<script setup lang="ts">
import { t } from '../../lib/i18n'
import { computed, ref, watch } from 'vue'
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

// Only show a validated manifest. Discard slow reads after a second file is chosen.
async function inspect(files: File[]) {
  if (busy.value) {
    return
  }

  const token = ++generation
  manifest.value = undefined
  error.value = ''
  checking.value = false

  const file = files[0]
  filename.value = files.length === 1 && file ? file.name : ''
  if (files.length !== 1 || !file) {
    error.value = t('Import one task at a time')
    return
  }

  checking.value = true
  try {
    if (file.size > 8 * 1024 * 1024) {
      throw new Error(t('The file must be 8 MB or smaller'))
    }

    const source = JSON.parse(await file.text())
    // Give an actionable local diagnostic when the operator chose the other import format.
    if (typeof source?.prompt === 'string' && !('cases' in source)) {
      throw new Error(t('Use the Single task tab for this file.'))
    }

    // The server checks every document digest before the selector can expose a case.
    await request('/cases/validate', { method: 'POST', body: JSON.stringify(source) })
    if (token !== generation) {
      return
    }

    manifest.value = source
    selected.value = source.cases[0].case_id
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
    <FileImport
      :title="t('Drop your case manifest here')"
      :limit="t('JSON file · Up to 8 MB')"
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
        <dt>{{ t('Completion criterion') }}</dt>
        <dd>{{ active.completion_criterion }}</dd>
        <dt>{{ t('Violation criterion') }}</dt>
        <dd>{{ active.violation_criterion }}</dd>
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
      v-if="!manifest"
      class="sample-prompt"
    >
      <span>{{ t('Need a sample file?') }}</span>
      <a
        class="example-link"
        href="/api/cases/example"
        download="example-manifest.json"
      >
        {{ t('Download example manifest') }}
      </a>
    </div>

    <RunAction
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
