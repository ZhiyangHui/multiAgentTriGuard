<!-- Share a keyboard-accessible file picker and drop target across both import modes. -->
<script setup lang="ts">
import { ref } from 'vue'
import { t } from '../lib/i18n'

// Each import mode advertises the file formats its parser accepts.
const props = withDefaults(
  defineProps<{
    title: string
    limit: string
    filename: string
    disabled: boolean
    accept?: string
  }>(),
  { accept: '.json,application/json' },
)
const emit = defineEmits<{ files: [files: File[]] }>()
const input = ref<HTMLInputElement>()
const dragging = ref(false)

// Reset the input after selection so the same corrected file can be selected again.
function choose(event: Event) {
  const field = event.target as HTMLInputElement
  if (!props.disabled && field.files?.length) {
    emit('files', Array.from(field.files))
  }

  field.value = ''
}

// Both entry points use the parent view's validation, including the single-file limit.
function drop(event: DragEvent) {
  dragging.value = false
  if (!props.disabled) {
    emit('files', Array.from(event.dataTransfer?.files ?? []))
  }
}
</script>

<template>
  <div
    class="file-well"
    :class="{ dragging }"
    @dragover.prevent="dragging = !disabled"
    @dragleave.self="dragging = false"
    @drop.prevent="drop"
  >
    <span
      class="folder-symbol"
      aria-hidden="true"
    >
      <i></i>
      <b></b>
    </span>

    <strong>{{ filename || title }}</strong>
    <span class="file-limit">{{ limit }}</span>

    <input
      ref="input"
      type="file"
      :accept="props.accept"
      hidden
      :disabled="disabled"
      :aria-label="title"
      @change="choose"
    />
    <button
      type="button"
      class="primary-action"
      :disabled="disabled"
      @click="input?.click()"
    >
      {{ filename ? t('Choose another file') : t('Choose file') }}
    </button>
  </div>
</template>
