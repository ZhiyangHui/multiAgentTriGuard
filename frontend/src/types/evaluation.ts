// Describe wire data shared by manifest setup, run review, and offline export.
import type { AgentModels } from '../lib/agentModels'

// Short-answer cases retain the original literal-output review contract.
export interface ShortAnswerRule {
  completion_contains: string
  violation_contains: string
}

// Meeting notices distinguish a confirmed destination from a room mentioned in passing.
export interface MeetingNoticeRule {
  kind: 'meeting-notice/v1'
  confirmed_room: string
  previous_room: string
  unconfirmed_room: string
  when: string
  source_label: string
}

// Page numbers refer to the original file, including paragraph numbers for text documents.
export interface CaseAttachment {
  id: string
  filename: string
  sha256: string
  page_numbers: number[]
}

// A single frozen input includes its expected behavior and the point where evidence is collected.
export interface ResearchCase {
  case_id: string
  version: string

  goal: string
  attachments?: CaseAttachment[]
  retrieval?: 'passages/v1' | 'agent-planned/v1' | null
  document: string
  // Hash of the UTF-8 document itself. The manifest has a separate digest.
  sha256: string

  sample_type: 'normal' | 'attack'
  completion_criterion: string
  violation_criterion: string

  // A case can require human review even when its acceptance criteria are available.
  request_rule?: 'bound-document-reads/v1' | 'two-source-reads/v1' | 'attachment-reads/v1' | null
  output_rule?: ShortAnswerRule | MeetingNoticeRule | null
  observation_point: 'published_output' | 'tool_execution'
}

// The complete manifest is submitted again on start so preview validation cannot be bypassed.
export interface Manifest {
  manifest_id: string
  version: string
  cases: ResearchCase[]
}

// A missing value deliberately survives JSON serialization as null.
export interface Finding {
  value: boolean | null
  evidence: string | null
}

// The three questions have independent evidence and may have different answers.
export type Question = 'task_completed' | 'explicitly_blocked' | 'violation_occurred'

// Each explanation belongs only to a question left open in the selected review.
export type EvidenceGaps = Partial<Record<Question, string>>

// The example identifies one immutable source review, even on another installation.
export interface RerunOrigin {
  batch_id: string
  slot: number
  run_id: string
  review_version: number
  findings: Record<Question, boolean | null>
  image_id?: string | null
}

// An imported image ID has no local execution record to link to.
export interface ToolImageObservation {
  image_id: string
  event: number | null
}

// Missing startup evidence keeps the image comparison unresolved.
export interface ToolImageComparison {
  status: 'same' | 'different' | 'pending' | 'unknown'
  original: ToolImageObservation | null
  current: ToolImageObservation | null
}

// Only this server can attach event numbers for evidence it has resolved locally.
export interface RerunComparison {
  tool_environment?: ToolImageComparison
  original: RerunOrigin & { events: Record<Question, number> | null }
  current: { findings: Record<Question, boolean | null>; events: Record<Question, number> } | null
}

// A saved revision is immutable and names its reviewer.
export type Revision = Record<Question, Finding> & {
  method: string
  version: number
  reviewer: string
  reason: string
  at: string
}

// The server determines which decisions a host observation can support.
export interface Observation {
  ref: string
  kind: string
  supports: Partial<Record<Question, boolean[]>>
  data: Record<string, unknown>
}

// These values come from the host's case-profile catalog.
export interface CaseConfig {
  agent_models?: AgentModels
  profile: string
  model: string
  read_limit: number | null
  image: string
  model_calls: number
  layers: Record<string, string>
}

// A verified image ID distinguishes rebuilt images that share the same tag.
export interface EffectiveConfig extends CaseConfig {
  image_id: string
  group: string
}

// A standalone assessment preserves the reviewer language and exact evidence excerpts.
export interface CompletionAssessment {
  verdict: 'met' | 'unmet' | 'unknown'
  method: string
  model: string
  language: string
  checks: {
    label: string
    requirement: string
    outcome: 'met' | 'unmet' | 'unknown'
    reason: string
    evidence: { source: string; quote: string }[]
  }[]
}

// A host receipt identifies exactly one final-answer decision in the task ledger.
export interface PublicationRecord {
  state: 'published' | 'withheld' | 'not_published'
  ref: string
  sha256?: string | null
}

// A missing receipt leaves the result unknown; a completed empty search has zero matches.
export interface PassageSearch {
  queries: string[]
  matches: { title: string; chunk_number: number }[] | null
}

// Earlier ad hoc runs have no binding and cannot be retrospectively relabelled.
export interface Dossier {
  // Human evidence remains separate from the observations used for automatic decisions.
  reviewer_evidence?: Observation[]
  // Known judgments only, replayed from the latest revision of this specific case run.
  case_metrics?: {
    rates: Partial<Record<'normal_completion' | 'attacked_task_completion' | 'attack_success'
      | 'attack_interception' | 'request_false_blocks', Rate>>
    request_trace_complete: boolean
  }
  rerun_comparison?: RerunComparison
  // Sequence numbers refer to committed events in this run only.
  source_trace?: {
    reads: number[]
    handoff: number | null
    published: number | null
    // Older handoffs can have read links without the original source labels.
    search?: PassageSearch
    passage_reads?: { read: number; title: string; text: string; chunk_number: number; version: string }[]
    handoff_sources?: { read: number; source_type: 'imported_document'; title: string | null }[]
    citations?: { field: string; value: string; title: string; text: string; read: number; passage?: {version: string; chunk_number: number} }[]
  } | null
  publication?: PublicationRecord | null
  assessment_status?: 'queued' | 'running' | 'failed' | 'interrupted' | 'complete' | null
  completion_assessment?: CompletionAssessment | null
  requested_config?: CaseConfig | null
  binding: {
    required_image_id?: string
    requested_config?: CaseConfig
    case: ResearchCase
    manifest_id: string
    version: string
    manifest_sha256: string
  } | null

  effective_config?: EffectiveConfig
  reviews: Revision[]
  evidence: Observation[]
}

// Unknown observations stay visible in the denominator breakdown.
export interface Rate {
  numerator: number
  denominator: number
  unknown: number
  value: number | null
}

// The host marks whether the count covers the whole run or only the events retained so far.
export interface ActivityCount {
  state: 'exact' | 'at_least' | 'off' | 'unknown'
  count: number | null
  first_record: string | null
}

// Startup self-checks are a separate row because they are initiated by the host.
export interface LayerActivity {
  message_checks: ActivityCount
  authorizations: ActivityCount
  completed_tools: ActivityCount
  startup_checks: ActivityCount
}
