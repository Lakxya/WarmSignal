export function Card({ children, className = '' }) {
  return (
    <div
      className={`bg-white border border-stone-200/90 rounded-2xl shadow-[0_1px_3px_rgba(28,36,48,0.05)] ${className}`}
    >
      {children}
    </div>
  )
}

export function CardHeader({ title, subtitle, action, className = '' }) {
  return (
    <div
      className={`px-5 py-4 border-b border-stone-100 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 ${className}`}
    >
      <div>
        {title && <h2 className="text-base font-bold text-[#1C2430]">{title}</h2>}
        {subtitle && <p className="text-xs sm:text-sm text-stone-500 mt-0.5">{subtitle}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}

export function CardBody({ children, className = '' }) {
  return <div className={`p-5 ${className}`}>{children}</div>
}
