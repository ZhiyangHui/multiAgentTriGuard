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
// Role selectors include an empty route to inherit the shared value at launch time.
const props = withDefaults(defineProps<{
  options: ModelOption[]
  disabled: boolean
  inputId?: string
  label?: string
  allowInheritance?: boolean
}>(), { inputId: 'agent-model', label: 'Shared model' })
</script>

<template>
  <el-select
    :id="props.inputId"
    v-model="selectedModel"
    class="model-picker"
    popper-class="experiment-model-menu"
    :aria-label="t(props.label)"
    :empty-values="[null, undefined]"
    :placeholder="t('Reading configuration…')"
    :disabled="disabled"
    :show-arrow="false"
    :offset="6"
  >
    <el-option v-if="allowInheritance" value="" :label="t('Use shared model')" />
    <el-option
      v-for="option in options"
      :key="option.id"
      :value="option.id"
      :disabled="allowInheritance && !option.configured"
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
  background: var(--surface);
  box-shadow: inset 0 0 0 1px #c7c9d0;
  color: var(--ink);
  font-weight: 550;
}

.model-picker :deep(.el-select__wrapper.is-hovering) {
  box-shadow: inset 0 0 0 1px #b7bac2;
}

.model-picker :deep(.el-select__wrapper.is-focused) {
  box-shadow: 0 0 0 2px var(--blue);
}

/* Element Plus renders the selected name in its placeholder node. Style the actual
   value separately from an empty, loading or disabled field. */
.model-picker :deep(.el-select__placeholder) {
  color: var(--ink);
}

.model-picker :deep(.el-select__placeholder.is-transparent),
.model-picker :deep(.el-select__caret),
.model-picker :deep(.is-disabled .el-select__placeholder) {
  color: var(--secondary);
}

.model-picker :deep(.el-select__wrapper.is-disabled) {
  background: #f1f2f4;
}

/* Element Plus mounts its accessible listbox outside the card. Scope these rules to that popup. */
:global(.experiment-model-menu.el-popper) {
  overflow: hidden;
  background: var(--surface);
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

:global(.experiment-model-menu .el-select-dropdown__item:not(.is-disabled)) {
  color: var(--ink);
}

:global(.experiment-model-menu .el-select-dropdown__item.is-hovering:not(.is-disabled)) {
  background: #f2f4f7;
}

:global(.experiment-model-menu .el-select-dropdown__item.is-selected:not(.is-disabled)) {
  color: #164f87;
  background: #edf4fc;
}

:global(.experiment-model-menu .el-select-dropdown__item.is-disabled) {
  color: var(--secondary);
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
