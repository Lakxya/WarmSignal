const STATUS_STYLES = {
  // Request statuses
  OPEN: 'bg-sky-50 text-sky-800 border-sky-200',
  ALLOCATED: 'bg-amber-50 text-amber-900 border-amber-200',
  FULFILLED: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  CANCELLED: 'bg-stone-100 text-stone-600 border-stone-200',

  // Dispatch statuses
  READY: 'bg-slate-100 text-slate-700 border-slate-200',
  ASSIGNING: 'bg-indigo-50 text-indigo-800 border-indigo-200',
  NEEDS_COORDINATOR: 'bg-rose-50 text-rose-800 border-rose-200',
  COMPLETED: 'bg-emerald-50 text-emerald-800 border-emerald-200',

  // Match statuses
  PENDING: 'bg-amber-50 text-amber-800 border-amber-200',
  UNMATCHED: 'bg-orange-50 text-orange-800 border-orange-200',
  APPROVED: 'bg-teal-50 text-teal-800 border-teal-200',

  // Delivery statuses
  PENDING_ACCEPTANCE: 'bg-amber-50 text-amber-900 border-amber-300',
  ACCEPTED: 'bg-teal-50 text-teal-800 border-teal-200',
  IN_TRANSIT: 'bg-indigo-50 text-indigo-800 border-indigo-200',
  DELIVERED: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  EXPIRED: 'bg-rose-50 text-rose-700 border-rose-200',
  DECLINED: 'bg-orange-50 text-orange-800 border-orange-200',

  // Volunteer availability
  AVAILABLE: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  OFFERED: 'bg-amber-50 text-amber-900 border-amber-200',
  ASSIGNED: 'bg-indigo-50 text-indigo-800 border-indigo-200',
  UNAVAILABLE: 'bg-stone-100 text-stone-600 border-stone-200',

  // Block reasons
  NO_ELIGIBLE_VOLUNTEER: 'bg-rose-50 text-rose-800 border-rose-200',
  ATTEMPT_LIMIT: 'bg-rose-100 text-rose-900 border-rose-300',
}

const LABELS = {
  PENDING_ACCEPTANCE: 'Pending Acceptance',
  IN_TRANSIT: 'In Transit',
  NEEDS_COORDINATOR: 'Needs Coordinator',
  NO_ELIGIBLE_VOLUNTEER: 'No Eligible Volunteer',
  ATTEMPT_LIMIT: 'Attempt Limit (3/3)',
}

export function StatusBadge({ status, labelPrefix = '', className = '' }) {
  const style = STATUS_STYLES[status] ?? 'bg-stone-100 text-stone-700 border-stone-200'
  const label = LABELS[status] ?? status

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold border whitespace-nowrap ${style} ${className}`}
    >
      {labelPrefix ? `${labelPrefix}: ${label}` : label}
    </span>
  )
}
