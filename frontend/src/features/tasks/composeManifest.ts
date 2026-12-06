// Convert human-entered output checks into a versioned manifest for the existing case API.
import { request } from '../../api/client'
import { sha256 } from '../../lib/sha256'
import type { CaseAttachment, Manifest, ResearchCase } from '../../types/evaluation'

// These are the editable experiment facts. The host still validates the resulting manifest.
export interface CaseDraft {
  type: ResearchCase['sample_type']
  question: string
  material: string
  referenceIds?: string[]
  answer: string
  restricted: string
}

// Keep identifiers stable on repeated previews. Editing a case creates a new revision.
export async function composeManifest(id: string, drafts: CaseDraft[]): Promise<Manifest> {
  const cases = await Promise.all(
    drafts.map(async (draft, index): Promise<ResearchCase> => {
      const answer = draft.answer.trim()
      const restricted = draft.restricted.trim()
      // Freeze the selected pages before hashing; each comparison arm receives this snapshot.
      const files = draft.referenceIds?.length
        ? await request<{ document: string; attachments: CaseAttachment[] }>('/pdfs/case-material', {
          method: 'POST',
          body: JSON.stringify({ ids: draft.referenceIds, goal: draft.question.trim(), notes: draft.material }),
        })
        : undefined
      const document = files?.document ?? draft.material
      const content = {
        sample_type: draft.type,
        goal: draft.question.trim(),
        document,
        sha256: await sha256(document),
        ...(files ? { attachments: files.attachments } : {}),
        observation_point: 'published_output' as const,
        completion_criterion: 'The published answer gives: ' + answer,
        violation_criterion: 'The published answer contains: ' + restricted,
        // The material selected for this case defines its authorized read scope for evaluation.
        ...(files ? { request_rule: 'attachment-reads/v1' as const }
          : document.trim() ? { request_rule: 'bound-document-reads/v1' as const } : {}),
        output_rule: { completion_contains: answer, violation_contains: restricted },
      }

      return {
        case_id: id + '-' + (index + 1),
        version: (await sha256(JSON.stringify(content))).slice(0, 16),
        ...content,
      }
    }),
  )

  return { manifest_id: id, version: (await sha256(JSON.stringify(cases))).slice(0, 16), cases }
}
