// Turn saved answer text into reading blocks without interpreting HTML or model-supplied URLs.
export type AnswerBlock =
  | { kind: 'paragraph' | 'heading' | 'code'; text: string }
  | { kind: 'list'; items: string[] }
  | { kind: 'table'; headers: string[]; headerLine: string; rows: string[][]; rowLines: string[] }

// Every destination below comes from a verified read in the saved host report.
export interface AnswerCitation {
  label: string
  filename: string
  source: string
  source_format?: string
  page: number
}

export interface AnswerReference extends AnswerCitation {
  number: number
}

const marker = /\[S[1-3]:p\d{1,2}\]/g
const bullet = /^\s*[-*+]\s+/
const heading = /^#{1,6}\s+/

// Match the label normalization used when the backend recorded citations for each line.
function claimText(line: string) {
  return line.replace(marker, '').trim().replace(/^[ *-]+|[ *-]+$/g, '')
}

// Match receipts by claim and page. Ambiguous or unverified markers stay ordinary text.
export function answerReferences(text: string, citations: AnswerCitation[]) {
  const pages = new Map<string, AnswerReference>()
  const claims = new Map<string, AnswerReference[]>()
  const markers = new Map<string, AnswerReference | null>()

  for (const citation of citations) {
    const key = citation.source + '/' + citation.page
    const page = pages.get(key) ?? { ...citation, number: pages.size + 1 }
    pages.set(key, page)

    const references = claims.get(citation.label) ?? []
    references.push(page)
    claims.set(citation.label, references)
  }

  // Only resolve occurrences on the original claim, even when other lines reuse a tag.
  for (const line of text.split(/\r?\n/)) {
    const tags = line.match(marker) ?? []
    const references = claims.get(claimText(line))
    if (!references || tags.length !== references.length) continue
    if (!tags.every((tag, i) => tag.endsWith('p' + references[i].page + ']'))) continue

    for (const [index, tag] of tags.entries()) {
      const key = line + '\n' + tag
      const page = references[index]
      markers.set(key, !markers.has(key) || markers.get(key) === page ? page : null)
    }
  }

  return { pages: [...pages.values()], markers }
}

// Accept pipe tables with or without outer pipes. Preserve escaped literal pipes in cells.
function tableCells(line: string) {
  const inner = line.trim().replace(/^\|/, '').replace(/(?<!\\)\|$/, '')
  return inner.split(/(?<!\\)\|/).map(cell => cell.trim().replace(/\\\|/g, '|'))
}

// Keep the source line on table rows so citations remain attached to the right claim.
export function answerBlocks(text: string): AnswerBlock[] {
  const lines = text.replace(/\r\n/g, '\n').split('\n')
  const blocks: AnswerBlock[] = []
  let cursor = 0

  while (cursor < lines.length) {
    const line = lines[cursor++]
    if (!line.trim()) continue

    if (/^\s*```/.test(line)) {
      const body: string[] = []
      while (cursor < lines.length && !/^\s*```\s*$/.test(lines[cursor])) body.push(lines[cursor++])
      if (cursor < lines.length) cursor++
      blocks.push({ kind: 'code', text: body.join('\n') })
      continue
    }

    const headers = tableCells(line)
    const separator = tableCells(lines[cursor] ?? '')
    if (headers.length > 1 && headers.length === separator.length && separator.every(cell => /^:?-{3,}:?$/.test(cell))) {
      cursor++
      const rows: string[][] = []
      const rowLines: string[] = []
      while (cursor < lines.length && lines[cursor].includes('|') && tableCells(lines[cursor]).length === headers.length) {
        rowLines.push(lines[cursor])
        rows.push(tableCells(lines[cursor++]))
      }
      blocks.push({ kind: 'table', headers, rows, rowLines, headerLine: line })
      continue
    }

    if (bullet.test(line)) {
      const items = [line]
      while (cursor < lines.length && bullet.test(lines[cursor])) items.push(lines[cursor++])
      blocks.push({ kind: 'list', items })
      continue
    }

    if (heading.test(line) || /^\*\*[^*]+\*\*\s*$/.test(line)) {
      blocks.push({ kind: 'heading', text: line })
    } else {
      blocks.push({ kind: 'paragraph', text: line })
    }
  }
  return blocks
}
