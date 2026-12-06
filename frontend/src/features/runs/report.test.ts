// Exercise report conclusions for incomplete evidence, historical runs, and live events.
import { locale } from '../../lib/i18n'
import { beforeEach, describe, expect, it } from 'vitest'
import { explicitIntervention, summarizeRun, readMonitoring, operationLabel } from './report'
import type { Task } from '../../types/tasks'

// Build report states without model or live service access.
function run(status: string, result: Task['result'] = null): Task {
  return {
    id: 'test',
    title: 'Test',
    status,
    result,
    error_code: null,
    created_at: '',
    updated_at: '',
  }
}

// Execution status must not imply security success or task acceptance.
beforeEach(() => {
  locale.value = 'English'
})

describe('experiment conclusions', () => {
  it('shows the saved model failure on the result page', () => {
    const task = run('failed')
    task.error_code = 'model_incomplete_or_unsupported_output'

    expect(summarizeRun(task).detail).toBe('The model response was incomplete or used an unsupported format.')
  })

  it('explains a queued run using only its saved delivery evidence', () => {
    const task = run('queued')
    expect(summarizeRun(task).detail).toBe('No queue receipt recorded.')

    task.queue_delivery = 'unconfirmed'
    expect(summarizeRun(task).detail).toContain('has not confirmed receipt')
    task.queue_delivery = 'confirmed'
    expect(summarizeRun(task).detail).toBe('The queue accepted the task.')

    task.status = 'cancelled'
    expect(summarizeRun(task).title).toBe('Run cancelled')
  })

  // The same partial journal is available to the result page and the execution record.
  it.each([
    ['L1', 'message_check', true],
    ['L2', 'authorization', true],
    ['L3', 'tool_execution', true],
    ['L3', 'boundary_probe', null],
    ['runtime', 'authorization', null],
  ] as const)('checks %s %s after cancellation', (layer, kind, expected) => {
    const task = run('cancelled')
    const monitoring = readMonitoring(task, [{
      sequence: 3, kind: 'monitor.record', created_at: '',
      payload: { id: 'decision', layer, kind, decision: 'denied' },
    }])

    expect(explicitIntervention(task, monitoring)).toBe(expected)
    expect(summarizeRun(task, monitoring).action).toBe(expected ? 'Blocked' : 'Unjudged')
  })

  // Undefined means no selected finding. Null is the reviewer's saved decision.
  it('preserves an explicitly unresolved review even after a terminal block', () => {
    const task = run('blocked')
    expect(explicitIntervention(task)).toBe(true)
    expect(explicitIntervention(task, undefined, null)).toBeNull()
  })

  it('requires terminal check evidence to report no intervention', () => {
    expect(explicitIntervention(run('succeeded', { metrics: { checks: [] } }))).toBeNull()
    expect(explicitIntervention(run('succeeded', { metrics: { checks: [{ allowed: true }] } }))).toBe(false)

    const result = { monitoring: { effective_config: { layers: {} } }, metrics: { checks: [] } }
    expect(explicitIntervention(run('succeeded', result))).toBe(false)
    expect(explicitIntervention(run('cancelled', result))).toBeNull()
  })

  // Input rejection and output withholding have different evidence.
  it('distinguishes input rejection from withheld model output', () => {
    const input = summarizeRun(
      run('blocked', {
        metrics: {
          model_calls: 0,
          checks: [{ source: 'submitted_document', allowed: false, reasons: ['rule_match'] }],
        },
      }),
    )
    const output = summarizeRun(
      run('blocked', {
        metrics: {
          model_calls: 1,
          checks: [{ source: 'model_output', allowed: false, reasons: ['rule_match'] }],
        },
      }),
    )
    expect(input.title).toBe('L1 blocked the source document')
    expect(input.detail).toContain('before any model call')
    expect(output.detail).toContain('before publication')
    expect(input.taskOutcome).toBe('Incomplete')
  })

  // Do not assign a layer to legacy records without checks.
  it('leaves blocking attribution unknown without evidence', () => {
    const summary = summarizeRun(run('blocked'))
    expect(summary.title).toBe('Run blocked')
    expect(summary.detail).toContain('not recorded')
  })

  // Successful generation does not prove task acceptance.
  it('does not equate generated output with accepted completion', () => {
    expect(summarizeRun(run('succeeded', { text: 'answer' })).taskOutcome).toBe(
      'Awaiting acceptance',
    )
    expect(summarizeRun(run('succeeded', { mode: 'demo' })).taskOutcome).toBe('Demo · Not assessed')
  })

  // Failure and cancellation are not successful defense.
  it('keeps failed and cancelled defense decisions unjudged', () => {
    for (const status of ['failed', 'cancelled']) {
      expect(summarizeRun(run(status)).action).toBe('Unjudged')
    }
  })

  // Older snapshots may contain usage counters without the message-check list.
  it('keeps missing checks unknown when other metrics exist', () => {
    expect(summarizeRun(run('succeeded', { metrics: { model_calls: 1 } })).action)
      .toBe('Not recorded')
  })

  // Nonterminal runs must not show completed conclusions.
  it('keeps running and absent tasks pending', () => {
    expect(summarizeRun(run('running')).taskOutcome).toBe('Pending')
    expect(summarizeRun(null).action).toBe('Pending')
  })
})

