import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, Download, Loader2, ListOrdered, Server } from 'lucide-react'
import {
  apiUrl,
  getCapabilities,
  getDownloadStatus,
  postResolve,
  postResolveBatch,
  startDownload,
  type CapabilitiesResponse,
  type ResolveData,
} from '../api'

function formatDuration(sec: number | undefined) {
  if (sec == null || Number.isNaN(sec)) return '—'
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${m}:${s.toString().padStart(2, '0')}`
}

function formatBytes(bytes: number | undefined | null) {
  if (bytes == null || Number.isNaN(bytes)) return '—'
  const abs = Math.abs(bytes)
  if (abs < 1024) return `${abs.toFixed(0)} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let i = -1
  let v = abs
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024
    i += 1
  }
  return `${v.toFixed(1)} ${units[i]}`
}

function formatEtaSeconds(sec: number | undefined | null) {
  if (sec == null || Number.isNaN(sec)) return '—'
  const s = Math.max(0, Math.floor(sec))
  const m = Math.floor(s / 60)
  const r = s % 60
  if (m > 0) return `${m}m ${r}s`
  return `${r}s`
}

export function Tool() {
  const RESOLVED_STORAGE_KEY = 'sumdown:resolved:v1'
  const [mode, setMode] = useState<'single' | 'batch'>('single')
  const [url, setUrl] = useState('')
  const [batchText, setBatchText] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [data, setData] = useState<ResolveData | null>(null)
  const [batchResults, setBatchResults] = useState<
    Array<{ url: string; ok: boolean; title?: string; error?: string }>
  >([])
  const [mediaMode, setMediaMode] = useState<'merge' | 'video_only' | 'audio_only'>('merge')
  const [qualityId, setQualityId] = useState('best')
  const [jobId, setJobId] = useState<string | null>(null)
  const [jobStatus, setJobStatus] = useState<string | null>(null)
  const [jobError, setJobError] = useState<string | null>(null)
  const [wsUrl, setWsUrl] = useState<string | null>(null)
  const [wsConnected, setWsConnected] = useState(false)
  const [jobProgress, setJobProgress] = useState<{
    percent?: number | null
    speed?: number | null
    eta?: number | null
    downloaded_bytes?: number | null
    total_bytes?: number | null
  } | null>(null)
  const [caps, setCaps] = useState<CapabilitiesResponse | null>(null)
  const [capsError, setCapsError] = useState<string | null>(null)

  const jobStatusRef = useRef<string | null>(null)
  useEffect(() => {
    jobStatusRef.current = jobStatus
  }, [jobStatus])

  useEffect(() => {
    try {
      const raw = localStorage.getItem(RESOLVED_STORAGE_KEY)
      if (!raw) return
      const saved = JSON.parse(raw) as {
        url?: string
        data?: ResolveData
        mediaMode?: 'merge' | 'video_only' | 'audio_only'
        qualityId?: string
      }
      if (saved?.url && saved?.data) {
        setMode('single')
        setUrl(saved.url)
        setData(saved.data)
        setMediaMode(saved.mediaMode ?? 'merge')
        setQualityId(saved.qualityId ?? 'best')
      }
    } catch {
      // Ignore storage errors (private mode, etc.)
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const c = await getCapabilities()
        if (!cancelled) {
          setCaps(c)
          setCapsError(null)
        }
      } catch (e) {
        if (!cancelled) {
          setCaps(null)
          setCapsError(e instanceof Error ? e.message : '无法获取后端能力信息')
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  const qualityTiers = useMemo(() => {
    const t = data?.quality_tiers
    if (t && t.length > 0) return t
    return [{ id: 'best', label: '最佳可用（不限制高度）' }]
  }, [data])

  const onResolve = async () => {
    setError(null)
    setData(null)
    setBatchResults([])
    setJobId(null)
    setJobStatus(null)
    setJobError(null)
    setLoading(true)
    try {
      if (mode === 'single') {
        const res = await postResolve(url.trim())
        setData(res.data)
        try {
          localStorage.setItem(
            RESOLVED_STORAGE_KEY,
            JSON.stringify({
              url: url.trim(),
              data: res.data,
              mediaMode: 'merge',
              qualityId: 'best',
            }),
          )
        } catch {
          // Ignore localStorage issues
        }
        setMediaMode('merge')
        setQualityId('best')
      } else {
        const lines = batchText
          .split(/\r?\n/)
          .map((l) => l.trim())
          .filter(Boolean)
        if (lines.length === 0) {
          setError('请至少输入一行有效链接。')
          return
        }
        const res = await postResolveBatch(lines.slice(0, 10))
        setBatchResults(
          res.results.map((r) => ({
            url: r.url,
            ok: r.ok,
            title: r.ok ? r.data?.title : undefined,
            error: r.ok ? undefined : r.error,
          })),
        )
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : '解析失败')
    } finally {
      setLoading(false)
    }
  }

  const pollJob = useCallback(async (id: string) => {
    try {
      const s = await getDownloadStatus(id)
      setJobStatus(s.data.status)
      setJobError(s.data.error ?? null)
      setJobProgress((s.data as any).progress ?? null)
      if (s.data.status === 'error') {
        return false
      }
      if (s.data.status === 'done') {
        return false
      }
      return true
    } catch {
      setJobError('无法获取任务状态')
      return false
    }
  }, [])

  useEffect(() => {
    if (!jobId) return
    if (wsConnected) return
    let cancelled = false
    const tick = async () => {
      const cont = await pollJob(jobId)
      if (!cont || cancelled) return
      if (!wsConnected) {
        setTimeout(tick, 2000)
      }
    }
    tick()
    return () => {
      cancelled = true
    }
  }, [jobId, pollJob, wsConnected])

  useEffect(() => {
    if (!jobId) return
    if (!wsUrl) return

    let cancelled = false
    let reconnectAttempt = 0
    let reconnectTimer: number | null = null
    let ws: WebSocket | null = null

    const connect = () => {
      if (cancelled) return
      ws = new WebSocket(wsUrl)

      ws.onopen = () => {
        if (cancelled) return
        setWsConnected(true)
        reconnectAttempt = 0
      }

      ws.onmessage = (ev) => {
        if (cancelled) return
        let msg: any
        try {
          msg = JSON.parse(ev.data)
        } catch {
          return
        }

        if (!msg?.type) return
        if (msg.type === 'snapshot') {
          if (msg.status) setJobStatus(msg.status)
          setJobError(msg.error ?? null)
          setJobProgress(msg.progress ?? null)
        }
        if (msg.type === 'progress') {
          const p = msg.progress ?? null
          setJobProgress(p)
          // Ensure status becomes running once progress starts.
          setJobStatus((prev) => (prev === null || prev === 'pending' ? 'running' : prev))
        }
        if (msg.type === 'done') {
          setJobStatus('done')
          setJobError(null)
          setJobProgress(null)
        }
        if (msg.type === 'error') {
          setJobStatus('error')
          setJobError(msg.error ?? '下载失败')
          setJobProgress(null)
        }
      }

      ws.onerror = () => {
        // Browser will also trigger onclose; keep this as a noop.
      }

      ws.onclose = () => {
        if (cancelled) return
        setWsConnected(false)
        const terminal = jobStatusRef.current === 'done' || jobStatusRef.current === 'error'
        if (terminal) return
        reconnectAttempt += 1
        const baseDelay = 500
        const maxDelay = 30000
        const exp = Math.min(maxDelay, baseDelay * Math.pow(2, reconnectAttempt))
        const jitter = exp * (0.5 + Math.random() * 0.5)
        reconnectTimer = window.setTimeout(connect, jitter)
      }
    }

    connect()

    return () => {
      cancelled = true
      setWsConnected(false)
      if (reconnectTimer) window.clearTimeout(reconnectTimer)
      try {
        ws?.close()
      } catch {
        // ignore
      }
    }
  }, [jobId, wsUrl])

  const onStartDownload = async () => {
    if (!url.trim() && mode === 'single') {
      setError('请先填写链接。')
      return
    }
    setError(null)
    setJobError(null)
    setJobStatus('pending')
    setWsUrl(null)
    setWsConnected(false)
    setJobProgress(null)
    setLoading(true)
    try {
      const res = await startDownload(url.trim(), {
        mediaMode,
        quality: mediaMode === 'audio_only' ? 'best' : qualityId,
      })
      setJobId(res.job_id)
      setWsUrl(res.ws_url ?? null)
      setJobStatus('running')
    } catch (e) {
      setJobStatus(null)
      setError(e instanceof Error ? e.message : '创建任务失败')
    } finally {
      setLoading(false)
    }
  }

  const downloadHref = jobId ? apiUrl(`/api/download/file/${jobId}`) : '#'

  return (
    <div className="space-y-8">
      <div className="motion-safe:fade-up space-y-3">
        <h1 className="text-3xl font-bold tracking-tight text-ink sm:text-4xl">工作台</h1>
        <p className="max-w-2xl text-inkmuted">
          粘贴链接 → 解析元数据 → 选择格式 → 创建下载任务。批量模式将<strong className="text-ink">串行</strong>请求解析接口，最多 10 条，降低风控压力。
        </p>
        <p className="text-sm text-inkmuted">
          遇到地区限制、需登录或平台策略变更时，请阅读错误提示；详见{' '}
          <Link to="/disclaimer" className="cursor-pointer font-medium text-primary underline-offset-2 hover:underline">
            免责声明
          </Link>
          。
        </p>
        {capsError ? (
          <p className="rounded-xl border border-amber-200 bg-amber-50/90 px-4 py-2 text-sm text-amber-950">
            后端能力检测失败：{capsError}（请确认 API 已启动且代理正常）
          </p>
        ) : caps ? (
          <div
            className={`flex flex-wrap items-start gap-2 rounded-xl border px-4 py-3 text-sm ${
              caps.ffmpeg.probe_ok
                ? 'border-emerald-200/80 bg-emerald-50/90 text-emerald-950'
                : 'border-amber-200 bg-amber-50/90 text-amber-950'
            }`}
          >
            <Server className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            <div>
              <p className="font-semibold">
                ffmpeg {caps.ffmpeg.probe_ok ? '已就绪（可合并音视频）' : '未通过自检'}
              </p>
              {caps.ffmpeg.version_line ? (
                <p className="mt-1 font-mono text-xs opacity-90">{caps.ffmpeg.version_line}</p>
              ) : null}
              {!caps.ffmpeg.probe_ok ? (
                <p className="mt-1 text-xs">
                  合并下载需要系统 PATH 中的 ffmpeg 或环境变量 FFMPEG_LOCATION。仅视频/仅音频仍可尝试。
                </p>
              ) : null}
            </div>
          </div>
        ) : null}
      </div>

      <div className="glass-panel motion-safe:fade-up p-5 sm:p-8">
        <div className="mb-6 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setMode('single')}
            className={`cursor-pointer rounded-full px-4 py-2 text-sm font-semibold transition-colors duration-200 ${
              mode === 'single'
                ? 'bg-primary text-white shadow-md'
                : 'bg-white/60 text-inkmuted hover:bg-white/90'
            }`}
          >
            单链接
          </button>
          <button
            type="button"
            onClick={() => setMode('batch')}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full px-4 py-2 text-sm font-semibold transition-colors duration-200 ${
              mode === 'batch'
                ? 'bg-primary text-white shadow-md'
                : 'bg-white/60 text-inkmuted hover:bg-white/90'
            }`}
          >
            <ListOrdered className="h-4 w-4" aria-hidden />
            批量解析
          </button>
        </div>

        {mode === 'single' ? (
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
        ) : (
          <label className="block space-y-2">
            <span className="text-sm font-medium text-ink">每行一个链接（最多 10 条）</span>
            <textarea
              value={batchText}
              onChange={(e) => setBatchText(e.target.value)}
              rows={5}
              className="w-full resize-y rounded-xl border border-white/60 bg-white/80 px-4 py-3 text-sm text-ink shadow-inner outline-none ring-primary/30 transition-shadow duration-200 placeholder:text-inkmuted/60 focus:ring-2"
              placeholder={'https://...\nhttps://...'}
            />
          </label>
        )}

        <div className="mt-5 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={onResolve}
            disabled={loading}
            className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-cta px-5 py-2.5 text-sm font-semibold text-white shadow-md transition-all duration-200 hover:brightness-105 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : null}
            {mode === 'single' ? '解析链接' : '批量解析'}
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

        {mode === 'batch' && batchResults.length > 0 ? (
          <ul className="mt-6 space-y-2 text-sm">
            {batchResults.map((r) => (
              <li
                key={r.url}
                className="rounded-xl border border-white/60 bg-white/70 px-4 py-3 ring-1 ring-white/50"
              >
                <div className="break-all font-medium text-ink">{r.url}</div>
                {r.ok ? (
                  <div className="mt-1 text-inkmuted">标题：{r.title ?? '—'}</div>
                ) : (
                  <div className="mt-1 text-red-800">{r.error}</div>
                )}
              </li>
            ))}
          </ul>
        ) : null}

        {mode === 'single' && data ? (
          <div className="mt-8 space-y-6 border-t border-white/50 pt-8">
            <div className="overflow-hidden rounded-2xl border border-white/60 bg-white/40 shadow-md ring-1 ring-white/60">
              {data.thumbnail ? (
                <img
                  src={data.thumbnail}
                  alt=""
                  referrerPolicy="no-referrer"
                  loading="lazy"
                  className="aspect-video w-full object-cover"
                />
              ) : (
                <div
                  className="flex aspect-video w-full items-center justify-center bg-gradient-to-br from-primary/15 to-cta/10 text-sm text-inkmuted"
                  role="img"
                  aria-label="无封面"
                >
                  暂无封面图（部分站点需在浏览器中可访问封面 URL）
                </div>
              )}
            </div>

            <div className="space-y-3">
              <h2 className="text-xl font-semibold text-ink sm:text-2xl">{data.title ?? '未命名'}</h2>
              <p className="text-sm text-inkmuted">
                时长 {formatDuration(data.duration)} · 提取器 {data.extractor ?? '—'}
              </p>
              {data.description ? (
                <div className="rounded-xl border border-white/50 bg-white/60 px-4 py-3 text-sm leading-relaxed text-inkmuted">
                  <p className="text-xs font-semibold uppercase tracking-wide text-ink/70">简介</p>
                  <p className="mt-2 whitespace-pre-wrap text-ink/90">{data.description}</p>
                </div>
              ) : null}
            </div>

            <div className="space-y-3 rounded-xl border border-white/50 bg-white/50 px-4 py-4">
              <p className="text-sm font-medium text-ink">下载内容</p>
              <p className="text-xs leading-relaxed text-inkmuted">
                <strong className="text-ink/80">ffmpeg</strong> 负责把 B 站等「视频轨 + 音频轨」合成一个 MP4。
                后端依赖里已包含 <code className="rounded bg-white/80 px-1">imageio-ffmpeg</code>（
                <code className="rounded bg-white/80 px-1">pip install -r requirements.txt</code>
                后通常自带 Windows 可用的 ffmpeg）；也可改用系统 PATH 或{' '}
                <code className="rounded bg-white/80 px-1">FFMPEG_LOCATION</code>。
                「仅视频 / 仅音频」一般不触发合并。
              </p>
              <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
                {(
                  [
                    { id: 'merge' as const, label: '视频 + 音频（合并）' },
                    { id: 'video_only' as const, label: '仅视频' },
                    { id: 'audio_only' as const, label: '仅音频' },
                  ]
                ).map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setMediaMode(m.id)}
                    className={`cursor-pointer rounded-xl px-4 py-2.5 text-sm font-semibold transition-colors duration-200 ${
                      mediaMode === m.id
                        ? 'bg-primary text-white shadow-md'
                        : 'bg-white/80 text-ink ring-1 ring-white/70 hover:bg-white'
                    }`}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
              {mediaMode !== 'audio_only' ? (
                <label className="mt-2 block space-y-2">
                  <span className="text-sm font-medium text-ink">画质（按本视频实际提供的分辨率列出）</span>
                  <select
                    value={qualityTiers.some((t) => t.id === qualityId) ? qualityId : 'best'}
                    onChange={(e) => setQualityId(e.target.value)}
                    className="w-full max-w-md cursor-pointer rounded-xl border border-white/60 bg-white/90 px-3 py-2.5 text-sm text-ink outline-none ring-primary/30 focus:ring-2"
                  >
                    {qualityTiers.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.label}
                      </option>
                    ))}
                  </select>
                </label>
              ) : (
                <p className="text-xs text-inkmuted">仅音频模式将下载最佳音轨（如 m4a / opus），不套用画质选项。</p>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={onStartDownload}
                disabled={loading || !url.trim()}
                className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-primary px-5 py-2.5 text-sm font-semibold text-white shadow-md transition-all duration-200 hover:brightness-105 disabled:cursor-not-allowed disabled:opacity-60"
              >
                <Download className="h-4 w-4" aria-hidden />
                创建下载任务
              </button>
              {jobStatus ? (
                <span className="text-sm text-inkmuted">
                  任务状态：<strong className="text-ink">{jobStatus}</strong>
                </span>
              ) : null}
              {jobProgress && (jobProgress.percent != null || jobProgress.speed != null || jobProgress.eta != null) ? (
                <span className="text-sm text-inkmuted">
                  进度：{" "}
                  <strong className="text-ink">
                    {jobProgress.percent != null ? `${jobProgress.percent.toFixed(1)}%` : '—'}
                  </strong>
                  {" · "}
                  速度：{formatBytes(jobProgress.speed)}
                  {" · "}
                  ETA：{formatEtaSeconds(jobProgress.eta)}
                </span>
              ) : null}
            </div>

            {jobStatus && jobStatus !== 'done' && jobStatus !== 'error' ? (
              <div className="mt-3">
                <div className="h-2 w-full overflow-hidden rounded-full bg-white/20">
                  <div
                    className={
                      jobProgress?.percent != null
                        ? 'h-full bg-cta transition-all duration-300'
                        : 'h-full bg-cta animate-pulse'
                    }
                    style={{
                      width:
                        jobProgress?.percent != null
                          ? `${Math.min(100, Math.max(0, jobProgress.percent))}%`
                          : '50%',
                    }}
                  />
                </div>
              </div>
            ) : null}

            {jobError ? (
              <div
                className="flex gap-2 rounded-xl border border-amber-200 bg-amber-50/95 px-4 py-3 text-sm text-amber-950"
                role="status"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
                <span>{jobError}</span>
              </div>
            ) : null}

            {jobStatus === 'done' && jobId ? (
              <a
                href={downloadHref}
                className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-cta/40 bg-white px-5 py-2.5 text-sm font-semibold text-cta shadow-sm transition-colors duration-200 hover:bg-cta/5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cta"
              >
                <Download className="h-4 w-4" aria-hidden />
                下载文件
              </a>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  )
}
