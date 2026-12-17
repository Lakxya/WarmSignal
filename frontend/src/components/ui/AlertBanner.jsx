import { AlertTriangle, CheckCircle2, Info, XCircle } from 'lucide-react'

const STYLES = {
  info: {
    wrap: 'bg-sky-50 border-sky-200 text-sky-900',
    icon: Info,
  },
  success: {
    wrap: 'bg-emerald-50 border-emerald-200 text-emerald-900',
    icon: CheckCircle2,
  },
  warning: {
    wrap: 'bg-amber-50 border-amber-200 text-amber-950',
    icon: AlertTriangle,
  },
  error: {
    wrap: 'bg-rose-50 border-rose-200 text-rose-900',
    icon: XCircle,
  },
}

export function AlertBanner({ variant = 'info', title, children, action, className = '' }) {
  const cfg = STYLES[variant] ?? STYLES.info
  const Icon = cfg.icon

  return (
    <div
      role={variant === 'error' ? 'alert' : 'status'}
      className={`rounded-2xl border px-4 py-3.5 flex flex-col sm:flex-row sm:items-start justify-between gap-3 ${cfg.wrap} ${className}`}
    >
      <div className="flex items-start gap-3">
        <Icon className="h-5 w-5 shrink-0 mt-0.5" aria-hidden="true" />
        <div className="text-sm">
          {title && <p className="font-semibold">{title}</p>}
          {children && <div className="mt-0.5 opacity-90">{children}</div>}
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}
