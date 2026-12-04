<!-- Show the host decision and let readers inspect its original event reference. -->
<script setup lang="ts">
import { t } from '../../lib/i18n'
import { vReading } from '../../app/readingHistory'
import type { PublicationRecord } from '../../types/evaluation'

defineProps<{ receipt?: PublicationRecord | null }>()
</script>

<template>
  <details v-if="receipt" v-reading="'publication:' + receipt.ref" class="publication">
    <summary>
      {{ t(receipt.state === 'published' ? 'Final answer published' : 'Final answer withheld') }}
      <span>· {{ t('Event {0}', receipt.ref.split(':').at(-1)) }}</span>
    </summary>
    <p>{{ t('Event ID') }} · <code>{{ receipt.ref }}</code></p>
    <p v-if="receipt.sha256">SHA-256 · <code>{{ receipt.sha256 }}</code></p>
  </details>
  <p v-else class="publication missing">{{ t('Publication decision unrecorded') }}</p>
</template>

<style scoped>
.publication {
  margin-block: 8px;
  font-size: 14px;
  line-height: 1.6;
}

.publication summary {
  width: fit-content;
  font-weight: 550;
}

.publication span,
.publication p,
.missing {
  color: var(--secondary);
}

.publication code {
  overflow-wrap: anywhere;
  font-size: 12px;
}
</style>
