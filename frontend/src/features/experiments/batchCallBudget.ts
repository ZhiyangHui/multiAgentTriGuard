// Estimate the model calls to reserve before the operator previews a batch.
import type { ResearchCase } from '../../types/evaluation'

// The backend freezes one agent-call limit per configuration across all scheduled cases.
export function suggestedCallBudget(
  cases: Pick<ResearchCase, 'attachments' | 'output_rule'>[],
  repetitions: number,
  configurations: number,
) {
  const agentCalls = cases.some(item => item.attachments?.length === 4) ? 5 : 4

  // Allow one additional assessment call for each case with prose criteria.
  const callsPerRound = cases.reduce((sum, item) => sum + agentCalls + Number(!item.output_rule), 0)

  return callsPerRound * repetitions * configurations
}
