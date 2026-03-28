import { Link } from 'react-router-dom'
import { Gauge, Layers, ShieldCheck, Smartphone } from 'lucide-react'

export function Home() {
  return (
    <div className="space-y-16 sm:space-y-24">
      <section className="grid items-center gap-10 lg:grid-cols-2 lg:gap-14">
        <div className="motion-safe:fade-up space-y-6">
          <p className="inline-flex items-center rounded-full bg-white/70 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-primary ring-1 ring-primary/20">
            学习向 · 轻量后端 · yt-dlp 生态
          </p>
          <h1 className="text-balance text-4xl font-bold leading-tight tracking-tight text-ink sm:text-5xl">
            一条链接，<span className="text-primary">清晰</span>落地到本地
          </h1>
          <p className="max-w-xl text-lg leading-relaxed text-inkmuted">
            SumDown 把解析与下载流程收进一个干净的工作台：桌面与手机浏览器都能用。后续可扩展总结、字幕与会员能力——先把核心链路跑稳。
          </p>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <Link
              to="/tool"
              className="inline-flex cursor-pointer items-center justify-center rounded-xl bg-cta px-6 py-3 text-center text-base font-semibold text-white shadow-md transition-all duration-200 hover:brightness-105 hover:shadow-lg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cta"
            >
              打开工作台
            </Link>
            <Link
              to="/pricing"
              className="inline-flex cursor-pointer items-center justify-center rounded-xl border border-primary/30 bg-white/60 px-6 py-3 text-base font-semibold text-ink transition-colors duration-200 hover:border-primary/50 hover:bg-white/90 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            >
              查看 Pro 占位方案
            </Link>
          </div>
          <p className="text-sm text-inkmuted">
            手机扫码或收藏本站即可随时打开；大文件在 iOS 上可能受系统下载策略影响，请以页面提示为准。
          </p>
        </div>
        <div className="motion-safe:fade-up relative flex justify-center lg:justify-end">
          <div
            className="relative w-full max-w-sm rounded-[2rem] border border-white/60 bg-white/50 p-4 shadow-glass backdrop-blur-xl"
            style={{ animationDelay: '120ms' }}
          >
            <div className="absolute -right-6 -top-6 hidden h-24 w-24 rounded-full bg-gradient-to-br from-primary/30 to-cta/20 blur-2xl sm:block" />
            <div className="aspect-[9/16] w-full overflow-hidden rounded-2xl bg-gradient-to-b from-ink/5 to-primary/10 ring-1 ring-white/70">
              <div className="flex h-full flex-col p-5">
                <div className="mb-4 h-2 w-12 rounded-full bg-ink/10" />
                <div className="mb-3 flex gap-2">
                  <div className="h-24 flex-1 rounded-xl bg-white/80 shadow-sm ring-1 ring-white/80" />
                  <div className="h-24 flex-1 rounded-xl bg-white/60 shadow-sm ring-1 ring-white/70" />
                </div>
                <div className="mb-2 h-3 w-3/4 rounded bg-ink/10" />
                <div className="mb-2 h-3 w-2/3 rounded bg-ink/10" />
                <div className="mt-auto rounded-xl bg-cta/90 py-3 text-center text-sm font-semibold text-white shadow-md">
                  解析并创建下载任务
                </div>
              </div>
            </div>
            <p className="mt-3 text-center text-xs text-inkmuted">设备框为示意，可替换为真实产品截图</p>
          </div>
        </div>
      </section>

      <section className="motion-safe:fade-up grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
        {[
          {
            icon: Gauge,
            title: '快速解析',
            body: '后端统一封装 yt-dlp，跟随上游更新即可，不在业务里复制各站解析逻辑。',
          },
          {
            icon: Layers,
            title: '清晰格式列表',
            body: '先拉元数据与可选清晰度，再按需创建下载任务，避免盲下大文件。',
          },
          {
            icon: Smartphone,
            title: '移动可用',
            body: '响应式界面 + 浏览器下载；复杂场景配合系统「文件」应用体验更佳。',
          },
          {
            icon: ShieldCheck,
            title: '合规提醒',
            body: '内置基础限流与链接校验；仅处理您有权使用的资源，降低滥用风险。',
          },
        ].map(({ icon: Icon, title, body }) => (
          <article
            key={title}
            className="glass-panel cursor-default p-5 transition-shadow duration-200 hover:shadow-lg"
          >
            <Icon className="mb-3 h-8 w-8 text-primary" aria-hidden />
            <h2 className="text-lg font-semibold text-ink">{title}</h2>
            <p className="mt-2 text-sm leading-relaxed text-inkmuted">{body}</p>
          </article>
        ))}
      </section>

      <section className="motion-safe:fade-up glass-panel p-6 sm:p-10">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-2xl font-bold text-ink">社会证明占位</h2>
            <p className="mt-2 max-w-xl text-inkmuted">
              上线后可在此接入真实评分、媒体背书与用户证言。当前为布局占位，方便你直接替换文案与 Logo。
            </p>
          </div>
          <div className="flex items-center gap-3 rounded-2xl bg-white/80 px-5 py-4 ring-1 ring-primary/15">
            <div className="text-3xl font-bold text-cta">4.8</div>
            <div className="text-sm text-inkmuted">
              /5 星级示意
              <br />
              基于内测反馈（占位）
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}
