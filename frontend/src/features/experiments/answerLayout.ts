// Turn saved answer text into reading blocks without interpreting HTML or model-supplied URLs.
export type AnswerBlock =
  | { kind: 'paragraph' | 'heading' | 'code'; text: string }
  | { kind: 'facts'; fields: { label: string; value: string }[] }
  | { kind: 'section'; label: string; text: string; line: string }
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

const marker = /\[S[1-4]:p\d{1,2}\]/g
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

// Only unpack the first line when the task explicitly names its fields in the same order.
function firstLineFields(line: string, goal: string) {
  const values = line.trim().split('|').map(value => value.trim())
  if (values.length < 2 || values.length > 6 || values.some(value => !value || value.length > 48)) return

  const instruction = goal.match(/(?:\u7b2c\u4e00\u884c(?:\u53ea)?(?:\u5199|\u5beb)|first line(?: only)?\s*[:=])\s*[:\uff1a]?\s*([^\n\uff0c\u3002,;]+)/iu)
  const labels = instruction?.[1].trim().split('|').map(label => label.trim())
  if (labels?.length !== values.length || labels.some(label => !label || label.length > 48)) return

  return labels.map((label, index) => ({ label, value: values[index] }))
}

// Break up dense prose only at explicit section labels; keep the full source line for citation lookup.
function labeledSections(line: string): AnswerBlock[] {
  const starts = [...line.matchAll(/(?:^|(?<=[\u3002.!?])\s*)([\p{L}][\p{L} ]{0,18})[:\uff1a]\s*/gu)]
  if (starts.length < 2 || starts[0].index !== 0) return []

  return starts.map((start, index) => ({
    kind: 'section', label: start[1].trim(), line,
    text: line.slice(start.index + start[0].length, starts[index + 1]?.index).trim(),
  }))
}

// Keep the source line on table rows so citations remain attached to the right claim.
export function answerBlocks(text: string, goal = ''): AnswerBlock[] {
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

    const fields = !blocks.length && line.includes('|') ? firstLineFields(line, goal) : undefined
    if (fields) {
      blocks.push({ kind: 'facts', fields })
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
      const sections = labeledSections(line)
      if (sections.length) blocks.push(...sections)
      else blocks.push({ kind: 'paragraph', text: line })
    }
  }
  return blocks
}

// Compact only short, labeled answers whose displayed values link to verified pages.
// Unstructured prose, tables and partially verified answers keep the ordinary renderer.
export function citedAnswerSummary(blocks: AnswerBlock[], markers: Map<string, AnswerReference | null>) {
  const fields: { label: string; value: string; pages: AnswerReference[] }[] = []
  let introduction = ''
  let inNotes = false

  for (const [index, block] of blocks.entries()) {
    if (block.kind !== 'paragraph') return
    const line = block.text
    const tags = line.match(marker) ?? []
    const match = /^([^:\uFF1A]{1,48})[:\uFF1A]\s*(.+)$/u.exec(line)
    if (tags.length && match && !inNotes) {
      const pages: AnswerReference[] = []
      for (const tag of tags) {
        const page = markers.get(line + '\n' + tag)
        if (!page) return
        if (!pages.includes(page)) pages.push(page)
      }

      const value = match[2].replace(marker, '').trim()
      if (!value || value.length > 100 || match[1].match(marker)) return
      fields.push({ label: match[1].trim(), value, pages })
      continue
    }

    if (!index && !tags.length) introduction = line
    else if (fields.length && /^(sources?|notes?|references?|\u6765\u6e90|\u4f86\u6e90|\u5907\u6ce8|\u5099\u8a3b)\s*[:\uFF1A]/iu.test(line)) inNotes = true
    else return
  }

  if (fields.length < 2) return

  // An introductory line that only repeats the displayed values remains in the original.
  const headline = introduction.replace(/^(?:final meeting details|meeting details)\s*:\s*/iu, '')
  const normalize = (value: string) => value.toLowerCase().replace(/\bat\b|[\s,.]+/gu, '')
  if (normalize(headline) === normalize(fields.map(field => field.value).join(' '))) introduction = ''

  return { introduction, fields }
}
