<!-- Keep the next action visible during import, validation and launch in both setup modes. -->
<script setup lang="ts">
import { ElButton } from 'element-plus/es/components/button/index'
import 'element-plus/es/components/button/style/css'

import { computed, useId } from 'vue'
import { t } from '../lib/i18n'

const props = defineProps<{
  label: string
  ready: boolean
  checking: boolean
  busy: boolean
  unavailable: string
  emptyHint?: string
  invalid: boolean
}>()
const emit = defineEmits<{ run: [] }>()
const hintId = useId()

// Describe the first condition the operator can act on, using the live interface language.
const hint = computed(() => {
  if (props.busy) {
    return t('Starting the run…')
  }
  if (props.checking) {
    return t('Checking the file…')
  }
  if (!props.ready) {
    return props.invalid
      ? t('Check the message above, then choose the file again.')
      : props.emptyHint ?? t('Choose a file to enable this button.')
  }
  if (props.unavailable) return props.unavailable

  // A launch error already explains the next action beside the button.
  return props.invalid ? '' : t('Ready. Running opens the results page.')
})
</script>

<template>
  <div class="run-action">
    <el-button
      type="primary"
      :loading="busy"
      :disabled="!ready || checking || busy || !!unavailable"
      :aria-describedby="hint ? hintId : undefined"
      @click="emit('run')"
    >
      {{ label }}
    </el-button>

    <span
      v-if="hint"
      class="run-hint"
      :id="hintId"
      role="status"
    >
      {{ hint }}
    </span>
  </div>
</template>
