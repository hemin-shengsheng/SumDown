import { ShieldAlert } from 'lucide-react'

export function Disclaimer() {
  return (
    <article className="motion-safe:fade-up glass-panel max-w-3xl space-y-6 p-6 sm:p-10">
      <div className="flex items-start gap-3">
        <ShieldAlert className="mt-1 h-8 w-8 shrink-0 text-cta" aria-hidden />
        <div>
          <h1 className="text-3xl font-bold text-ink">免责声明与使用须知</h1>
          <p className="mt-2 text-inkmuted">请在使用 SumDown 前完整阅读以下条款。</p>
        </div>
      </div>
      <ol className="list-decimal space-y-4 pl-5 text-sm leading-relaxed text-ink sm:text-base">
        <li>
          SumDown 是<strong>学习与技术演示</strong>项目，通过封装开源工具 yt-dlp 提供链接解析与下载能力。您应确保对所下载内容拥有合法权利或已获得授权，并遵守来源平台的服务条款与适用法律法规。
        </li>
        <li>
          许多平台禁止未经授权的下载或二次分发。滥用可能导致<strong>账号限制或封禁</strong>，相关风险由使用者自行承担。
        </li>
        <li>
          部分资源受地区、登录状态或版权策略影响，可能出现解析失败、清晰度受限或间歇性不可用，这属于<strong>平台侧策略</strong>，本项目不作可用性承诺。
        </li>
        <li>
          移动端浏览器（尤其 iOS Safari）对后台下载、文件类型与存储位置有不同限制；若体验与桌面不一致，请优先参考系统自带的「文件」或浏览器下载管理说明。
        </li>
        <li>
          部署者可为实例配置域名白名单、限流与文件大小上限以降低滥用风险；公开部署前请自行评估合规与日志留存策略。
        </li>
      </ol>
      <p className="rounded-xl bg-white/70 px-4 py-3 text-sm text-inkmuted ring-1 ring-primary/10">
        若您不同意上述任一条款，请停止使用本服务。
      </p>
    </article>
  )
}
