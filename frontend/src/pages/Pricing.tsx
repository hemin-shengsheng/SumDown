import { useState } from 'react'
import { Check, Sparkles } from 'lucide-react'
import { postCheckoutPlaceholder } from '../api'

const tiers = [
  {
    id: 'free',
    name: '免费体验',
    price: '¥0',
    blurb: '解析 + 串行下载任务，适合个人轻量使用。',
    features: ['基础解析', '单链接下载任务', '社区速率限制'],
    cta: '当前默认',
    planKey: 'free' as const,
    highlight: false,
  },
  {
    id: 'pro',
    name: 'Pro 占位',
    price: '¥29',
    blurb: '为后续更高配额、队列优先级与 AI 扩展预留。',
    features: ['更高解析/下载配额（待接入）', '批量队列优先（待接入）', '视频总结 Beta（规划）'],
    cta: '试用结账占位',
    planKey: 'pro' as const,
    highlight: true,
  },
  {
    id: 'team',
    name: '团队占位',
    price: '面议',
    blurb: '多席位、审计与专属线路等为远期能力占位。',
    features: ['多成员席位（规划）', '用量看板（规划）', '专属支持（规划）'],
    cta: '联系销售（占位）',
    planKey: 'team' as const,
    highlight: false,
  },
]

export function Pricing() {
  const [msg, setMsg] = useState<string | null>(null)

  const onCta = async (planKey: 'free' | 'pro' | 'team') => {
    setMsg(null)
    if (planKey === 'free') {
      setMsg('免费层已默认启用，无需结账。')
      return
    }
    if (planKey === 'team') {
      setMsg('团队方案为占位文案：请替换为你的商务流程或邮箱。')
      return
    }
    const res = await postCheckoutPlaceholder(planKey)
    const detail = (res.body.detail as string) || JSON.stringify(res.body)
    setMsg(`${res.status}: ${detail}`)
  }

  return (
    <div className="space-y-10">
      <header className="motion-safe:fade-up space-y-3 text-center">
        <p className="inline-flex items-center gap-1 text-sm font-semibold text-primary">
          <Sparkles className="h-4 w-4" aria-hidden />
          付费能力占位
        </p>
        <h1 className="text-balance text-3xl font-bold text-ink sm:text-4xl">选对档位，预留增长空间</h1>
        <p className="mx-auto max-w-2xl text-inkmuted">
          以下为高转化落地常见的三栏结构：Stripe 真实扣款需在后端替换占位接口并实现 Webhook 验签。当前按钮仅演示请求路径。
        </p>
      </header>

      <div className="grid gap-6 lg:grid-cols-3">
        {tiers.map((t) => (
          <article
            key={t.id}
            className={`motion-safe:fade-up flex flex-col rounded-2xl border p-6 shadow-md transition-shadow duration-200 ${
              t.highlight
                ? 'border-primary/40 bg-gradient-to-b from-white/90 to-primary/5 ring-2 ring-primary/25'
                : 'glass-panel border-white/60'
            }`}
          >
            <h2 className="text-xl font-bold text-ink">{t.name}</h2>
            <p className="mt-2 text-3xl font-bold text-ink">{t.price}</p>
            <p className="mt-2 text-sm text-inkmuted">{t.blurb}</p>
            <ul className="mt-6 flex-1 space-y-2 text-sm text-ink">
              {t.features.map((f) => (
                <li key={f} className="flex gap-2">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-cta" aria-hidden />
                  <span>{f}</span>
                </li>
              ))}
            </ul>
            <button
              type="button"
              onClick={() => onCta(t.planKey)}
              className={`mt-8 w-full cursor-pointer rounded-xl py-3 text-sm font-semibold transition-all duration-200 ${
                t.highlight
                  ? 'bg-cta text-white shadow-md hover:brightness-105'
                  : 'border border-primary/25 bg-white/80 text-ink hover:border-primary/40 hover:bg-white'
              }`}
            >
              {t.cta}
            </button>
          </article>
        ))}
      </div>

      {msg ? (
        <p
          className="motion-safe:fade-up rounded-xl border border-white/60 bg-white/80 px-4 py-3 text-center text-sm text-inkmuted"
          role="status"
        >
          {msg}
        </p>
      ) : null}
    </div>
  )
}
