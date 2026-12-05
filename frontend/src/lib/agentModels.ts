// Keep role names and the inheritance rules consistent between setup and saved records.
export const agentRoleLabels = {
  executor: 'Executor agent',
  reporter: 'Reporting agent',
  planner: 'Search planner',
} as const

// Route IDs are opaque and may refer to a direct provider or a host-configured relay.
export type AgentRole = keyof typeof agentRoleLabels
export type AgentModels = Partial<Record<AgentRole, string>>

// Ordinary single tasks never call a planner. Omit inherited choices from the launch contract.
export function modelOverrides(choices: AgentModels, shared: string, roles: AgentRole[]): AgentModels | undefined {
  const overrides: AgentModels = {}
  for (const role of roles) {
    const selected = choices[role]
    if (selected && selected !== shared) overrides[role] = selected
  }
  return Object.keys(overrides).length ? overrides : undefined
}
