import { Loader2, Inbox } from 'lucide-react'

export function Spinner({ label = 'Loading' }) {
  return (
    <div className="flex items-center gap-2 text-xs text-muted">
      <Loader2 className="h-3.5 w-3.5 animate-spin" />
      {label}
    </div>
  )
}

export function Empty({ title, hint, icon: Icon = Inbox }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-6 py-12 text-center">
      <div className="flex h-10 w-10 items-center justify-center rounded-full bg-slate-100">
        <Icon className="h-4.5 w-4.5 text-slate-400" />
      </div>
      <p className="text-[13px] font-medium text-slate-700">{title}</p>
      {hint ? <p className="max-w-sm text-xs text-muted">{hint}</p> : null}
    </div>
  )
}

export function Confidence({ value }) {
  if (value === null || value === undefined) return <span className="text-muted">—</span>
  const tone = value >= 0.6 ? 'badge-green' : value >= 0.48 ? 'badge-amber' : 'badge-red'
  return <span className={tone}>{value.toFixed(3)}</span>
}

export function StatusBadge({ status }) {
  const map = {
    ok: ['badge-green', 'Present'],
    review: ['badge-amber', 'Needs review'],
    manual: ['badge-slate', 'Manual'],
    absent: ['badge-red', 'Absent'],
  }
  const [className, label] = map[status] ?? ['badge-slate', status]
  return <span className={className}>{label}</span>
}

export function Stat({ label, value, hint, icon: Icon, tone = 'brand' }) {
  const tones = {
    brand: 'bg-brand-50 text-brand-600',
    emerald: 'bg-emerald-50 text-emerald-600',
    amber: 'bg-amber-50 text-amber-600',
    slate: 'bg-slate-100 text-slate-500',
  }
  return (
    <div className="card flex items-start justify-between p-5">
      <div>
        <p className="text-xs font-medium text-muted">{label}</p>
        <p className="mt-2 text-2xl font-semibold tracking-tight text-ink">{value}</p>
        {hint ? <p className="mt-1 text-[11px] text-muted">{hint}</p> : null}
      </div>
      {Icon ? (
        <div className={`flex h-9 w-9 items-center justify-center rounded-lg ${tones[tone]}`}>
          <Icon className="h-4 w-4" />
        </div>
      ) : null}
    </div>
  )
}

export function Modal({ title, subtitle, onClose, children, footer }) {
  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-slate-900/35 p-6">
      <div className="w-full max-w-lg overflow-hidden rounded-2xl bg-white shadow-xl">
        <div className="flex items-start justify-between border-b border-line px-5 py-4">
          <div>
            <h2 className="text-[15px] font-semibold text-ink">{title}</h2>
            {subtitle ? <p className="mt-0.5 text-xs text-muted">{subtitle}</p> : null}
          </div>
          <button onClick={onClose} className="text-xs font-medium text-muted hover:text-ink">
            Close
          </button>
        </div>
        <div className="px-5 py-4">{children}</div>
        {footer ? <div className="border-t border-line bg-canvas/60 px-5 py-3">{footer}</div> : null}
      </div>
    </div>
  )
}

export function SectionNote({ children }) {
  return (
    <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[12px] leading-relaxed text-amber-800">
      {children}
    </p>
  )
}