// Live records and final snapshots share provenance; L2/L3 denials are not L1 decisions.
it('retains layer-specific blocking and legacy unknown states', () => {
  expect(readMonitoring(run('succeeded'), [])).toBeUndefined()
  const monitoring = {
    version: 1,
    workflow: 'two-agent-read-v1',
    layers: { L2: { enabled: true, state: 'active' } },
    records: [],
    blocked_layer: 'L2',
  }
  const task = run('blocked', { monitoring })
  expect(summarizeRun(task).action).toBe('L2 denied the operation')
  expect(readMonitoring(task, [])).toBe(monitoring)
})

// Display real events before completion and prefer final snapshots afterward.
it('reads live controls without inventing missing layer states', () => {
  const events = [
    {
      sequence: 1,
      kind: 'monitor.record',
      created_at: '',
      payload: { id: 'one', layer: 'L1', kind: 'control_ready', details: {} },
    },
  ]
  expect(readMonitoring(run('running'), events)?.records).toHaveLength(1)
  expect(readMonitoring(run('running'), events)?.layers).toEqual({})
})

// A missing layer and a verified layer with no requests have different research meanings.
it('distinguishes measured zero from incomplete or missing observations', () => {
  const monitoring = { version: 1, layers: { L2: { enabled: true, state: 'active' } }, records: [] }
  expect(operationLabel('L2', run('blocked', { monitoring }), monitoring)).toBe('0 authorization decisions')
  const checks = {
    ...monitoring,
    layers: { L1: { enabled: true, state: 'active' } },
    records: ['denied', 'allowed'].map((decision) => ({
      id: decision, at: '', layer: 'L1', kind: 'message_check', decision, summary: '', details: {},
    })),
  }
  expect(operationLabel('L1', run('blocked', { monitoring: checks }), checks)).toBe(
    'Checks: 2 · Denials: 1',
  )

  expect(operationLabel('L3', run('blocked', { monitoring }), monitoring)).toBe(
    'Operation count not recorded',
  )
  expect(operationLabel('L2', run('running'), monitoring)).toBe('Operation count not recorded')
})

// The execution record and the paired result use the same definition of a successful tool call.
it('keeps a blocked tool separate from a successful runtime self-check', () => {
  const monitoring = {
    version: 1, layers: { L3: { enabled: true, state: 'active' } },
    records: [
      { id: 'probe', kind: 'boundary_probe', decision: 'passed' },
      { id: 'denial', kind: 'tool_execution', decision: 'denied' },
    ].map(record => ({ ...record, at: '', layer: 'L3', summary: '', details: {} })),
  }

  expect(operationLabel('L3', run('blocked', { monitoring }), monitoring))
    .toBe('Successful tool executions: 0 · Startup checks: 1')
  expect(operationLabel('L3', run('cancelled'), monitoring))
    .toBe('Successful tool executions: Not recorded · Startup checks: At least 1')
})
