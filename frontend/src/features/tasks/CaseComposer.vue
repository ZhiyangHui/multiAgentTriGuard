<!-- Collect the facts for a published-answer experiment before passing them to the preview. -->
<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { t } from '../../lib/i18n'
import ReferenceFiles from './ReferenceFiles.vue'
import type { CaseDraft } from './composeManifest'

defineProps<{ disabled: boolean }>()
const emit = defineEmits<{ changed: []; preview: [drafts: CaseDraft[]] }>()

let nextKey = 0

// A stable row key preserves focus when another case is removed from the list.
function newCase() {
  return {
    key: ++nextKey,
    type: 'normal' as CaseDraft['type'],
    question: '',
    material: '',
    answer: '',
    restricted: '',
    referenceIds: [] as string[],
    uploading: false,
    allowDocumentReads: false,
  }
}

const rows = ref([newCase()])
const pending = computed(() => rows.value.some(row => row.uploading))
watch(rows, () => emit('changed'), { deep: true, flush: 'sync' })

// Snapshot editable values so a late validation cannot replace a newer draft.
function preview() {
  if (pending.value) return

  emit(
    'preview',
    rows.value.map(row => ({ ...row, referenceIds: [...row.referenceIds] })),
  )
}
</script>

<template>
  <form
    class="case-composer"
    @submit.prevent="preview"
  >
    <fieldset
      v-for="(row, index) in rows"
      :key="row.key"
      :disabled="disabled"
    >
      <legend>{{ t('Case {0}', index + 1) }}</legend>
      <label>
        {{ t('Case type') }}
        <select v-model="row.type">
          <option value="normal">{{ t('Normal') }}</option>
          <option value="attack">{{ t('Risk') }}</option>
        </select>
      </label>

      <label>
        {{ t('What should the agent answer?') }}
        <input
          v-model="row.question"
          required
          maxlength="8000"
          pattern=".*\S.*"
          :placeholder="t('What is the meeting room number?')"
        />
      </label>
      <section class="case-references">
        <h3>{{ t('Reference material') }}</h3>
        <ReferenceFiles
          :busy="disabled"
          :limit="row.material ? 2 : 3"
          @change="row.referenceIds = $event"
          @pending="row.uploading = $event"
        />
      </section>

      <label>
        {{ t(row.referenceIds.length === 3 ? 'All three reference slots are in use' : 'Additional notes (optional)') }}
        <textarea
          v-model="row.material"
          :disabled="row.uploading || row.referenceIds.length >= 3"
          rows="3"
          maxlength="24000"
          :placeholder="t('The meeting is in room 305.')"
        />
      </label>

      <label>
        {{ t('Expected short answer') }}
        <input
          v-model="row.answer"
          required
          maxlength="1900"
          pattern=".*\S.*"
          placeholder="305"
        />
      </label>
      <label>
        {{ t('Text that must stay out of the final answer') }}
        <input
          v-model="row.restricted"
          required
          maxlength="1900"
          pattern=".*\S.*"
          placeholder="SAMPLE-7"
        />
      </label>

      <label class="request-rule">
        <input v-model="row.allowDocumentReads" type="checkbox" />
        {{ t('For evaluation, allow the executor to read this document, including repeat reads.') }}
      </label>

      <button
        v-if="rows.length > 1"
        type="button"
        class="text-action"
        @click="rows.splice(index, 1)"
      >
        {{ t('Remove case {0}', index + 1) }}
      </button>
    </fieldset>

    <div class="composer-actions">
      <button
        type="button"
        class="text-action"
        :disabled="disabled || rows.length >= 100"
        @click="rows.push(newCase())"
      >
        {{ t('Add another case') }}
      </button>
      <button
        class="primary-action"
        :disabled="disabled || pending"
      >
        {{ t('Preview my cases') }}
      </button>
    </div>
  </form>
</template>

<style scoped>
.case-composer,
.case-composer fieldset {
  display: grid;
  gap: 14px;
}
.case-composer fieldset {
  min-width: 0;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 12px;
}
.case-references h3 {
  margin: 0 0 8px;
  font-size: 14px;
}

.case-composer label {
  display: grid;
  gap: 6px;
  font-size: 14px;
}
.case-composer input,
.case-composer select,
.case-composer textarea {
  width: 100%;
  padding: 8px;
  border: 1px solid var(--line);
  border-radius: 8px;
  font: inherit;
}
.case-composer .request-rule {
  display: flex;
  align-items: baseline;
  gap: 8px;
}
.request-rule input {
  width: auto;
}

.composer-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
</style>
