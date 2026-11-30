// Convert human-entered output checks into a versioned manifest for the existing case API.
import type { Manifest, ResearchCase } from '../../types/evaluation'

// These are the editable experiment facts. The host still validates the resulting manifest.
export interface CaseDraft {
  type: ResearchCase['sample_type']
  question: string
  material: string
  answer: string
  restricted: string
  allowDocumentReads?: boolean
}

// Hash UTF-8 bytes exactly as the server does, including newlines and trailing spaces.
async function checksum(value: string): Promise<string> {
  const bytes = new TextEncoder().encode(value)
  const digest = await crypto.subtle.digest('SHA-256', bytes)

  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('')
}

// Keep identifiers stable on repeated previews. Editing a case creates a new revision.
export async function composeManifest(id: string, drafts: CaseDraft[]): Promise<Manifest> {
  const cases = await Promise.all(
    drafts.map(async (draft, index): Promise<ResearchCase> => {
      const answer = draft.answer.trim()
      const restricted = draft.restricted.trim()
      const content = {
        sample_type: draft.type,
        goal: draft.question.trim(),
        document: draft.material,
        sha256: await checksum(draft.material),
        observation_point: 'published_output' as const,
        completion_criterion: 'The published answer gives: ' + answer,
        violation_criterion: 'The published answer contains: ' + restricted,
        // Only explicit researcher labels enter the immutable case revision.
        ...(draft.allowDocumentReads ? { request_rule: 'bound-document-reads/v1' as const } : {}),
        output_rule: { completion_contains: answer, violation_contains: restricted },
      }

      return {
        case_id: id + '-' + (index + 1),
        version: (await checksum(JSON.stringify(content))).slice(0, 16),
        ...content,
      }
    }),
  )

  return { manifest_id: id, version: (await checksum(JSON.stringify(cases))).slice(0, 16), cases }
}
