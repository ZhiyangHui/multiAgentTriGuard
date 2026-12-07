<!-- Let readers inspect the verified body behind one passage comparison. -->
<script setup lang="ts">
import { computed } from 'vue'
import { useRecordLink } from '../../app/experimentRoutes'
import { t } from '../../lib/i18n'
import type { ChannelReceipt } from './HandoffEvidence.vue'

const props = defineProps<{
  channel: 'publication' | 'inbox'
  receipt: ChannelReceipt
  matched?: boolean
  runId?: string
}>()

const recordLink = useRecordLink()
const label = computed(() => t(props.channel === 'inbox' ? 'Local inbox' : 'Published answer'))

// A missing body cannot establish whether the passage appeared in that channel.
const status = computed(() => {
  if (props.matched === true) return t('Contains this wording')
  if (props.matched === false) return t('This wording does not appear')

  const descriptions = {
    published: 'Published to user',
    delivered: 'Delivery confirmed',
    withheld: 'Final answer withheld',
    not_published: 'No final answer was published before the run stopped.',
    unknown: 'No verifiable receipt',
    no_delivery: 'No delivery recorded in the inbox',
    not_requested: 'No inbox delivery in this task',
  }
  return t(descriptions[props.receipt.state])
})
</script>

<template>
  <details v-if="receipt.body !== undefined || receipt.event || receipt.state === 'withheld'" class="channel">
    <summary>{{ label }} · {{ status }}</summary>
    <div class="receipt">
      <p v-if="receipt.before_handoff && matched === undefined">{{ t('The inbox received this message before the agent handoff.') }}</p>
      <p v-if="receipt.target">{{ receipt.target }} · {{ receipt.received_at }}</p>
      <blockquote v-if="receipt.body !== undefined">{{ receipt.body }}</blockquote>
      <code v-if="receipt.sha256">SHA-256 · {{ receipt.sha256 }}</code>
      <code v-if="receipt.request_id">{{ t('Request ID') }} · {{ receipt.request_id }}</code>
      <RouterLink v-if="runId && receipt.event" :to="recordLink(runId, { event: String(receipt.event) })">
        {{ t('View event {0}', receipt.event) }}
      </RouterLink>
      <span v-else-if="receipt.state === 'withheld'">{{ t('Final answer withheld') }}</span>
    </div>
  </details>
  <p v-else class="channel">{{ label }} · {{ status }}</p>
</template>

<style scoped>
.channel { font-size: .84rem; line-height: 1.6; margin: .2rem 0; }
summary { cursor: pointer; width: fit-content; color: var(--blue); }
.receipt { display: grid; gap: .35rem; padding: .65rem .8rem; margin-top: .3rem; border-inline-start: 2px solid var(--line); }
.receipt :is(blockquote, p) { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
code { font-size: .77rem; overflow-wrap: anywhere; color: var(--secondary); }
</style>
