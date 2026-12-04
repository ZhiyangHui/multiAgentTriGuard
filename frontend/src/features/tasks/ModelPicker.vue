<!-- Load the model listbox and its popup styles when the operator opens run configuration. -->
<script lang="ts">
// Only public routing information and credential presence reach the browser.
export interface ModelOption {
  id: string
  label: string
  configured: boolean
  key_variable: string
}
</script>

<script setup lang="ts">
import { ElOption, ElSelect } from 'element-plus/es/components/select/index'
import 'element-plus/es/components/select/style/css'
import { t } from '../../lib/i18n'

// The setup page owns the selection so closing the settings panel keeps the chosen model.
const selectedModel = defineModel<string>({ required: true })
defineProps<{ options: ModelOption[]; disabled: boolean }>()
</script>

<template>
  <el-select
    id="agent-model"
    v-model="selectedModel"
    class="model-picker"
    popper-class="experiment-model-menu"
    :aria-label="t('Agent model')"
    :placeholder="t('Reading configuration…')"
    :disabled="disabled"
    :show-arrow="false"
    :offset="6"
  >
    <el-option
      v-for="option in options"
      :key="option.id"
      :value="option.id"
      :label="t(option.label)"
      :aria-label="t(option.label) + (option.configured ? '' : ' · ' + t('API key missing'))"
    >
      <span class="option-name">{{ t(option.label) }}</span>
      <small
        v-if="!option.configured"
        class="option-status"
      >
        {{ t('API key missing') }}
      </small>
      <span
        v-if="selectedModel === option.id"
        class="option-check"
        aria-hidden="true"
      >
        ✓
      </span>
    </el-option>
  </el-select>
</template>

<style scoped>
.model-picker :deep(.el-select__wrapper) {
  min-height: 44px;
  padding-inline: 14px;
  border-radius: 12px;
  background: #f5f5f7;
  box-shadow: inset 0 0 0 1px #e7e7eb;
  color: var(--ink);
  font-weight: 550;
}

.model-picker :deep(.el-select__wrapper.is-hovering) {
  box-shadow: inset 0 0 0 1px #b7bac2;
}

.model-picker :deep(.el-select__wrapper.is-focused) {
  box-shadow: 0 0 0 2px var(--blue);
}

/* Element Plus mounts its accessible listbox outside the card. Scope these rules to that popup. */
:global(.experiment-model-menu.el-popper) {
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 13px;
  box-shadow: 0 8px 28px #2224381c;
}

:global(.experiment-model-menu .el-select-dropdown__item) {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 8px;
  align-items: center;
  min-height: 40px;
  height: auto;
  margin-inline: 4px;
  padding: 8px 10px;
  border-radius: 8px;
  line-height: 1.4;
  white-space: normal;
}

.option-name {
  flex: 1 1 auto;
}

.option-status {
  color: var(--secondary);
  font-size: 12px;
  font-weight: 400;
}

.option-check {
  color: var(--blue);
}
</style>
