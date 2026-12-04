// Result and evidence links carry the same parent experiment through direct navigation.
import { useRoute, type LocationQuery, type LocationQueryValue } from 'vue-router'

// The history API identifies experiments by their source and immutable ID.
export type ExperimentKind = 'single' | 'batch'

// Stable URL values let a result keep its place when the interface language changes.
export const batchViews = {
  'Individual results': 'runs',
  'Case comparison': 'compare',
  'Evaluation metrics': 'metrics',
  'False blocks': 'false-blocks',
} as const

// A tab may be unavailable for an older batch that did not record the required evidence.
export type BatchSection = keyof typeof batchViews

// Case positions in a frozen manifest and repetition numbers both start at one.
export function positivePosition(value: LocationQueryValue | LocationQueryValue[] | undefined) {
  if (typeof value !== 'string' || !/^[1-9]\d*$/.test(value)) return undefined

  const position = Number(value)
  return Number.isSafeInteger(position) ? position : undefined
}

// Only carry the report's own controls. Event, record and review belong to the evidence page.
function reportQuery(query: LocationQuery = {}): LocationQuery {
  if (!Object.values(batchViews).some(view => view === query.view)) return {}

  const saved: LocationQuery = { view: query.view }
  if (query.view === batchViews['Case comparison']) {
    if (positivePosition(query.case)) saved.case = query.case
    if (positivePosition(query.repeat)) saved.repeat = query.repeat
  }

  return saved
}

// All launch and history entry points open the same result component.
export function resultLocation(kind: ExperimentKind, id: string, query?: LocationQuery) {
  return { name: 'experiment-result', params: { kind, id }, query: kind === 'batch' ? reportQuery(query) : {} }
}

// Keep the parent ID in the record URL so a bookmarked decision can return to its batch.
export function useRecordLink() {
  const route = useRoute()

  return (id: string, evidence?: string | { event: string | undefined } | { review: 'manual' } | null) => ({
    name: 'execution-record',
    params: { kind: route.params.kind, experimentId: route.params.id, id },
    query: {
      ...(typeof evidence === 'string' ? { record: evidence } : evidence),
      ...(route.params.kind === 'batch' ? reportQuery(route.query) : {}),
    },
  })
}
