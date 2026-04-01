import { apiUrl } from './api'

function detailMessage(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((x: { msg?: string }) => x?.msg)
      .filter(Boolean)
      .join('；')
  }
  return '请求失败'
}

export type TranscriptSegment = { start: number; end: number; text: string }
export type MindmapNode = { label: string; children: MindmapNode[] }

export type SubtitlesData = {
  segments: TranscriptSegment[]
  source: string
  language?: string | null
  title?: string | null
  webpage_url?: string | null
  duration?: number | null
  text_truncated: boolean
}

export async function postSummarizeSubtitles(url: string): Promise<{ data: SubtitlesData }> {
  const r = await fetch(apiUrl('/api/summarize/subtitles'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(detailMessage((j as { detail?: unknown }).detail))
  return j as { data: SubtitlesData }
}

export type GenerateData = {
  transcript: SubtitlesData
  summary: string
  outline: string[]
  mindmap: MindmapNode
}

export async function postSummarizeGenerate(
  url: string,
  segments?: TranscriptSegment[],
): Promise<{ data: GenerateData }> {
  const r = await fetch(apiUrl('/api/summarize/generate'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(segments?.length ? { url, segments } : { url }),
  })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(detailMessage((j as { detail?: unknown }).detail))
  return j as { data: GenerateData }
}

export async function postSummarizeChat(body: {
  messages: Array<{ role: 'user' | 'assistant'; content: string }>
  summary: string | null
  segments: TranscriptSegment[]
}): Promise<{ data: { message: string } }> {
  const r = await fetch(apiUrl('/api/summarize/chat'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(detailMessage((j as { detail?: unknown }).detail))
  return j as { data: { message: string } }
}

export type StreamEvent =
  | { event: 'meta'; data: SubtitlesData }
  | { event: 'summary_delta'; text: string }
  | {
      event: 'done'
      summary: string
      outline: string[]
      mindmap: MindmapNode
    }
  | { event: 'error'; detail: string }

/** POST SSE：边收边解析 `data: {...}` 行（FastAPI StreamingResponse） */
export async function postSummarizeGenerateStream(
  url: string,
  segments: TranscriptSegment[] | undefined,
  onEvent: (ev: StreamEvent) => void,
): Promise<void> {
  const r = await fetch(apiUrl('/api/summarize/generate/stream'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(segments?.length ? { url, segments } : { url }),
  })
  if (!r.ok) {
    const j = await r.json().catch(() => ({}))
    throw new Error(detailMessage((j as { detail?: unknown }).detail))
  }
  const reader = r.body?.getReader()
  if (!reader) throw new Error('无法读取流')
  const dec = new TextDecoder()
  let buf = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buf += dec.decode(value, { stream: true })
    const parts = buf.split('\n\n')
    buf = parts.pop() ?? ''
    for (const block of parts) {
      for (const line of block.split('\n')) {
        const t = line.trim()
        if (!t.startsWith('data:')) continue
        const jsonStr = t.slice(5).trim()
        try {
          const row = JSON.parse(jsonStr) as StreamEvent
          onEvent(row)
        } catch {
          continue
        }
      }
    }
  }
}

export function mindmapToMermaid(root: MindmapNode): string {
  const lines = ['flowchart TD']
  let n = 0
  const esc = (s: string) => s.replace(/"/g, '\\"').replace(/\n/g, ' ').slice(0, 80)

  function walk(node: MindmapNode, parent: string | null) {
    const id = `n${n++}`
    lines.push(`    ${id}["${esc(node.label)}"]`)
    if (parent) lines.push(`    ${parent} --> ${id}`)
    for (const c of node.children || []) {
      walk(c, id)
    }
    return id
  }

  walk(root, null)
  return lines.join('\n')
}

export function downloadText(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = filename
  a.click()
  URL.revokeObjectURL(a.href)
}
