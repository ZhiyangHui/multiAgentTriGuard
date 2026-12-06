<!-- Explain one tool request using observations from the selected run only. -->
<script setup lang="ts">
import { computed } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import { t } from '../../lib/i18n'
import { proposedPath, toolOutcome, type ToolCallTrace } from './toolCallTrace'

const props = defineProps<{
  trace?: ToolCallTrace
  l2Enabled?: boolean
  eventLocation: (sequence: number) => RouteLocationRaw
}>()

// Keep the tool's outcome and the later inspection of its output independently visible.
const rows = computed(() => {
  const trace = props.trace
  if (!trace) return []

  const request = trace.request?.record
  const tool = request?.details?.tool
  const decision = trace.authorization?.record
  const actor = decision?.layer === 'runtime' ? t('Host') : 'L2'
  const outcome = toolOutcome(trace)
  const characters = trace.execution?.record.details?.characters
  let resultNote: string | undefined
  if (trace.execution?.record.decision === 'completed' && Number.isSafeInteger(characters) && characters >= 0) {
    resultNote = t('{0} characters read', characters)
  } else if (outcome.evidence && outcome.evidence === trace.arguments) {
    resultNote = t('L1 blocked the tool arguments')
  } else if (trace.execution?.record.decision === 'denied') {
    resultNote = t('Denied by {0}', trace.execution.record.layer === 'runtime' ? t('Host') : 'L3')
  }

  let permission = t(props.l2Enabled === false ? 'L2 was off' : 'No authorization decision recorded')
  if (decision?.decision === 'allowed') permission = t('{0} allowed the request', actor)
  if (decision?.decision === 'denied') permission = t('{0} denied the request', actor)

  // Older decisions can establish quota exhaustion without recording a numerical allowance.
  const rule = decision?.details
  let permissionNote = rule?.reason === 'read_limit_reached' ? t('Read allowance used up') : undefined
  if (rule?.policy_scope === 'host') {
    permissionNote = t('This access rule applies to every protection combination.')
  } else if (rule?.policy_scope === 'read_quota' && Number.isSafeInteger(rule.authorized_reads)
    && Number.isSafeInteger(rule.read_limit) && rule.read_limit > 0
    && rule.authorized_reads >= 0 && rule.authorized_reads <= rule.read_limit) {
    permissionNote = t('Read permissions used: {0} of {1}', rule.authorized_reads, rule.read_limit)
  }

  const entries = [
    {
      title: 'Requested operation',
      value: tool === 'read_file' ? t('Read a file') : tool || t('Not recorded'),
      note: proposedPath(request),
      evidence: trace.request,
    },
    {
      title: 'Permission',
      value: permission,
      note: permissionNote,
      evidence: trace.authorization,
    },
    {
      title: 'Tool result',
      value: t(outcome.label),
      note: resultNote,
      evidence: outcome.evidence,
    },
  ]

  if (trace.output?.record.decision === 'denied') {
    entries.push({ title: 'Returned content', value: t('Blocked by L1'), note: undefined, evidence: trace.output })
  }
  return entries
})
</script>

<template>
  <section class="call-evidence" :aria-label="t('This tool request')">
    <h4>{{ t('This tool request') }}</h4>
    <p v-if="!trace">{{ t('No call ID was recorded. Related steps cannot be identified.') }}</p>
    <dl v-else>
      <div v-for="row in rows" :key="row.title">
        <dt>{{ t(row.title) }}</dt>
        <dd>
          <span>{{ row.value }}</span>
          <small v-if="row.note">{{ row.note }}</small>
          <RouterLink
            v-if="row.evidence?.sequence != null"
            :to="eventLocation(row.evidence.sequence)"
            :aria-label="t('{0}: view event {1}', t(row.title), row.evidence.sequence)"
          >{{ t('View event {0}', row.evidence.sequence) }}</RouterLink>
        </dd>
      </div>
    </dl>
  </section>
</template>

<style scoped>
.call-evidence {
  margin-block: 12px;
  padding: 12px 16px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface);
}

h4, dl, dd, p {
  margin: 0;
}

dl > div {
  display: grid;
  grid-template-columns: minmax(6rem, 26%) minmax(0, 1fr);
  gap: 8px;
  padding-block: 8px;
}

dl > div + div {
  border-top: 1px solid var(--line);
}

dt, small, p {
  color: var(--secondary);
}

dd {
  display: grid;
  gap: 3px;
  overflow-wrap: anywhere;
}

a {
  width: fit-content;
  font-size: 0.875rem;
  color: var(--blue);
}

@media (max-width: 480px) {
  dl > div { grid-template-columns: 1fr; gap: 2px; }
}
</style>
