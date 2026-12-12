import { useEffect, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import {
  BarChart3,
  CalendarDays,
  ClipboardCheck,
  LayoutDashboard,
  ScanFace,
  ShieldCheck,
  Users,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { api } from '../api'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/mark', label: 'Mark attendance', icon: ScanFace },
  { to: '/review', label: 'Review queue', icon: ClipboardCheck },
  { to: '/students', label: 'Students', icon: Users },
  { to: '/sessions', label: 'Courses & sessions', icon: CalendarDays },
  { to: '/liveness', label: 'Liveness check', icon: ShieldCheck },
  { to: '/results', label: 'Evaluation', icon: BarChart3 },
]

const TITLES = {
  '/': ['Dashboard', 'Attendance at a glance'],
  '/mark': ['Mark attendance', 'Upload one or more class photos and match faces against enrolled templates'],
  '/review': ['Review queue', 'Confirm or correct low-confidence marks'],
  '/students': ['Students', 'Enrollment templates and biometric records'],
  '/sessions': ['Courses & sessions', 'Class register structure'],
  '/liveness': ['Liveness check', 'Reject printed photos and replayed screens'],
  '/results': ['Evaluation', 'Recognition metrics measured on the test set'],
}

export default function Layout({ children }) {
  const [health, setHealth] = useState(null)
  const [online, setOnline] = useState(true)
  const location = useLocation()

  useEffect(() => {
    let active = true
    api
      .health()
      .then((data) => {
        if (!active) return
        setHealth(data)
        setOnline(true)
      })
      .catch(() => active && setOnline(false))
    return () => {
      active = false
    }
  }, [location.pathname])

  const [title, subtitle] = TITLES[location.pathname] ?? ['Dashboard', '']

  return (
    <div className="flex min-h-screen">
      <aside className="fixed inset-y-0 left-0 flex w-60 flex-col bg-ink text-slate-300">
        <div className="flex items-center gap-2.5 px-5 py-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-500 text-white">
            <ScanFace className="h-4.5 w-4.5" />
          </div>
          <div>
            <p className="text-[14px] font-semibold text-white">Attend</p>
            <p className="text-[10px] uppercase tracking-widest text-slate-500">
              Face attendance
            </p>
          </div>
        </div>

        <nav className="mt-3 flex-1 space-y-0.5 px-3">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] transition-colors ${
                  isActive
                    ? 'bg-white/10 font-medium text-white'
                    : 'text-slate-400 hover:bg-white/5 hover:text-slate-100'
                }`
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-white/10 px-5 py-4 text-[11px]">
          <div className="flex items-center gap-2">
            {online ? (
              <Wifi className="h-3.5 w-3.5 text-emerald-400" />
            ) : (
              <WifiOff className="h-3.5 w-3.5 text-red-400" />
            )}
            <span className={online ? 'text-emerald-400' : 'text-red-400'}>
              {online ? 'Backend connected' : 'Backend offline'}
            </span>
          </div>
          <p className="mt-2 text-slate-500">
            {health ? `${health.templates} templates · ${health.students} students` : '—'}
          </p>
          <p className="mt-1 text-slate-600">YuNet + SFace · CPU</p>
        </div>
      </aside>

      <div className="ml-60 flex-1">
        <header className="sticky top-0 z-20 border-b border-line bg-canvas/85 px-8 py-4 backdrop-blur">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-lg font-semibold tracking-tight text-ink">{title}</h1>
              <p className="text-xs text-muted">{subtitle}</p>
            </div>
            <div className="flex items-center gap-3">
              <span className="badge-slate">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                Threshold 0.48
              </span>
              <span className="text-xs text-muted">
                {new Date().toLocaleDateString(undefined, {
                  weekday: 'short',
                  day: 'numeric',
                  month: 'short',
                  year: 'numeric',
                })}
              </span>
            </div>
          </div>
        </header>

        <main className="mx-auto max-w-[1180px] px-8 py-7">{children}</main>
      </div>
    </div>
  )
}
