<!-- Expand one model call in place while retaining the original request and reply cards. -->
<script setup lang="ts">
import { computed } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import { vReading } from '../../app/readingHistory'
import { languageTag, t } from '../../lib/i18n'
import { modelEventDetail, modelTokenLabel } from './agentActivity'
import type { ModelCallEvidence } from './modelCallEvidence'
import { proposedPath } from './toolCallTrace'

const props = defineProps<{
  evidence: ModelCallEvidence
  recordId: string
  confirmedTokens?: number | null
  live: boolean
  eventLocation: (sequence: number) => RouteLocationRaw
}>()

const reply = computed(() => props.evidence.reply?.record)

// Keep both sides visible when only one observation survived an interrupted call.
const callEvents = computed(() => [
  {
    label: t('Request sent'),
    observation: props.evidence.request,
    missing: t('No matching request recorded'),
  },
  {
    label: t('Reply received'),
    observation: props.evidence.reply,
    missing: t(props.live ? 'No reply recorded yet' : 'No response recorded'),
  },
])

// Host timestamps bound the round trip, including the time spent waiting for the provider.
const elapsed = computed(() => {
  const request = props.evidence.request?.record
  if (!request || !reply.value) return

  const ms = Date.parse(reply.value.at) - Date.parse(request.at)
  if (!Number.isFinite(ms) || ms < 0) return

  return (ms / 1000).toLocaleString(languageTag.value, {
    style: 'unit', unit: 'second', unitDisplay: 'long', maximumFractionDigits: 2,
  })
})

// Only a tool proposal can name the path requested. Never describe it as a successful read.
const nextAction = computed(() => {
  const record = props.evidence.nextStep?.record
  if (!record) return

  if (record.kind === 'tool_request') {
    const path = proposedPath(record)
    if (record.details.tool === 'read_file' && path) return t('Requested a read of {0}', path)
    if (record.details.tool) return t('Requested tool: {0}', record.details.tool)
  }
  return t(record.summary)
})

// Show subsecond times for rapid calls. Missing or malformed historical timestamps stay unknown.
function timeLabel(at: string) {
  const time = new Date(at)
  if (Number.isNaN(time.getTime())) return t('Not recorded')

  return time.toLocaleTimeString(languageTag.value, {
    hour: '2-digit', minute: '2-digit', second: '2-digit', fractionalSecondDigits: 3,
  })
}
</script>

<template>
  <details class="model-call-detail" v-reading="'model-call:' + recordId">
    <summary>{{ t('View model call details') }}</summary>
    <dl>
      <template v-if="evidence.request?.record.details.requested_model">
        <dt>{{ t('Requested model') }}</dt>
        <dd>{{ evidence.request.record.details.requested_model }}</dd>
      </template>

      <template v-if="reply?.details.model">
        <dt>{{ t('Model reported by provider') }}</dt>
        <dd>{{ reply.details.model }}</dd>
      </template>

      <template v-for="row in callEvents" :key="row.label">
        <dt>{{ row.label }}</dt>
        <dd v-if="row.observation">
          {{ modelEventDetail(row.observation.record) }}
          <small class="event-reference">
            <time :datetime="row.observation.record.at">{{ timeLabel(row.observation.record.at) }}</time>
            <RouterLink v-if="row.observation.sequence != null" :to="eventLocation(row.observation.sequence)">
              {{ t('View event {0}', row.observation.sequence) }}
            </RouterLink>
          </small>
        </dd>
        <dd v-else>{{ row.missing }}</dd>
      </template>

      <template v-if="elapsed">
        <dt>{{ t('Time to reply') }}</dt>
        <dd>{{ elapsed }}</dd>
      </template>

      <template v-if="reply">
        <dt>{{ t('Token usage') }}</dt>
        <dd>
          {{ modelTokenLabel(reply, confirmedTokens) }}
          <small v-if="reply.details.usage && confirmedTokens !== null">
            {{ t('Input counts the instructions and context sent to the model. Output counts its reply, including tool requests.') }}
          </small>
        </dd>
      </template>

      <template v-if="nextAction">
        <dt>{{ t('Next recorded agent step') }}</dt>
        <dd>
          {{ nextAction }}
          <RouterLink v-if="evidence.nextStep?.sequence != null" :to="eventLocation(evidence.nextStep.sequence)">
            {{ t('View event {0}', evidence.nextStep.sequence) }}
          </RouterLink>
        </dd>
      </template>
    </dl>
  </details>
</template>

<style scoped>
.model-call-detail {
  margin-top: 8px;
  font-size: 14px;
}

summary {
  width: fit-content;
  color: var(--blue);
  cursor: pointer;
}

dl {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 8px 16px;
  margin: 12px 0 0;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}

dt {
  color: var(--secondary);
}

dd {
  margin: 0;
  overflow-wrap: anywhere;
  font-variant-numeric: tabular-nums;
}

a {
  margin-inline-start: 6px;
}

small {
  display: block;
  color: var(--secondary);
}

.event-reference {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 10px;
  margin-top: 2px;
}

.event-reference a {
  margin-inline-start: 0;
}

@media (max-width: 480px) {
  dl { grid-template-columns: 1fr; gap: 2px; }
  dd + dt { margin-top: 6px; }
}
</style>
