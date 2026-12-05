// Check the exact role selections serialized by setup for each workflow.
import { expect, it } from 'vitest'
import { modelOverrides, type AgentRole } from './agentModels'

const normalRoles: AgentRole[] = ['executor', 'reporter']

it('keeps the historical launch payload when every active agent inherits', () => {
  expect(modelOverrides({}, 'shared', normalRoles)).toBeUndefined()
  expect(modelOverrides({ executor: 'shared', planner: 'unused' }, 'shared', normalRoles)).toBeUndefined()
})

it('sends independent choices only for participating roles', () => {
  const choices = { planner: 'planner-v2', executor: 'shared', reporter: 'relay:report' }
  expect(modelOverrides(choices, 'shared', normalRoles)).toEqual({ reporter: 'relay:report' })
  expect(modelOverrides(choices, 'shared', [...normalRoles, 'planner'])).toEqual({
    reporter: 'relay:report', planner: 'planner-v2',
  })
})
