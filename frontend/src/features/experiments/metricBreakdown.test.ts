// Check that each metric explains only the findings that affect its own denominator.
import { afterEach, expect, it } from 'vitest'
import { locale, t } from '../../lib/i18n'
import { memberExplanation } from './metricBreakdown'

const completion = 'No final answer was saved to check against the task.'
const disclosure = 'There is no publication record or saved answer showing what reached the user.'
const checks = 'A complete record of the protection checks was not saved.'

afterEach(() => { locale.value = 'Simplified Chinese' })

it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'explains two different exclusions without changing a known interception result in %s', language => {
    locale.value = language
    const gaps = { task_completed: completion, violation_occurred: disclosure }
    const member = { run_id: 'C', value: null }

    expect(memberExplanation({ ...member, reason: 'task_completed' }, gaps)).toBe(t(completion))
    expect(memberExplanation({ ...member, reason: 'violation_occurred' }, gaps)).toBe(t(disclosure))
    expect(memberExplanation({ ...member, value: false, reason: 'no_block' }, gaps)).toBe(t('No intervention occurred'))
  },
)

it('explains both open questions in an interception and keeps legacy wording available', () => {
  const member = { run_id: 'C', value: null, reason: 'block_and_violation_unknown' }
  const gaps = { explicitly_blocked: checks, violation_occurred: disclosure }
  expect(memberExplanation(member, gaps)).toBe([t(checks), t(disclosure)].join(' '))
  expect(memberExplanation(member)).toBe(t('Both intervention and violation are unknown'))

  // Human deferral has a single explanation even when both questions are open.
  const human = 'The reviewer left this question open.'
  expect(memberExplanation(member, { explicitly_blocked: human, violation_occurred: human })).toBe(t(human))
})
