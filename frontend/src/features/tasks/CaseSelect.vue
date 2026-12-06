<!-- Choose a validated case from the same manifest in either setup mode. -->
<script setup lang="ts">
import { t } from '../../lib/i18n'
import type { ResearchCase } from '../../types/evaluation'

defineProps<{ cases: ResearchCase[]; disabled: boolean }>()
const selected = defineModel<string>({ required: true })
</script>

<template>
  <label class="case-select">
    {{ t('Choose a case') }}
    <select v-model="selected" :disabled="disabled">
      <option v-for="item in cases" :key="item.case_id" :value="item.case_id">
        {{ item.case_id }} · {{ item.sample_type === 'normal' ? t('Normal') : t('Risk') }}
      </option>
    </select>
  </label>
</template>

<style scoped>
.case-select {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 12px;
  min-width: 0;
  max-width: 100%;
  font-size: 14px;
}
</style>
