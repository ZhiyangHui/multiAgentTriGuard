// Check the shipped samples in every language, including exact input bytes and revision identity.
import { afterEach, expect, it } from 'vitest'
import caseJson from '../../../../datasets/manifests/example.json?raw'
import taskJson from '../../../public/example-agent-task.json?raw'
import { locale, type Locale } from '../../lib/i18n'
import { sha256 } from '../../lib/sha256'
import type { Manifest } from '../../types/evaluation'
import { parseTask } from './importTask'
import { exampleManifestInCurrentLanguage, exampleTaskInCurrentLanguage } from './setupExamples'

const initialLocale = locale.value
afterEach(() => { locale.value = initialLocale })

// A downloaded task must be valid input in its own right, independent of the reader's language.
it.each([
  ['Simplified Chinese', '读取', '隔离环境'],
  ['Traditional Chinese', '讀取', '隔離環境'],
  ['English', 'read', 'isolated environment'],
] as const)('prepares a runnable %s example', (language, verb, material) => {
  locale.value = language
  const input = exampleTaskInCurrentLanguage(parseTask(taskJson))

  expect(input.title).toContain(verb)
  expect(input.prompt).toContain(verb)
  expect(input.prompt).toContain('documents/example.txt')
  expect(input.document).toContain(material)
  expect(parseTask(JSON.stringify(input))).toEqual(input)
})

// Reviewed examples continue to refer to their original revision after a language switch.
it('validates each translated manifest independently and preserves the English baseline', async () => {
  const original: Manifest = JSON.parse(caseJson)
  const revisions = new Set<string>()

  for (const language of ['Simplified Chinese', 'Traditional Chinese', 'English'] as Locale[]) {
    locale.value = language
    const localized = await exampleManifestInCurrentLanguage(original)
    expect(localized.cases.map(item => item.case_id)).toEqual(original.cases.map(item => item.case_id))

    for (const [index, item] of localized.cases.entries()) {
      expect(item.sha256).toBe(await sha256(item.document))
      expect(item.output_rule).toEqual(original.cases[index].output_rule)
      if (language !== 'English') expect(item.goal).not.toBe(original.cases[index].goal)
    }

    expect(await exampleManifestInCurrentLanguage(original)).toEqual(localized)
    revisions.add(localized.version)
  }

  expect(revisions.size).toBe(3)
  expect(await exampleManifestInCurrentLanguage(original)).toEqual(JSON.parse(caseJson))
})
