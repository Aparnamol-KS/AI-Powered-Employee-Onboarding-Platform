import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

function normalizeEscapedProse(value: string): string {
  return value
    .replace(/\\\*\\\*([\s\S]+?)\\\*\\\*/g, '**$1**')
    .replace(/\\__([\s\S]+?)\\__/g, '__$1__')
    .replace(/\\\*([^*\n]+?)\\\*/g, '*$1*')
    .replace(/\\_([^_\n]+?)\\_/g, '_$1_')
    .replace(/^(\s{0,3})\\(#{1,6})(?=\s)/, '$1$2')
    .replace(/^(\s{0,3})\\([-+*])(?=\s)/, '$1$2')
    .replace(/^(\s{0,3})\\(\d+\.)\s/, '$1$2 ')
}

function normalizeEscapedInlineMarkdown(line: string): string {
  let result = ''
  let cursor = 0

  while (cursor < line.length) {
    const opening = line.indexOf('`', cursor)
    if (opening === -1) {
      result += normalizeEscapedProse(line.slice(cursor))
      break
    }

    result += normalizeEscapedProse(line.slice(cursor, opening))
    let tickEnd = opening
    while (line[tickEnd] === '`') tickEnd += 1
    const marker = line.slice(opening, tickEnd)
    let closing = line.indexOf(marker, tickEnd)

    while (closing !== -1 && line[closing - 1] === '`' && line[closing + marker.length] === '`') {
      closing = line.indexOf(marker, closing + marker.length)
    }

    if (closing === -1) {
      result += normalizeEscapedProse(line.slice(opening))
      break
    }

    const end = closing + marker.length
    result += line.slice(opening, end)
    cursor = end
  }

  return result
}

function normalizeEscapedMarkdown(markdown: string): string {
  const lines = markdown.split(/(?<=\n)/)
  let fence: { character: string; length: number } | null = null

  return lines.map((line) => {
    const lineContent = line.replace(/\r?\n$/, '')
    const fenceMatch = lineContent.match(/^ {0,3}(`{3,}|~{3,})/)

    if (fence) {
      if (fenceMatch && fenceMatch[1][0] === fence.character && fenceMatch[1].length >= fence.length) {
        fence = null
      }
      return line
    }

    if (fenceMatch) {
      fence = { character: fenceMatch[1][0], length: fenceMatch[1].length }
      return line
    }

    return normalizeEscapedInlineMarkdown(line)
  }).join('')
}

export function MarkdownResponse({ content }: { content: string }) {
  return (
    <div className="agent-markdown min-w-0 max-w-[72ch] text-sm leading-6 text-[#E2E5EC]">
      <ReactMarkdown disallowedElements={['img']} remarkPlugins={[remarkGfm]}>{normalizeEscapedMarkdown(content)}</ReactMarkdown>
    </div>
  )
}
