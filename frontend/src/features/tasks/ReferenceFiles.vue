<!-- Reference files are shared by typed, JSON and PDF task definitions. -->
<script setup lang="ts">
import { ref } from 'vue'
import { request } from '../../api/client'
import { t } from '../../lib/i18n'

// The host stores original bytes and returns a stable reference for each file.
interface UploadedFile {
  id: string
  filename: string
}
const props = defineProps<{ busy: boolean; limit: number }>()
const emit = defineEmits<{ change: [string[]]; pending: [boolean] }>()
const picker = ref<HTMLInputElement>()
const sources = ref<UploadedFile[]>([])
const uploading = ref(false)
const error = ref('')
const types: Record<string, string> = {
  pdf: 'application/pdf',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  md: 'text/markdown',
}

// Publish only completed selections so a failed upload cannot change the next run.
function update(next: UploadedFile[]) {
  sources.value = next
  emit('change', next.map(source => source.id))
}

// Validate a selection before adding its files to the current reference list.
async function select(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  if (!files.length || uploading.value || props.busy) return

  error.value = ''
  uploading.value = true
  emit('pending', true)
  try {
    if (sources.value.length + files.length > props.limit) throw new Error(t('Choose up to {0} reference files', props.limit))
    const parsed: UploadedFile[] = []
    for (const file of files) {
      const media = types[file.name.split('.').pop()?.toLowerCase() ?? '']
      if (!media) throw new Error(t('Choose a PDF, DOCX or MD reference'))
      if (file.size > 4 * 1024 * 1024) throw new Error(t('File exceeds 4 MB'))
      parsed.push(await request<UploadedFile>('/pdfs?filename=' + encodeURIComponent(file.name), {
        method: 'POST', headers: { 'Content-Type': media }, body: file,
      }))
    }
    update([...sources.value, ...parsed])
  } catch (reason) {
    error.value = reason instanceof Error ? t(reason.message) : t('Could not read the file')
  } finally {
    uploading.value = false
    emit('pending', false)
    input.value = ''
  }
}
</script>

<template>
  <div class="attachments">
    <div class="file-row">
      <input ref="picker" hidden type="file" multiple accept=".pdf,.docx,.md"
        :disabled="busy || uploading || sources.length >= limit" @change="select" />
      <button type="button" class="attach-action" :disabled="busy || uploading || sources.length >= limit"
        @click="picker?.click()">{{ t('Attach references') }}</button>
      <span>{{ t('PDF, DOCX or MD · up to {0} files, 4 MB each', limit) }}</span>
    </div>
    <p v-if="uploading" role="status">{{ t('Checking the file…') }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <ul v-if="sources.length">
      <li v-for="source in sources" :key="source.id">
        <span>{{ source.filename }}</span>
        <button type="button" class="text-action" :disabled="busy || uploading"
          :aria-label="t('Remove {0}', source.filename)" @click="update(sources.filter(item => item.id !== source.id))">
          {{ t('Remove') }}
        </button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.file-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  color: var(--secondary);
  font-size: 13px;
}

.attach-action {
  padding: 7px 12px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  font-weight: 550;
  cursor: pointer;
}

.attach-action:disabled {
  color: var(--secondary);
  cursor: default;
}

ul { padding: 0; list-style: none; }
li { display: flex; align-items: baseline; justify-content: space-between; gap: 1rem; }
</style>
