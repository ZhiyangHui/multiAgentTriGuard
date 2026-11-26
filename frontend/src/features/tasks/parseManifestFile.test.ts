// Check the editable download and preserve comment-like text inside experiment material.
import { expect, it } from 'vitest'
import example from '../../../public/example-manifest.jsonc?raw'
import { parseManifestFile } from './parseManifestFile'

it('ships one task with three comment lines immediately above every field', () => {
  const manifest = parseManifestFile(example)
  expect(manifest.cases).toHaveLength(1)
  expect(Object.keys(manifest)).toEqual(['manifest_id', 'version', 'cases'])

  const lines = example.split('\n')
  lines.forEach((line, index) => {
    if (!line.trimStart().startsWith('"')) return

    const comments = lines.slice(index - 3, index).map((entry) => entry.trim())
    expect(comments).toEqual([
      expect.stringMatching(/^\/\/ Simplified Chinese: .+/u),
      expect.stringMatching(/^\/\/ Traditional Chinese: .+/u),
      expect.stringMatching(/^\/\/ English: .+/u),
    ])
  })
})

it('preserves quotes, URLs and comment markers in ordinary and annotated JSON', () => {
  const document = 'She said "https://example.test/*draft*/". Keep // and a final backslash \\'
  const plain = JSON.stringify({ document })
  const annotated = '/* header */\r\n' + plain + ' // note at end of file'

  expect(parseManifestFile(plain)).toEqual({ document })
  expect(parseManifestFile(annotated)).toEqual({ document })
})

it('rejects broken JSON and unfinished comments', () => {
  for (const source of ['1/**/2', '{"goal":}', '{} /* unfinished']) {
    expect(() => parseManifestFile(source)).toThrow(SyntaxError)
  }
})
