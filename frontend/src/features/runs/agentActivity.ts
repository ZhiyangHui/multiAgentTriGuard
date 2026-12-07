// Turn agent observations into readable timeline entries without changing their order or identity.
import { agentRoleLabels } from '../../lib/agentModels'
import { t } from '../../lib/i18n'
import type { ModelUsage } from '../../types/tasks'
import type { MonitorRecord } from './report'

const roles: Readonly<Record<string, string>> = { ...agentRoleLabels, reviewer: 'Criteria evaluator' }

// Request events record the role, not a transcript. Describe only the role's assigned job.
const purposes: Record<string, string> = {
  executor: 'The executor asked the model to choose the next step for this task.',
  reporter: 'The reporting agent asked the model to draft the final answer from the findings.',
  reviewer: 'Checked the answer against the case criteria.',
  planner: 'The search planner asked the model to choose what to search for.',
}

// Use the same description on the card and beside its numbered event. Request records
// identify the role but do not store the prompt. A reply counts proposals, not executions.
export function modelEventDetail(record: MonitorRecord) {
  if (record.kind === 'model_request') {
    const purpose = purposes[record.agent ?? '']
    return purpose ? t(purpose) : t('{0} sent a request to the model', t('Agent'))
  }

  const count = record.details.tool_requests
  if (!Number.isSafeInteger(count) || count < 0) {
    return t('The model replied. This record does not say whether it requested a tool.')
  }
  if (count === 0) return t('The reply did not request a tool.')
  if (count === 1) return t('The model suggested one tool call.')

  return t('The model suggested {0} tool calls.', count)
}

// Show the split only when it agrees with the confirmed total. Missing usage stays unknown.
export function modelTokenLabel(record: MonitorRecord, confirmed: number | null | undefined) {
  const usage = record.details.usage
  const input = usage?.prompt_tokens
  const output = usage?.completion_tokens
  const hasSplit = Number.isSafeInteger(input) && input >= 0 && Number.isSafeInteger(output) && output >= 0
  const total = confirmed === undefined ? usage?.total_tokens ?? (hasSplit ? input + output : undefined) : confirmed

  if (!Number.isSafeInteger(total) || total < 0
    || [input, output].some(part => part != null && (!Number.isSafeInteger(part) || part < 0 || part > total))
    || (hasSplit && input + output !== total)) {
    return t('Response did not provide usable token counts')
  }

  if (hasSplit) {
    return t('{0} input + {1} output = {2} tokens', input, output, total)
  }

  return t('{0} tokens', total)
}

// Use the same request order as the cost report. While running, only a seen request can number a reply.
export function agentActivity(records: MonitorRecord[], usage?: ModelUsage | null, live = false) {
  const calls = new Map(usage?.calls.map((call, index) => [call.call_id, index + 1]))
  const observations = records.filter(record => record.layer === 'agent')
  let requests = 0

  return observations.map(record => {
    const role = t(roles[record.agent ?? ''] ?? 'Agent')
    const request = record.kind === 'model_request'
    if (!request && record.kind !== 'model_response') {
      const tokens = record.details.usage ? modelTokenLabel(record, undefined) : ''
      return { record, title: role, detail: t(record.summary), tokens }
    }

    if (request && live && !usage) {
      requests++
      if (record.call_id) calls.set(record.call_id, requests)
    }

    const number = record.call_id ? calls.get(record.call_id) : undefined
    const direction = t(request ? '{0} sent a request to the model' : 'The model replied to {0}', role)
    const title = number === undefined ? direction : t('Call {0}', number) + ' · ' + direction

    const receipt = number === undefined ? undefined : usage?.calls[number - 1]
    const tokens = request ? '' : modelTokenLabel(record, receipt?.tokens)
    return { record, title, detail: modelEventDetail(record), tokens }
  })
}
