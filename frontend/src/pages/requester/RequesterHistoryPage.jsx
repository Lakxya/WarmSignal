import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ClipboardList, PlusCircle } from 'lucide-react'
import { getItemTypeMeta, REQUEST_STATUS } from '../../data/constants'
import { formatFriendlyTime } from '../../data/validators'
import { useWarmSignal } from '../../context/WarmSignalContext'
import { Button } from '../../components/ui/Button'
import { Card, CardBody, CardHeader } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/EmptyState'
import { StatusBadge } from '../../components/ui/StatusBadge'

const FILTERS = ['ALL', REQUEST_STATUS.OPEN, REQUEST_STATUS.ALLOCATED, REQUEST_STATUS.FULFILLED, REQUEST_STATUS.CANCELLED]

export function RequesterHistoryPage() {
  const { store, currentUser, cancelRequest, rematchRequest } = useWarmSignal()
  const [filter, setFilter] = useState('ALL')
  const navigate = useNavigate()

  const myRequests = store.requests.filter((r) => r.requesterId === currentUser.userId)
  const visible = filter === 'ALL' ? myRequests : myRequests.filter((r) => r.status === filter)

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-[#1C2430]">Request History</h1>
          <p className="text-sm text-stone-600 mt-1">
            Inspect every request’s match proposal, allocation reservation, and delivery attempt status.
          </p>
        </div>
        <Button onClick={() => navigate('/requester/new')}>
          <PlusCircle className="h-4 w-4" aria-hidden="true" />
          New Request
        </Button>
      </div>

      {/* Filter Pills */}
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Filter requests by status">
        {FILTERS.map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setFilter(tab)}
            className={`px-3.5 py-1.5 rounded-full text-xs font-semibold border transition-colors cursor-pointer ${
              filter === tab
                ? 'bg-[#1C2430] text-white border-[#1C2430]'
                : 'bg-white text-stone-700 border-stone-200 hover:bg-stone-50'
            }`}
          >
            {tab}
          </button>
        ))}
      </div>

      {visible.length === 0 ? (
        <EmptyState
          icon={ClipboardList}
          title={`No ${filter === 'ALL' ? '' : filter.toLowerCase() + ' '}requests`}
          description="Requests you submit appear here with real-time match and delivery state."
          action={
            <Button onClick={() => navigate('/requester/new')}>Create Emergency Request</Button>
          }
        />
      ) : (
        <Card>
          <CardHeader title={`Requests (${visible.length})`} subtitle="Sorted newest first" />
          <CardBody className="divide-y divide-stone-100 p-0">
            {visible.map((req) => {
              const itemMeta = getItemTypeMeta(req.itemType)
              return (
                <div
                  key={req.requestId}
                  className="p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4"
                >
                  <div className="space-y-1.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-bold text-[#1C2430]">
                        {req.quantity} × {itemMeta.label}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-stone-100 font-mono text-xs font-semibold text-stone-700">
                        {req.region}
                      </span>
                      <StatusBadge status={req.status} />
                      <StatusBadge status={req.dispatchStatus} labelPrefix="Dispatch" />
                      {req.assignmentBlockReason && <StatusBadge status={req.assignmentBlockReason} />}
                    </div>
                    <p className="text-xs text-stone-500 font-mono truncate">
                      ID: {req.requestId}
                    </p>
                    <p className="text-xs text-stone-500">
                      Created {formatFriendlyTime(req.createdAt)} · Match: {req.matchStatus} · Attempts:{' '}
                      {req.attemptCount}/3
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    {req.status === REQUEST_STATUS.OPEN && req.matchStatus === 'UNMATCHED' && (
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => rematchRequest(req.requestId)}
                      >
                        Re-run Match
                      </Button>
                    )}
                    {req.status === REQUEST_STATUS.OPEN && (
                      <Button
                        size="sm"
                        variant="dangerOutline"
                        onClick={() => cancelRequest(req.requestId)}
                      >
                        Cancel Request
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => navigate(`/requests/${req.requestId}`)}
                    >
                      Inspect Details
                    </Button>
                  </div>
                </div>
              )
            })}
          </CardBody>
        </Card>
      )}
    </div>
  )
}
