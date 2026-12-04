<!-- Explain missing model usage only when there are individual requests to inspect. -->
<script setup lang="ts">
import { t, languageTag } from '../../lib/i18n'
import type { ModelCallReceipt, ModelUsage } from '../../types/tasks'

defineProps<{ usage?: ModelUsage | null }>()

// A provider can return an answer without including its token counters.
function receiptLabel(call: ModelCallReceipt) {
  if (call.tokens !== null) return t('{0} tokens', call.tokens.toLocaleString(languageTag.value))
  return t(call.state === 'no_response' ? 'No response recorded' : 'Response did not provide usable token counts')
}
</script>

<template>
  <details v-if="usage && usage.total_tokens === null && usage.calls.length" class="usage-details">
    <summary>{{ t('View usage by model call') }}</summary>
    <ol>
      <li v-for="(call, index) in usage.calls" :key="call.call_id">
        <strong>{{ t('Call {0}', index + 1) }}</strong> · {{ receiptLabel(call) }}
        <small>{{ t('Request ID') }} · <code>{{ call.call_id }}</code></small>
      </li>
    </ol>
  </details>
</template>

<style scoped>
.usage-details {
  margin-block: 12px;
  font-size: 14px;
}

.usage-details summary {
  width: fit-content;
  color: var(--accent, #0066cc);
  cursor: pointer;
}

.usage-details ol {
  display: grid;
  gap: 10px;
  list-style: none;
  padding: 0;
}

.usage-details small {
  display: block;
  margin-top: 3px;
  color: var(--secondary);
  overflow-wrap: anywhere;
}
</style>
