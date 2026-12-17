import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CheckCircle2, ClipboardCheck, Info, XCircle } from 'lucide-react'
import { REQUEST_STATUS, getItemTypeMeta } from '../../data/constants'
import { formatFriendlyTime, generateUuid } from '../../data/validators'
import { useWarmSignal } from '../../context/WarmSignalContext'
import { AlertBanner } from '../../components/ui/AlertBanner'
import { Button } from '../../components/ui/Button'
import { Card, CardBody, CardHeader } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/EmptyState'
import { StatusBadge } from '../../components/ui/StatusBadge'

export function ProposalsQueuePage() {
  const { store, currentUser, approveAllocation, dismissProposal } = useWarmSignal()
  const navigate = useNavigate()
  const [errorMsg, setErrorMsg] = useState('')
  const [processingId, setProcessingId] = useState(null)

  const proposals = store.requests.filter(
    (r) =>
      r.status === REQUEST_STATUS.OPEN &&
      r.proposedOrganisationId === currentUser.organisationId
  )

  const handleApprove = (req) => {
    setErrorMsg('')
    setProcessingId(req.requestId)
    setTimeout(() => {
      const res = approveAllocation(req.requestId, generateUuid())
      setProcessingId(null)
      if (!res.ok) {
        setErrorMsg(`${res.errorCode}: ${res.message}`)
        return
      }
      navigate('/organisation/dispatch')
    }, 250)
  }

  const handleDismiss = (req) => {
    setErrorMsg('')
    const res = dismissProposal(req.requestId)
    if (!res.ok) {
      setErrorMsg(`${res.errorCode}: ${res.message}`)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-[#1C2430]">Incoming Requests & Proposed Matches</h1>
        <p className="text-sm text-stone-600 mt-1">
          Coordinator approval interface. Approving a match performs atomic inventory allocation first, then starts volunteer assignment separately.
        </p>
      </div>

      <AlertBanner variant="info" title="Allocation and assignment are separate transactions">
        <div className="flex items-start gap-2">
          <span>
            <strong>Step 1 (Allocation):</strong> Reserves requested quantity from your matched inventory row and moves the request to `ALLOCATED`.{' '}
            <strong>Step 2 (Assignment):</strong> Independently offers a 15-minute delivery attempt to an eligible volunteer in the same region.
          </span>
        </div>
      </AlertBanner>

      {errorMsg && <AlertBanner variant="error">{errorMsg}</AlertBanner>}

      {proposals.length === 0 ? (
        <EmptyState
          icon={ClipboardCheck}
          title="No incoming proposals awaiting approval"
          description="When a requester submits a regional request that matches your unreserved stock, it appears here for coordinator review."
          action={
            <Button variant="outline" onClick={() => navigate('/organisation/dispatch')}>
              View Active Dispatches
            </Button>
          }
        />
      ) : (
        <div className="space-y-4">
          {proposals.map((req) => {
            const itemMeta = getItemTypeMeta(req.itemType)
            const inv = store.inventory.find((i) => i.inventoryId === req.proposedInventoryId)
            const requester = store.profiles.find((p) => p.userId === req.requesterId)
            const hasStock = inv && inv.availableQty >= req.quantity

            return (
              <Card key={req.requestId}>
                <CardHeader
                  title={`${req.quantity} × ${itemMeta.label}`}
                  subtitle={`Requested by ${requester?.displayName ?? req.requesterId} · ${formatFriendlyTime(req.createdAt)}`}
                  action={
                    <div className="flex items-center gap-2">
                      <span className="px-2.5 py-0.5 rounded bg-stone-100 font-mono text-xs font-semibold text-stone-800">
                        {req.region}
                      </span>
                      <StatusBadge status={req.matchStatus} />
                    </div>
                  }
                />
                <CardBody className="space-y-4">
                  <div className="grid sm:grid-cols-3 gap-4 text-xs bg-[#FAF8F5] rounded-xl p-3.5 border border-stone-200/80">
                    <div>
                      <p className="text-stone-500 font-semibold">Matched Inventory</p>
                      <p className="font-mono font-semibold text-[#1C2430] mt-0.5">
                        {req.proposedInventoryId}
                      </p>
                    </div>
                    <div>
                      <p className="text-stone-500 font-semibold">Current Available vs Needed</p>
                      <p className="font-semibold text-[#1C2430] mt-0.5">
                        {inv ? `${inv.availableQty} available` : 'Missing'} / {req.quantity} needed
                      </p>
                    </div>
                    <div>
                      <p className="text-stone-500 font-semibold">Coordinator Permission</p>
                      <p className="font-semibold text-[#0F5E59] mt-0.5">
                        {currentUser.membershipRole === 'coordinator'
                          ? 'Verified coordinator'
                          : 'Read-only member'}
                      </p>
                    </div>
                  </div>

                  {!hasStock && (
                    <AlertBanner variant="warning">
                      Current unreserved stock is below the requested quantity. Restock inventory or dismiss this proposal so the matcher can try another organisation.
                    </AlertBanner>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                    <div className="flex items-center gap-1.5 text-xs text-stone-500">
                      <Info className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Dismissing stores no reservation and tries the next candidate.</span>
                    </div>

                    <div className="flex flex-wrap items-center gap-2.5">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => navigate(`/requests/${req.requestId}`)}
                      >
                        Full Details
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleDismiss(req)}
                        disabled={processingId === req.requestId}
                      >
                        <XCircle className="h-4 w-4" aria-hidden="true" />
                        Dismiss Proposal
                      </Button>
                      <Button
                        size="sm"
                        loading={processingId === req.requestId}
                        disabled={!hasStock || currentUser.membershipRole !== 'coordinator'}
                        onClick={() => handleApprove(req)}
                      >
                        <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                        Approve Allocation (Reserve {req.quantity})
                      </Button>
                    </div>
                  </div>
                </CardBody>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
