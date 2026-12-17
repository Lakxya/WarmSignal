import { Link, useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowRight,
  ClipboardCheck,
  Package,
  ShieldCheck,
} from 'lucide-react'
import { DISPATCH_STATUS, REQUEST_STATUS, getItemTypeMeta } from '../../data/constants'
import { useWarmSignal } from '../../context/WarmSignalContext'
import { AlertBanner } from '../../components/ui/AlertBanner'
import { Button } from '../../components/ui/Button'
import { Card, CardBody, CardHeader } from '../../components/ui/Card'
import { StatusBadge } from '../../components/ui/StatusBadge'

export function OrganisationDashboardPage() {
  const { store, currentUser } = useWarmSignal()
  const navigate = useNavigate()

  const orgId = currentUser.organisationId
  const myInventory = store.inventory.filter((i) => i.organisationId === orgId)
  const myProposals = store.requests.filter(
    (r) => r.status === REQUEST_STATUS.OPEN && r.proposedOrganisationId === orgId
  )
  const myAllocated = store.requests.filter((r) => r.allocatedOrganisationId === orgId)
  const interventions = myAllocated.filter(
    (r) => r.dispatchStatus === DISPATCH_STATUS.NEEDS_COORDINATOR
  )

  const totalAvailable = myInventory.reduce((sum, i) => sum + i.availableQty, 0)
  const totalReserved = myInventory.reduce((sum, i) => sum + i.reservedQty, 0)

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-[#1C2430]">Organisation Dashboard</h1>
          <p className="text-sm text-stone-600 mt-1">
            {currentUser.displayName} ({orgId}) · Coordinator authority active
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => navigate('/organisation/inventory')}>
            Manage Inventory
          </Button>
          <Button onClick={() => navigate('/organisation/proposals')}>
            Review Proposals ({myProposals.length})
          </Button>
        </div>
      </div>

      {interventions.length > 0 && (
        <AlertBanner
          variant="warning"
          title={`${interventions.length} allocated request${interventions.length > 1 ? 's' : ''} require coordinator intervention`}
          action={
            <Button size="sm" variant="dark" onClick={() => navigate('/organisation/dispatch')}>
              Open Dispatch Queue
            </Button>
          }
        >
          Automated volunteer assignment paused (`NO_ELIGIBLE_VOLUNTEER` or `ATTEMPT_LIMIT`). Review the attempt trail to assign a volunteer or release reserved stock.
        </AlertBanner>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card>
          <CardBody className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-stone-500">Available Stock</p>
              <p className="text-2xl font-extrabold text-[#1C2430] mt-1 tabular-nums">{totalAvailable}</p>
              <p className="text-xs text-stone-500 mt-0.5">{myInventory.length} inventory rows</p>
            </div>
            <div className="h-10 w-10 rounded-xl bg-teal-50 text-[#0F5E59] flex items-center justify-center">
              <Package className="h-5 w-5" aria-hidden="true" />
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardBody className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-stone-500">Reserved Units</p>
              <p className="text-2xl font-extrabold text-[#1C2430] mt-1 tabular-nums">{totalReserved}</p>
              <p className="text-xs text-stone-500 mt-0.5">Locked for allocations</p>
            </div>
            <div className="h-10 w-10 rounded-xl bg-amber-50 text-[#C25E00] flex items-center justify-center">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardBody className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-stone-500">Incoming Proposals</p>
              <p className="text-2xl font-extrabold text-[#1C2430] mt-1 tabular-nums">{myProposals.length}</p>
              <p className="text-xs text-stone-500 mt-0.5">Awaiting approval</p>
            </div>
            <div className="h-10 w-10 rounded-xl bg-sky-50 text-sky-700 flex items-center justify-center">
              <ClipboardCheck className="h-5 w-5" aria-hidden="true" />
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardBody className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-stone-500">Interventions</p>
              <p className="text-2xl font-extrabold text-rose-700 mt-1 tabular-nums">{interventions.length}</p>
              <p className="text-xs text-stone-500 mt-0.5">Needs coordinator</p>
            </div>
            <div className="h-10 w-10 rounded-xl bg-rose-50 text-rose-700 flex items-center justify-center">
              <AlertTriangle className="h-5 w-5" aria-hidden="true" />
            </div>
          </CardBody>
        </Card>
      </div>

      {/* Split Queues */}
      <div className="grid lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader
            title="Proposed Matches"
            subtitle="Requests matched to your inventory (0 stock reserved until approved)"
            action={
              <Link
                to="/organisation/proposals"
                className="text-xs font-semibold text-[#C25E00] hover:underline inline-flex items-center gap-1"
              >
                Open approvals
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            }
          />
          <CardBody>
            {myProposals.length === 0 ? (
              <p className="text-sm text-stone-500 py-4 text-center">No pending proposals right now.</p>
            ) : (
              <div className="space-y-3">
                {myProposals.map((req) => (
                  <div
                    key={req.requestId}
                    className="rounded-xl border border-stone-200 p-3.5 flex items-center justify-between gap-3"
                  >
                    <div>
                      <p className="text-sm font-bold text-[#1C2430]">
                        {req.quantity} × {getItemTypeMeta(req.itemType).label}
                      </p>
                      <p className="text-xs text-stone-500 font-mono mt-0.5">
                        {req.region} · Inventory: {req.proposedInventoryId}
                      </p>
                    </div>
                    <Button size="sm" onClick={() => navigate('/organisation/proposals')}>
                      Review
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title="Active Dispatch & Interventions"
            subtitle="Track attempt counters (max 3) and volunteer progress"
            action={
              <Link
                to="/organisation/dispatch"
                className="text-xs font-semibold text-[#C25E00] hover:underline inline-flex items-center gap-1"
              >
                Manage dispatch
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            }
          />
          <CardBody>
            {myAllocated.length === 0 ? (
              <p className="text-sm text-stone-500 py-4 text-center">No allocated requests yet.</p>
            ) : (
              <div className="space-y-3">
                {myAllocated.slice(0, 4).map((req) => (
                  <div
                    key={req.requestId}
                    className="rounded-xl border border-stone-200 p-3.5 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-bold text-[#1C2430]">
                          {req.allocatedQuantity} × {getItemTypeMeta(req.itemType).shortLabel}
                        </span>
                        <StatusBadge status={req.dispatchStatus} />
                        {req.assignmentBlockReason && <StatusBadge status={req.assignmentBlockReason} />}
                      </div>
                      <p className="text-xs text-stone-500 mt-1">
                        {req.region} · Attempts: {req.attemptCount}/3
                      </p>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => navigate(`/requests/${req.requestId}`)}
                    >
                      Inspect
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </CardBody>
        </Card>
      </div>
    </div>
  )
}
