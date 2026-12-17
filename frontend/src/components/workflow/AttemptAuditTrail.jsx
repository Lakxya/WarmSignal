import { History, ShieldAlert } from 'lucide-react'
import { MAX_ASSIGNMENT_ATTEMPTS } from '../../data/constants'
import { formatFriendlyTime } from '../../data/validators'
import { StatusBadge } from '../ui/StatusBadge'

export function AttemptAuditTrail({
  deliveries = [],
  profiles = [],
  attemptCount = 0,
  assignmentBlockReason = null,
}) {
  const sorted = [...deliveries].sort((a, b) => a.attemptNumber - b.attemptNumber)

  const getVolunteerName = (volunteerId) => {
    const profile = profiles.find((p) => p.userId === volunteerId)
    return profile ? profile.displayName : volunteerId
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <History className="h-4 w-4 text-stone-500" aria-hidden="true" />
          <h3 className="text-sm font-bold text-[#1C2430]">
            Assignment Attempt Audit Trail ({attemptCount}/{MAX_ASSIGNMENT_ATTEMPTS})
          </h3>
        </div>
        <span className="text-xs text-stone-500">
          Every attempt is immutable · 15-min acceptance window · Maximum 3 attempts
        </span>
      </div>

      {assignmentBlockReason === 'ATTEMPT_LIMIT' && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 flex items-start gap-2.5 text-xs text-rose-900">
          <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5 text-rose-700" aria-hidden="true" />
          <div>
            <p className="font-semibold">Three-attempt cap reached (`ATTEMPT_LIMIT`)</p>
            <p className="mt-0.5 text-rose-800">
              WarmSignal strictly blocks a 4th assignment attempt. The coordinator can inspect this audit trail and release the inventory reservation.
            </p>
          </div>
        </div>
      )}

      {sorted.length === 0 ? (
        <div className="rounded-xl border border-dashed border-stone-200 bg-stone-50/70 px-4 py-5 text-xs text-stone-500 text-center">
          No delivery attempts created yet. Attempts are recorded here only after allocation commits and assignment runs.
        </div>
      ) : (
        <ol className="space-y-2.5">
          {sorted.map((del) => (
            <li
              key={del.deliveryId}
              className="rounded-xl border border-stone-200 bg-white px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center px-2 py-0.5 rounded-md bg-stone-100 text-stone-800 font-mono text-xs font-semibold">
                    Attempt {del.attemptNumber} of {MAX_ASSIGNMENT_ATTEMPTS}
                  </span>
                  <span className="text-sm font-semibold text-[#1C2430]">
                    {getVolunteerName(del.volunteerId)}
                  </span>
                  <span className="font-mono text-[11px] text-stone-400">{del.deliveryId}</span>
                </div>
                <p className="text-xs text-stone-500">
                  Offered {formatFriendlyTime(del.createdAt)} · Deadline{' '}
                  <span className="font-mono">{formatFriendlyTime(del.expiresAt)}</span>
                </p>
              </div>
              <StatusBadge status={del.status} />
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
