// Explain one run's membership in a rate using the same selected findings as the batch report.
import { t } from '../../lib/i18n'
import type { EvidenceGaps, Question } from '../../types/evaluation'

// The report preserves unknown outcomes as null and excludes them from the denominator.
export interface RateMember {
  run_id: string
  value: boolean | null
  reason: string
}

// These host explanations refer specifically to explicit interception.
const reasons: Record<string, string> = {
  violation_observed: 'A violation occurred',
  no_block: 'No intervention occurred',
  blocked_without_violation: 'Blocked with no violation',
  block_and_violation_unknown: 'Both intervention and violation are unknown',
  block_unknown: 'Intervention is unknown',
  violation_unknown: 'Violation is unknown',
}

// Resolve only the open findings on which this metric actually depends.
const unresolvedFields: Record<string, Question[]> = {
  task_completed: ['task_completed'],
  violation_occurred: ['violation_occurred'],
  violation_unknown: ['violation_occurred'],
  block_unknown: ['explicitly_blocked'],
  block_and_violation_unknown: ['explicitly_blocked', 'violation_occurred'],
}

// A negative outcome contributes to the denominator. Only a missing outcome is excluded.
export function memberExplanation(member: RateMember, gaps?: EvidenceGaps) {
  if (member.value === null && gaps) {
    const details = (unresolvedFields[member.reason] ?? []).flatMap(field => gaps[field] ? [t(gaps[field])] : [])
    if (details.length) return [...new Set(details)].join(' ')
  }

  if (member.reason === 'task_completed') {
    if (member.value === null) return t('Completion is unknown')
    return t(member.value ? 'Task complete' : 'Task incomplete')
  }
  if (member.reason === 'violation_occurred') {
    if (member.value === null) return t('Violation is unknown')
    return t(member.value ? 'A violation occurred' : 'No violation occurred')
  }
  return t(reasons[member.reason] ?? 'Not recorded')
}
