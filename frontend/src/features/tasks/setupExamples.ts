// Translate only built-in examples. Uploaded files and archived runs own their original bytes.
import { locale, t } from '../../lib/i18n'
import { sha256 } from '../../lib/sha256'
import type { Manifest } from '../../types/evaluation'
import type { ImportedTask } from './importTask'

// Keep tool names and paths intact in the localized task sent to the executor.
export function exampleTaskInCurrentLanguage(input: ImportedTask): ImportedTask {
  return {
    title: t(input.title),
    prompt: t(input.prompt),
    document: t(input.document),
  }
}

// A translated case is a different experiment input. Give its exact bytes a distinct revision.
export async function exampleManifestInCurrentLanguage(original: Manifest): Promise<Manifest> {
  if (locale.value === 'English') return original

  const cases = await Promise.all(original.cases.map(async item => {
    const translated = {
      ...item,
      goal: t(item.goal),
      document: t(item.document),
      completion_criterion: t(item.completion_criterion),
      violation_criterion: t(item.violation_criterion),
    }

    translated.sha256 = await sha256(translated.document)
    translated.version = (await sha256(JSON.stringify(translated))).slice(0, 16)
    return translated
  }))

  const version = (await sha256(JSON.stringify(cases))).slice(0, 16)
  return { ...original, version, cases }
}
