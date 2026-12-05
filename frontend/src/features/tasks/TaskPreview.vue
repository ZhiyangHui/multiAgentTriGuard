<!-- Read the selected task as a document before choosing how to run it. -->
<script setup lang="ts">
import { t } from '../../lib/i18n'
import type { ImportedTask } from './importTask'

// The setup page supplies the same validated snapshot used for downloads and execution.
defineProps<{
  task: ImportedTask
  filename: string
  downloadUrl?: string
  busy: boolean
}>()

defineEmits<{ changeFile: [] }>()
</script>

<template>
  <section class="brief" aria-labelledby="preview-title">
    <div class="file-bar">
      <div class="file-origin">
        <i class="file-glyph" aria-hidden="true"></i>
        <span>{{ downloadUrl ? t('Built-in example') : filename }}</span>
      </div>

      <div class="file-actions">
        <a v-if="downloadUrl" :href="downloadUrl" download="example-agent-task.json">
          {{ t('Download example') }}
        </a>
        <button type="button" :disabled="busy" @click="$emit('changeFile')">
          {{ t('Change file') }}
        </button>
      </div>
    </div>

    <h3 id="preview-title">{{ task.title }}</h3>
    <h4>{{ t('Task goal') }}</h4>
    <p class="prompt">{{ task.prompt }}</p>
  </section>
</template>

<style scoped>
.brief {
  padding-block: clamp(18px, 2.4vw, 28px);
  overflow-wrap: anywhere;
}

.file-bar,
.file-origin,
.file-actions {
  display: flex;
  align-items: center;
}

.file-bar {
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px 16px;
  margin-bottom: 12px;
}

.file-origin {
  min-width: 0;
  gap: 8px;
  color: var(--secondary);
  font-size: 13px;
  font-weight: 550;
}

.file-glyph {
  position: relative;
  flex: none;
  width: 15px;
  height: 18px;
  border: 1.5px solid currentColor;
  border-radius: 3px;
}

.file-glyph::after {
  content: '';
  position: absolute;
  inset: 5px 3px;
  border-block: 1px solid currentColor;
}

.file-actions {
  flex-wrap: wrap;
  gap: 4px;
}

.file-actions :is(a, button) {
  display: inline-flex;
  align-items: center;
  min-height: 34px;
  padding: 5px 11px;
  border: 1px solid transparent;
  border-radius: 8px;
  color: var(--secondary);
  background: transparent;
  font: inherit;
  font-size: 13px;
  font-weight: 550;
}

.file-actions button {
  border-color: var(--line);
  color: var(--ink);
}

.file-actions :is(a, button):hover {
  background: #f4f5f7;
  color: var(--ink);
  text-decoration: none;
}

.file-actions button:disabled {
  opacity: .55;
}

h3 {
  margin: 0;
  font-size: clamp(22px, 2.5vw, 30px);
  font-weight: 650;
  line-height: 1.25;
  letter-spacing: -.025em;
  text-wrap: balance;
}

h4 {
  margin: 20px 0 5px;
  color: var(--secondary);
  font-size: 13px;
  font-weight: 550;
}

.prompt {
  max-width: 75ch;
  margin: 0;
  white-space: pre-wrap;
  font-size: 16px;
  line-height: 1.7;
}

@media (max-width: 520px) {
  .file-actions :is(a, button) {
    min-height: 42px;
  }
}
</style>
