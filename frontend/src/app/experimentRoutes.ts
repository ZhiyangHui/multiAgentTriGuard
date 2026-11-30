// Result and evidence links carry the same parent experiment through direct navigation.
import { useRoute } from 'vue-router'

// The history API identifies experiments by their source and immutable ID.
export type ExperimentKind = 'single' | 'batch'

// All launch and history entry points open the same result component.
export function resultLocation(kind: ExperimentKind, id: string) {
  return { name: 'experiment-result', params: { kind, id } }
}

// Keep the parent ID in the record URL so a bookmarked decision can return to its batch.
export function useRecordLink() {
  const route = useRoute()

  return (id: string, record?: string | null) => ({
    name: 'execution-record',
    params: { kind: route.params.kind, experimentId: route.params.id, id },
    query: record ? { record } : {},
  })
}
