// Check how the agent timeline distinguishes a model request from its receipt and a real tool action.
import { afterEach, expect, it } from 'vitest'
import { locale, t } from '../../lib/i18n'
import type { ModelUsage } from '../../types/tasks'
import { agentActivity } from './agentActivity'
import type { MonitorRecord } from './report'

const previousLocale = locale.value
afterEach(() => { locale.value = previousLocale })

// Use separate event IDs even for two observations of the same provider call.
function observation(kind: string, call: string | null, details: MonitorRecord['details'] = {}): MonitorRecord {
  return {
    id: kind + '-' + call, at: '', layer: 'agent', agent: 'executor', kind, call_id: call,
    summary: 'Agent requested a tool', decision: kind === 'model_request' ? 'started' : 'completed', details,
  }
}

it.each(['Simplified Chinese', 'Traditional Chinese', 'English'] as const)(
  'labels both ends of the same call and explains the returned usage in %s', language => {
    locale.value = language
    const request = observation('model_request', 'model')
    const response = observation('model_response', 'model', {
      tool_requests: 1, usage: { prompt_tokens: 453, completion_tokens: 41, total_tokens: 494 },
    })
    const tool = observation('tool_request', 'tool', { tool: 'read_file' })
    const usage: ModelUsage = {
      calls: [{ call_id: 'model', state: 'measured', tokens: 494 }], known_tokens: 494, total_tokens: 494,
    }

    const [sent, received, proposed] = agentActivity([request, response, tool], usage)
    const role = t('Executor agent')
    const call = t('Call {0}', 1)

    expect(sent.title).toBe(call + ' · ' + t('{0} sent a request to the model', role))
    expect(sent.tokens).toBe('')
    expect(received.title).toBe(call + ' · ' + t('The model replied to {0}', role))
    expect(received.detail).toBe(t('The model suggested one tool call.'))
    expect(received.tokens).toBe(t('{0} input + {1} output = {2} tokens', 453, 41, 494))
    expect(proposed.record).toBe(tool)
    expect(proposed.detail).toBe(t('Agent requested a tool'))
  },
)

it('pairs interleaved live replies by ID and leaves an orphan unnumbered', () => {
  const rows = agentActivity([
    observation('model_request', 'first'), observation('model_request', 'second'),
    observation('model_response', 'second', { tool_requests: 0 }),
    observation('model_response', null), observation('model_response', 'first'),
  ], undefined, true)

  expect(rows[2].title).toContain(t('Call {0}', 2))
  expect(rows[2].detail).toBe(t('The reply did not request a tool.'))
  expect(rows[3].title).toBe(t('The model replied to {0}', t('Executor agent')))
  expect(rows[3].detail).toBe(t('The model replied. This record does not say whether it requested a tool.'))
  expect(rows[4].title).toContain(t('Call {0}', 1))
})

it('preserves an unverified receipt instead of claiming the provider reported zero tokens', () => {
  const response = observation('model_response', 'model', {
    usage: { total_tokens: 0, prompt_tokens: 10, completion_tokens: 1 },
  })
  const usage: ModelUsage = {
    calls: [{ call_id: 'model', state: 'no_usage', tokens: null }], known_tokens: null, total_tokens: null,
  }

  const [row] = agentActivity([response], usage)
  expect(row.tokens).toBe(t('Response did not provide usable token counts'))
})
