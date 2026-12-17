import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { History } from 'lucide-react'
import { DELIVERY_STATUS, MAX_ASSIGNMENT_ATTEMPTS, getItemTypeMeta } from '../../data/constants'
import { formatFriendlyTime } from '../../data/validators'
import { useWarmSignal } from '../../context/WarmSignalContext'
import { Button } from '../../components/ui/Button'
import { Card, CardBody, CardHeader } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/EmptyState'
import { StatusBadge } from '../../components/ui/StatusBadge'

const FILTERS = [
  'ALL',
  DELIVERY_STATUS.DELIVERED,
  DELIVERY_STATUS.ACCEPTED,
  DELIVERY_STATUS.PENDING_ACCEPTANCE,
  DELIVERY_STATUS.DECLINED,
  DELIVERY_STATUS.EXPIRED,
]

export function VolunteerHistoryPage() {
  const { store, currentUser } = useWarmSignal()
  const navigate = useNavigate()
  const [filter, setFilter] = useState('ALL')

  const myDeliveries = store.deliveries.filter((d) => d.volunteerId === currentUser.userId)
  const visible = filter === 'ALL' ? myDeliveries : myDeliveries.filter((d) => d.status === filter)

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-[#1C2430]">Delivery History</h1>
        <p className="text-sm text-stone-600 mt-1">
          Complete audit log of every delivery attempt offered to your account.
        </p>
      </div>

      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Filter deliveries by status">
        {FILTERS.map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setFilter(tab)}
            className={`px-3 py-1.5 rounded-full text-xs font-semibold border transition-colors cursor-pointer ${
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
          icon={History}
          title="No delivery records in this category"
          description="Your accepted, completed, declined, and expired delivery offers appear here."
        />
      ) : (
        <Card>
          <CardHeader title={`Deliveries (${visible.length})`} />
          <CardBody className="divide-y divide-stone-100 p-0">
            {visible.map((del) => {
              const itemMeta = getItemTypeMeta(del.itemType)
              return (
                <div
                  key={del.deliveryId}
                  className="p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-bold text-[#1C2430]">
                        {del.quantity} × {itemMeta.label}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-stone-100 font-mono text-xs font-semibold">
                        {del.region}
                      </span>
                      <StatusBadge status={del.status} />
                      <span className="text-xs font-mono text-stone-500">
                        Attempt {del.attemptNumber}/{MAX_ASSIGNMENT_ATTEMPTS}
                      </span>
                    </div>
                    <p className="text-xs text-stone-500">
                      Offered {formatFriendlyTime(del.createdAt)} · Updated {formatFriendlyTime(del.updatedAt)} · ID{' '}
                      <span className="font-mono">{del.deliveryId}</span>
                    </p>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => navigate(`/deliveries/${del.deliveryId}`)}
                  >
                    View Details
                  </Button>
                </div>
              )
            })}
          </CardBody>
        </Card>
      )}
    </div>
  )
}
