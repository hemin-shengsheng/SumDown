const BASE = import.meta.env.VITE_API_BASE ?? ''

export function apiUrl(path: string): string {
  return `${BASE}${path}`
}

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

export type QualityTier = { id: string; label: string }

export type ResolveData = {
  id?: string
  title?: string
  thumbnail?: string
  description?: string
  duration?: number
  webpage_url?: string
  quality_tiers?: QualityTier[]
  formats?: Array<{
    format_id?: string
    ext?: string
    resolution?: string | number
    filesize?: number
    format_note?: string
    video_only?: boolean
    audio_only?: boolean
  }>
  extractor?: string
}

export async function postResolve(url: string): Promise<{ data: ResolveData }> {
  const r = await fetch(apiUrl('/api/resolve'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(detailMessage((j as { detail?: unknown }).detail))
  return j as { data: ResolveData }
}

export async function postResolveBatch(urls: string[]) {
  const r = await fetch(apiUrl('/api/resolve-batch'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ urls }),
  })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(detailMessage((j as { detail?: unknown }).detail))
  return j as {
    results: Array<{ url: string; ok: boolean; data?: ResolveData; error?: string }>
  }
}

export type DownloadOptions = {
  mediaMode: 'merge' | 'video_only' | 'audio_only'
  quality: string
}

export async function startDownload(
  url: string,
  options: DownloadOptions,
): Promise<{ job_id: string; ws_url?: string }> {
  const r = await fetch(apiUrl('/api/download/start'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      url,
      format_id: null,
      media_mode: options.mediaMode,
      quality: options.quality,
    }),
  })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(detailMessage((j as { detail?: unknown }).detail))
  return j as { job_id: string; ws_url?: string }
}

export async function getDownloadStatus(jobId: string) {
  const r = await fetch(apiUrl(`/api/download/status/${jobId}`))
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(detailMessage((j as { detail?: unknown }).detail))
  return j as {
    data: { status: string; filename?: string | null; error?: string | null; progress?: unknown }
  }
}

export type CapabilitiesResponse = {
  ok: boolean
  ffmpeg: {
    configured_dir: string | null
    executable: string | null
    probe_ok: boolean
    version_line: string | null
  }
}

export async function getCapabilities(): Promise<CapabilitiesResponse> {
  const r = await fetch(apiUrl('/api/system/capabilities'))
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(detailMessage((j as { detail?: unknown }).detail))
  return j as CapabilitiesResponse
}

export async function postCheckoutPlaceholder(plan: string) {
  const r = await fetch(apiUrl('/api/billing/checkout-placeholder'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ plan }),
  })
  const j = await r.json().catch(() => ({}))
  return { ok: r.ok, status: r.status, body: j as Record<string, unknown> }
}
