<!-- A typed, imported or example goal always ends up in the same editable field. -->
<script setup lang="ts">
import { ref } from 'vue'
import { t } from '../../lib/i18n'

const goal = defineModel<string>({ required: true })
defineProps<{
  title?: string
  filename: string
  downloadUrl?: string
  busy: boolean
  checking: boolean
}>()
const emit = defineEmits<{ files: [File[]]; example: []; clear: [] }>()
const picker = ref<HTMLInputElement>()

// Reset the native picker so the user can retry a corrected file with the same name.
function selectFile(event: Event) {
  const input = event.target as HTMLInputElement
  if (input.files?.length) emit('files', Array.from(input.files))
  input.value = ''
}
</script>

<template>
  <section class="goal-editor" @dragover.prevent @drop.prevent="!busy && $event.dataTransfer?.files.length && emit('files', Array.from($event.dataTransfer.files))">
    <label for="single-task-goal">{{ t('What would you like the AI to do?') }} <small>{{ t('Required') }}</small></label>
    <textarea id="single-task-goal" v-model="goal" rows="3" maxlength="8000" required
      :disabled="busy || checking" :placeholder="t('For example, confirm the meeting time and room from the attachments.')" />

    <details class="brief-import">
      <summary>{{ t('Already have written task instructions?') }}</summary>
      <p>{{ t('Import a JSON or PDF brief to fill in the question above. You can edit the text before running.') }}</p>
      <div class="goal-actions">
      <input ref="picker" hidden type="file" accept=".json,.pdf" :disabled="busy || checking" @change="selectFile" />
      <button class="text-action" type="button" :disabled="busy || checking" @click="picker?.click()">
        {{ t('Fill from JSON or PDF') }}
      </button>
      <button v-if="!goal && !filename" class="text-action" type="button" :disabled="busy || checking" @click="emit('example')">
        {{ t('Load a sample JSON brief') }}
      </button>
    </div>

    </details>

    <div v-if="filename" class="origin">
      <span>{{ t('Imported from {0}', filename) }}</span>
      <span v-if="title && title !== filename">{{ title }}</span>
      <a v-if="downloadUrl" :href="downloadUrl" download="example-agent-task.json">{{ t('Download example') }}</a>
      <button class="text-action" type="button" :disabled="busy || checking" @click="emit('clear')">{{ t('Clear imported task') }}</button>
    </div>
  </section>
</template>

<style scoped>
.goal-editor {
  display: grid;
  gap: 10px;
}

label {
  font-size: 18px;
  font-weight: 600;
}

small, .origin {
  color: var(--secondary);
  font-size: 13px;
  font-weight: 400;
}

small {
  margin-inline-start: 6px;
}

textarea {
  width: 100%;
  box-sizing: border-box;
  min-height: 6rem;
  resize: vertical;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  line-height: 1.6;
}

textarea:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: 1px;
}

.brief-import summary {
  color: var(--blue);
  font-size: 14px;
  cursor: pointer;
}

.brief-import p {
  margin-block: 8px 4px;
  color: var(--secondary);
  font-size: 14px;
  line-height: 1.6;
}

.goal-actions, .origin {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 16px;
  overflow-wrap: anywhere;
}

.goal-actions button, .origin button {
  padding: 4px 0;
}
</style>
