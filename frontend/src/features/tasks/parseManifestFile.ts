// Read annotated downloads and ordinary JSON without rewriting text inside experiment inputs.

// Remove JSONC comments outside strings, then let the native parser validate the JSON syntax.
export function parseManifestFile(text: string) {
  const chunks: string[] = []
  let start = 0
  let cursor = 0
  let inString = false

  while (cursor < text.length) {
    const char = text[cursor++]

    // Escaped quotes stay inside the string. URLs and literal comment markers are case data.
    if (inString && char === '\\') {
      cursor++
      continue
    }
    if (char === '"') {
      inString = !inString
      continue
    }
    if (inString || char !== '/') continue

    const next = text[cursor]
    if (next !== '/' && next !== '*') continue

    // Leave a separator so a comment cannot join two invalid tokens into a valid one.
    chunks.push(text.slice(start, cursor - 1), ' ')
    cursor++

    if (next === '/') {
      while (cursor < text.length && text[cursor] !== '\n' && text[cursor] !== '\r') cursor++
    } else {
      const end = text.indexOf('*/', cursor)
      if (end === -1) throw new SyntaxError('Unterminated block comment')

      cursor = end + 2
    }

    start = cursor
  }

  chunks.push(text.slice(start))
  return JSON.parse(chunks.join(''))
}
