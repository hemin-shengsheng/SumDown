import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, Bot, Download, Loader2, Sparkles } from 'lucide-react'
import {
  downloadText,
  mindmapToMermaid,
  postSummarizeChat,
  postSummarizeGenerate,
  postSummarizeGenerateStream,
  postSummarizeSubtitles,
  type GenerateData,
  type MindmapNode,
  type StreamEvent,
  type SubtitlesData,
  type TranscriptSegment,
} from '../summarizeApi'

const STORAGE_KEY = 'sumdown:summarize:v1'

type Stored = {
  url: string
  transcript: SubtitlesData | null
  summary: string
  outline: string[]
  mindmap: MindmapNode | null
  chat: Array<{ role: 'user' | 'assistant'; content: string }>
}

function formatStamp(sec: number) {
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${m}:${s.toString().padStart(2, '0')}`
}

function MindmapTree({ node, depth = 0 }: { node: MindmapNode; depth?: number }) {
  return (
    <ul className={depth ? 'ml-4 border-l border-primary/25 pl-3' : ''}>
      <li className="py-1">
        <span className="font-medium text-ink">{node.label}</span>
        {node.children?.length ? (
          <div className="mt-1 space-y-1">
            {node.children.map((c, i) => (
              <MindmapTree key={i} node={c} depth={depth + 1} />
            ))}
          </div>
        ) : null}
      </li>
    </ul>
  )
}

export function ToolSummarize() {
  const [storageReady, setStorageReady] = useState(false)
  const [url, setUrl] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [transcript, setTranscript] = useState<SubtitlesData | null>(null)
  const [summary, setSummary] = useState('')
  const [outline, setOutline] = useState<string[]>([])
  const [mindmap, setMindmap] = useState<MindmapNode | null>(null)
  const [streamMode, setStreamMode] = useState(true)
  const [chatInput, setChatInput] = useState('')
  const [chatMsgs, setChatMsgs] = useState<Array<{ role: 'user' | 'assistant'; content: string }>>([])

  const segments = transcript?.segments ?? []

  const persist = useCallback(
    (patch: Partial<Stored>) => {
      const base: Stored = {
        url: url.trim(),
        transcript,
        summary,
        outline,
        mindmap,
        chat: chatMsgs,
      }
      const next = { ...base, ...patch }
      try {
        sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next))
      } catch {
        // ignore
      }
    },
    [url, transcript, summary, outline, mindmap, chatMsgs],
  )

  useEffect(() => {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY)
      if (raw) {
        const s = JSON.parse(raw) as Stored
        if (s?.url) setUrl(s.url)
        if (s?.transcript) setTranscript(s.transcript)
        if (typeof s?.summary === 'string') setSummary(s.summary)
        if (Array.isArray(s?.outline)) setOutline(s.outline)
        if (s?.mindmap) setMindmap(s.mindmap)
        if (Array.isArray(s?.chat)) setChatMsgs(s.chat)
      }
    } catch {
      // ignore
    } finally {
      setStorageReady(true)
    }
  }, [])

  useEffect(() => {
    if (!storageReady) return
    persist({})
  }, [storageReady, url, transcript, summary, outline, mindmap, chatMsgs, persist])

  const onFetchSubtitles = async () => {
    setError(null)
    setBusy(true)
    setTranscript(null)
    try {
      const { data } = await postSummarizeSubtitles(url.trim())
      setTranscript(data)
    } catch (e) {
      setError(e instanceof Error ? e.message : '获取字幕失败')
    } finally {
      setBusy(false)
    }
  }

  const applyGenerateData = (data: GenerateData) => {
    setTranscript(data.transcript)
    setSummary(data.summary)
    setOutline(data.outline)
    setMindmap(data.mindmap)
  }

  const onGenerate = async () => {
    setError(null)
    setBusy(true)
    setSummary('')
    setOutline([])
    setMindmap(null)
    try {
      if (streamMode) {
        let metaOut: SubtitlesData | null = null
        await postSummarizeGenerateStream(
          url.trim(),
          segments.length ? segments : undefined,
          (ev: StreamEvent) => {
            if (ev.event === 'meta') {
              metaOut = ev.data
              setTranscript(ev.data)
            } else if (ev.event === 'summary_delta') {
              setSummary((prev) => prev + ev.text)
            } else if (ev.event === 'done') {
              setSummary(ev.summary)
              setOutline(ev.outline)
              setMindmap(ev.mindmap)
              if (metaOut) setTranscript(metaOut)
            } else if (ev.event === 'error') {
              setError(ev.detail)
            }
          },
        )
      } else {
        const { data } = await postSummarizeGenerate(
          url.trim(),
          segments.length ? segments : undefined,
        )
        applyGenerateData(data)
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : '生成失败')
    } finally {
      setBusy(false)
    }
  }

  const onSendChat = async () => {
    const q = chatInput.trim()
    if (!q) return
    setError(null)
    const nextUser = [...chatMsgs, { role: 'user' as const, content: q }]
    setChatMsgs(nextUser)
    setChatInput('')
    setBusy(true)
    try {
      const segs: TranscriptSegment[] = segments
      const { data } = await postSummarizeChat({
        messages: nextUser,
        summary: summary || null,
        segments: segs,
      })
      setChatMsgs([...nextUser, { role: 'assistant', content: data.message }])
    } catch (e) {
      setError(e instanceof Error ? e.message : '对话失败')
      setChatMsgs((prev) => (prev.length && prev[prev.length - 1]?.role === 'user' ? prev.slice(0, -1) : prev))
    } finally {
      setBusy(false)
    }
  }

  const mermaidText = useMemo(() => (mindmap ? mindmapToMermaid(mindmap) : ''), [mindmap])

  return (
    <div className="space-y-8">
      <div className="motion-safe:fade-up space-y-3">
        <h1 className="text-3xl font-bold tracking-tight text-ink sm:text-4xl">AI 视频总结</h1>
        <p className="max-w-2xl text-inkmuted">
          基于平台<strong className="text-ink">已有字幕</strong>（B 站优先直连字幕接口，其它站点由 yt-dlp
          抽取），使用 DeepSeek 生成摘要、要点与思维导图，并支持针对内容提问。刷新本页后状态保留在同一会话内。
          B 站无官方字幕时，会自动使用<strong className="text-ink">公开弹幕</strong>聚合为文本（无需登录）。
          若需优先拉取「仅登录可见」的官方字幕，可配置 <code className="rounded bg-white/60 px-1">YTDLP_COOKIEFILE</code>。
        </p>
        <p className="text-sm text-inkmuted">
          配置说明见仓库 <code className="rounded bg-white/60 px-1">backend/summarize.env.example</code>。
          请遵守{' '}
          <Link to="/disclaimer" className="font-medium text-primary underline-offset-2 hover:underline">
            免责声明
          </Link>
          与平台规则。
        </p>
      </div>

      <div className="glass-panel motion-safe:fade-up p-5 sm:p-8">
        <label className="block space-y-2">
          <span className="text-sm font-medium text-ink">视频页链接</span>
          <input
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://..."
            className="w-full rounded-xl border border-white/60 bg-white/80 px-4 py-3 text-ink shadow-inner outline-none ring-primary/30 transition-shadow duration-200 placeholder:text-inkmuted/60 focus:ring-2"
            autoComplete="off"
          />
        </label>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={busy || !url.trim()}
            onClick={onFetchSubtitles}
            className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-cta px-5 py-2.5 text-sm font-semibold text-white shadow-md transition-all duration-200 hover:brightness-105 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : null}
            获取字幕
          </button>
          <label className="flex cursor-pointer items-center gap-2 text-sm text-inkmuted">
            <input
              type="checkbox"
              checked={streamMode}
              onChange={(e) => setStreamMode(e.target.checked)}
              className="rounded border-white/60"
            />
            流式生成摘要（SSE）
          </label>
          <button
            type="button"
            disabled={busy || !url.trim()}
            onClick={onGenerate}
            className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-primary px-5 py-2.5 text-sm font-semibold text-white shadow-md transition-all duration-200 hover:brightness-105 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Sparkles className="h-4 w-4" aria-hidden />
            {!transcript?.segments?.length ? '一键拉字幕并总结' : '生成总结'}
          </button>
        </div>

        {error ? (
          <div
            className="mt-5 flex gap-2 rounded-xl border border-red-200/80 bg-red-50/90 px-4 py-3 text-sm text-red-900"
            role="alert"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            <span>{error}</span>
          </div>
        ) : null}

        {transcript ? (
          <div className="mt-8 space-y-6 border-t border-white/50 pt-8">
            <p className="text-sm text-inkmuted">
              字幕来源：<strong className="text-ink">{transcript.source}</strong>
              {transcript.language ? ` · ${transcript.language}` : ''}
              {transcript.title ? ` · ${transcript.title}` : ''}
            </p>

            <div className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-white/50 bg-white/50 p-4">
                <h2 className="text-lg font-semibold text-ink">字幕 / 转录</h2>
                <div className="mt-3 max-h-80 overflow-y-auto rounded-lg bg-white/60 p-3 text-sm">
                  {transcript.segments.length === 0 ? (
                    <p className="text-inkmuted">无片段</p>
                  ) : (
                    <ul className="space-y-2">
                      {transcript.segments.map((s, i) => (
                        <li key={i} className="border-b border-white/40 pb-2 last:border-0">
                          <span className="font-mono text-xs text-primary">
                            {formatStamp(s.start)} – {formatStamp(s.end)}
                          </span>
                          <p className="mt-0.5 text-ink/90">{s.text}</p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              <div className="rounded-xl border border-white/50 bg-white/50 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-lg font-semibold text-ink">摘要</h2>
                  {summary ? (
                    <button
                      type="button"
                      onClick={() => downloadText('summary.md', summary, 'text/markdown;charset=utf-8')}
                      className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                    >
                      <Download className="h-3.5 w-3.5" aria-hidden />
                      下载 Markdown
                    </button>
                  ) : null}
                </div>
                <div className="prose prose-sm mt-3 max-h-80 max-w-none overflow-y-auto text-ink/90">
                  {summary ? (
                    <div className="whitespace-pre-wrap">{summary}</div>
                  ) : (
                    <p className="text-inkmuted">点击生成总结后显示。</p>
                  )}
                </div>
                {outline.length > 0 ? (
                  <div className="mt-4">
                    <h3 className="text-sm font-semibold text-ink">要点</h3>
                    <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-inkmuted">
                      {outline.map((o, i) => (
                        <li key={i}>{o}</li>
                      ))}
                    </ol>
                  </div>
                ) : null}
              </div>
            </div>

            {mindmap ? (
              <div className="rounded-xl border border-white/50 bg-white/50 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-lg font-semibold text-ink">思维导图</h2>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        downloadText('mindmap.json', JSON.stringify(mindmap, null, 2), 'application/json')
                      }
                      className="inline-flex items-center gap-1 rounded-lg border border-white/60 bg-white/80 px-3 py-1.5 text-xs font-medium text-ink"
                    >
                      <Download className="h-3.5 w-3.5" aria-hidden />
                      JSON
                    </button>
                    <button
                      type="button"
                      onClick={() => downloadText('mindmap.mmd', mermaidText, 'text/plain;charset=utf-8')}
                      className="inline-flex items-center gap-1 rounded-lg border border-white/60 bg-white/80 px-3 py-1.5 text-xs font-medium text-ink"
                    >
                      <Download className="h-3.5 w-3.5" aria-hidden />
                      Mermaid
                    </button>
                  </div>
                </div>
                <div className="mt-3 rounded-lg bg-white/60 p-4 text-sm">
                  <MindmapTree node={mindmap} />
                </div>
              </div>
            ) : null}

            <div className="rounded-xl border border-white/50 bg-white/50 p-4">
              <h2 className="flex items-center gap-2 text-lg font-semibold text-ink">
                <Bot className="h-5 w-5 text-primary" aria-hidden />
                AI 问答
              </h2>
              <p className="mt-1 text-xs text-inkmuted">基于当前摘要与字幕向模型提问（每轮请求会携带完整上下文）。</p>
              <div className="mt-3 max-h-56 space-y-2 overflow-y-auto rounded-lg bg-white/60 p-3 text-sm">
                {chatMsgs.length === 0 ? (
                  <p className="text-inkmuted">暂无对话</p>
                ) : (
                  chatMsgs.map((m, i) => (
                    <div
                      key={i}
                      className={`rounded-lg px-3 py-2 ${m.role === 'user' ? 'ml-8 bg-primary/10' : 'mr-8 bg-white/90'}`}
                    >
                      <span className="text-xs font-semibold text-ink/60">{m.role === 'user' ? '你' : 'AI'}</span>
                      <p className="mt-1 whitespace-pre-wrap text-ink">{m.content}</p>
                    </div>
                  ))
                )}
              </div>
              <div className="mt-3 flex gap-2">
                <input
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && (e.preventDefault(), onSendChat())}
                  placeholder="针对视频内容提问…"
                  className="min-w-0 flex-1 rounded-xl border border-white/60 bg-white/90 px-3 py-2 text-sm text-ink outline-none ring-primary/30 focus:ring-2"
                />
                <button
                  type="button"
                  disabled={busy || !chatInput.trim()}
                  onClick={onSendChat}
                  className="shrink-0 cursor-pointer rounded-xl bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
                >
                  发送
                </button>
              </div>
            </div>
          </div>
        ) : null}
      </div>

      <p className="text-center text-sm text-inkmuted">
        <Link to="/tool" className="font-medium text-primary underline-offset-2 hover:underline">
          ← 返回下载工作台
        </Link>
      </p>
    </div>
  )
}
