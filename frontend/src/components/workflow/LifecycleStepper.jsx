import { Check, AlertTriangle, XCircle } from 'lucide-react'
import { DISPATCH_STATUS, MAX_ASSIGNMENT_ATTEMPTS, REQUEST_STATUS } from '../../data/constants'

export function LifecycleStepper({ request }) {
  const isCancelled = request.status === REQUEST_STATUS.CANCELLED
  const isAllocatedOrBeyond =
    request.status === REQUEST_STATUS.ALLOCATED || request.status === REQUEST_STATUS.FULFILLED
  const isFulfilled = request.status === REQUEST_STATUS.FULFILLED
  const needsCoordinator = request.dispatchStatus === DISPATCH_STATUS.NEEDS_COORDINATOR

  const steps = [
    {
      title: '1. Request & Match Proposal',
      detail:
        request.matchStatus === 'UNMATCHED'
          ? 'Open · No matching stock yet'
          : request.proposedOrganisationId
          ? `Proposed: ${request.proposedOrganisationId} (0 reserved)`
          : 'Submitted',
      state: isCancelled && !isAllocatedOrBeyond ? 'cancelled' : 'done',
    },
    {
      title: '2. Coordinator Allocation',
      detail: isAllocatedOrBeyond
        ? `Reserved ${request.allocatedQuantity} units at ${request.allocatedOrganisationId}`
        : isCancelled
        ? 'Cancelled before reservation'
        : 'Awaiting coordinator approval',
      state: isAllocatedOrBeyond ? 'done' : isCancelled ? 'cancelled' : 'active',
    },
    {
      title: '3. Volunteer Assignment (Separate)',
      detail: needsCoordinator
        ? `Intervention needed (${request.attemptCount}/${MAX_ASSIGNMENT_ATTEMPTS} attempts)`
        : isAllocatedOrBeyond
        ? `Attempt ${request.attemptCount} of ${MAX_ASSIGNMENT_ATTEMPTS} · 15-min window`
        : 'Starts after allocation commits',
      state: isFulfilled
        ? 'done'
        : needsCoordinator
        ? 'warning'
        : isAllocatedOrBeyond
        ? 'active'
        : isCancelled
        ? 'cancelled'
        : 'pending',
    },
    {
      title: '4. Delivery Fulfilled',
      detail: isFulfilled
        ? 'Stock finalized & request fulfilled'
        : isCancelled
        ? 'Reservation released'
        : 'Awaiting delivery completion',
      state: isFulfilled ? 'done' : isCancelled ? 'cancelled' : 'pending',
    },
  ]

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
      {steps.map((step) => {
        const badgeStyles =
          step.state === 'done'
            ? 'bg-emerald-600 text-white'
            : step.state === 'active'
            ? 'bg-[#C25E00] text-white'
            : step.state === 'warning'
            ? 'bg-rose-600 text-white'
            : step.state === 'cancelled'
            ? 'bg-stone-300 text-stone-700'
            : 'bg-stone-200 text-stone-600'

        const cardBorder =
          step.state === 'active'
            ? 'border-amber-300 bg-amber-50/40'
            : step.state === 'warning'
            ? 'border-rose-300 bg-rose-50/50'
            : step.state === 'done'
            ? 'border-emerald-200 bg-emerald-50/30'
            : 'border-stone-200 bg-stone-50/50'

        return (
          <div key={step.title} className={`rounded-xl border p-3.5 ${cardBorder}`}>
            <div className="flex items-center gap-2">
              <span className={`h-5 w-5 rounded-full flex items-center justify-center shrink-0 ${badgeStyles}`}>
                {step.state === 'done' ? (
                  <Check className="h-3 w-3" aria-hidden="true" />
                ) : step.state === 'warning' ? (
                  <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                ) : step.state === 'cancelled' ? (
                  <XCircle className="h-3 w-3" aria-hidden="true" />
                ) : (
                  <span className="h-1.5 w-1.5 rounded-full bg-current" />
                )}
              </span>
              <span className="text-xs font-bold text-[#1C2430]">{step.title}</span>
            </div>
            <p className="mt-1.5 text-xs text-stone-600 leading-relaxed">{step.detail}</p>
          </div>
        )
      })}
    </div>
  )
}
