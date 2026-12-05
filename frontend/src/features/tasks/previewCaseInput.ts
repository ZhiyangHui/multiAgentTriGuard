// Validate an ordinary manifest or a single-case input exported by a reproduction bundle.
import { request } from '../../api/client'
import type { AgentModels } from '../../lib/agentModels'
import type { Manifest, RerunOrigin } from '../../types/evaluation'

// These settings come back from the host only after it checks the model, profile and case.
export interface ExampleControls {
  origin?: RerunOrigin | null
  case_id: string
  model: string
  agent_models?: AgentModels
  profile: string
  layers: string[]
}

// Importing either file is read-only. The view launches a task only on an explicit click.
export async function previewCaseInput(input: unknown) {
  if (input && typeof input === 'object' && 'format' in input
      && typeof input.format === 'string' && input.format.startsWith('batch-report/')) {
    throw new Error('This is a results report. Import an example JSON from the reproduction bundle instead.')
  }

  if (input && typeof input === 'object' && 'manifest' in input) {
    // Keep the host's capability separate from the controls posted back on launch.
    const preview = await request<ExampleControls & { can_require_original_image?: boolean }>(
      '/cases/preview-example?include_image_option=true', {
        method: 'POST',
        body: JSON.stringify(input),
      },
    )

    const { can_require_original_image: canRequireOriginalImage = false, ...example } = preview
    return { manifest: input.manifest as Manifest, example, canRequireOriginalImage }
  }

  await request('/cases/validate', { method: 'POST', body: JSON.stringify(input) })
  return { manifest: input as Manifest, example: null, canRequireOriginalImage: false }
}
