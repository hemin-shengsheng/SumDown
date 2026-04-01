import { Link, NavLink, Outlet } from 'react-router-dom'
import { ArrowDownToLine, Scale, Sparkles } from 'lucide-react'

const navCls = ({ isActive }: { isActive: boolean }) =>
  `cursor-pointer rounded-full px-3 py-1.5 text-sm font-medium transition-colors duration-200 ${
    isActive
      ? 'bg-white/90 text-ink shadow-sm'
      : 'text-inkmuted hover:bg-white/50 hover:text-ink'
  }`

export function Layout() {
  return (
    <div className="min-h-screen pb-16 pt-24 sm:pb-24 sm:pt-28">
      <header className="fixed left-3 right-3 top-3 z-50 sm:left-6 sm:right-6 sm:top-4">
        <nav className="glass-panel mx-auto flex max-w-6xl items-center justify-between gap-3 px-3 py-2.5 sm:px-5">
          <Link
            to="/"
            className="group flex cursor-pointer items-center gap-2 font-semibold tracking-tight text-ink transition-colors duration-200 hover:text-primary"
          >
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-primary/20 to-cta/20 ring-1 ring-white/60">
              <ArrowDownToLine className="h-5 w-5 text-primary" aria-hidden />
            </span>
            <span className="hidden sm:inline">SumDown</span>
          </Link>
          <div className="flex flex-wrap items-center justify-end gap-1 sm:gap-2">
            <NavLink to="/" end className={navCls}>
              首页
            </NavLink>
            <NavLink to="/tool" className={navCls}>
              工具
            </NavLink>
            <NavLink to="/tool/summarize" className={navCls}>
              AI总结
            </NavLink>
            <NavLink to="/pricing" className={navCls}>
              <span className="inline-flex items-center gap-1">
                <Sparkles className="h-3.5 w-3.5" aria-hidden />
                Pro
              </span>
            </NavLink>
            <NavLink to="/disclaimer" className={navCls}>
              <span className="inline-flex items-center gap-1">
                <Scale className="h-3.5 w-3.5" aria-hidden />
                免责
              </span>
            </NavLink>
          </div>
        </nav>
      </header>
      <main className="mx-auto max-w-6xl px-4 sm:px-6">
        <Outlet />
      </main>
      <footer className="mx-auto mt-16 max-w-6xl px-4 pb-8 text-center text-xs text-inkmuted sm:px-6">
        <p>仅供学习与您有权访问的内容。请遵守平台规则与版权法。</p>
      </footer>
    </div>
  )
}
