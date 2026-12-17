import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft, CheckCircle2, Info, Send } from 'lucide-react'
import {
  ITEM_TYPES,
  QUANTITY_BOUNDS,
  SUGGESTED_REGIONS,
  getItemTypeMeta,
} from '../../data/constants'
import {
  generateUuid,
  validateItemType,
  validateQuantity,
  validateRegion,
} from '../../data/validators'
import { useWarmSignal } from '../../context/WarmSignalContext'
import { AlertBanner } from '../../components/ui/AlertBanner'
import { Button } from '../../components/ui/Button'
import { Card, CardBody, CardHeader } from '../../components/ui/Card'

export function CreateRequestPage() {
  const { store, currentUser, createRequest } = useWarmSignal()
  const navigate = useNavigate()

  const [region, setRegion] = useState(currentUser?.region || 'BHOPAL')
  const [itemType, setItemType] = useState('BLANKETS')
  const [quantity, setQuantity] = useState('20')
  const [idempotencyKey] = useState(() => generateUuid())
  const [submitting, setSubmitting] = useState(false)
  const [fieldErrors, setFieldErrors] = useState({})
  const [submitError, setSubmitError] = useState('')

  const normalizedRegion = region.trim().toUpperCase()
  const parsedQty = Number(quantity)

  // Read-only match preview hint (does not reserve anything)
  const matchPreview = useMemo(() => {
    if (validateRegion(normalizedRegion) || validateQuantity(parsedQty)) return null
    const candidates = store.inventory
      .filter(
        (inv) =>
          inv.region === normalizedRegion &&
          inv.itemType === itemType &&
          inv.availableQty >= parsedQty
      )
      .sort((a, b) =>
        b.availableQty !== a.availableQty
          ? b.availableQty - a.availableQty
          : a.inventoryId.localeCompare(b.inventoryId)
      )
    return candidates[0] ?? null
  }, [store.inventory, normalizedRegion, itemType, parsedQty])

  const handleSubmit = (e) => {
    e.preventDefault()
    setSubmitError('')

    const errors = {
      region: validateRegion(normalizedRegion),
      itemType: validateItemType(itemType),
      quantity: validateQuantity(parsedQty),
    }

    if (errors.region || errors.itemType || errors.quantity) {
      setFieldErrors(errors)
      return
    }
    setFieldErrors({})
    setSubmitting(true)

    setTimeout(() => {
      const res = createRequest({
        region: normalizedRegion,
        itemType,
        quantity: parsedQty,
        idempotencyKey,
      })
      setSubmitting(false)
      if (!res.ok) {
        setSubmitError(res.message)
        return
      }
      navigate(`/requests/${res.request.requestId}`)
    }, 250)
  }

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex items-center gap-3">
        <Button variant="ghost" size="sm" onClick={() => navigate('/requester')}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back
        </Button>
        <div>
          <h1 className="text-2xl font-extrabold text-[#1C2430]">Create Emergency Resource Request</h1>
          <p className="text-sm text-stone-600">
            One item type per request (1–100 units). Quantity cannot be changed after submission.
          </p>
        </div>
      </div>

      <Card>
        <CardHeader
          title="Request Specifications"
          subtitle="Matches automatically against regional organisation inventory without reserving stock"
        />
        <CardBody className="space-y-5">
          {submitError && <AlertBanner variant="error">{submitError}</AlertBanner>}

          <form onSubmit={handleSubmit} className="space-y-5" noValidate>
            {/* Region */}
            <div>
              <label htmlFor="req-region" className="block text-sm font-semibold text-[#1C2430] mb-1.5">
                Region Code
              </label>
              <input
                id="req-region"
                type="text"
                value={region}
                onChange={(e) => setRegion(e.target.value.toUpperCase())}
                placeholder="BHOPAL"
                className="w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm font-mono uppercase focus:outline-none focus:ring-2 focus:ring-amber-600"
                aria-invalid={Boolean(fieldErrors.region)}
              />
              <div className="mt-2 flex flex-wrap gap-1.5">
                {SUGGESTED_REGIONS.map((r) => (
                  <button
                    key={r}
                    type="button"
                    onClick={() => setRegion(r)}
                    className={`px-2.5 py-1 rounded-lg text-xs font-mono font-semibold border cursor-pointer ${
                      normalizedRegion === r
                        ? 'bg-[#1C2430] text-white border-[#1C2430]'
                        : 'bg-stone-50 text-stone-700 border-stone-200 hover:bg-stone-100'
                    }`}
                  >
                    {r}
                  </button>
                ))}
              </div>
              {fieldErrors.region && (
                <p className="mt-1.5 text-xs font-medium text-rose-700">{fieldErrors.region}</p>
              )}
            </div>

            {/* Item Type */}
            <div>
              <span className="block text-sm font-semibold text-[#1C2430] mb-2">
                Winter Item Type
              </span>
              <div className="grid sm:grid-cols-3 gap-3">
                {ITEM_TYPES.map((item) => {
                  const selected = itemType === item.value
                  return (
                    <button
                      key={item.value}
                      type="button"
                      onClick={() => setItemType(item.value)}
                      className={`text-left rounded-xl border p-3.5 transition-colors cursor-pointer ${
                        selected
                          ? 'border-[#C25E00] bg-amber-50/70 ring-1 ring-[#C25E00]'
                          : 'border-stone-200 bg-white hover:border-stone-300'
                      }`}
                    >
                      <p className="text-sm font-bold text-[#1C2430]">{item.label}</p>
                      <p className="text-xs text-stone-500 mt-1">{item.description}</p>
                    </button>
                  )
                })}
              </div>
            </div>

            {/* Quantity */}
            <div className="grid sm:grid-cols-2 gap-4 items-start">
              <div>
                <label htmlFor="req-qty" className="block text-sm font-semibold text-[#1C2430] mb-1.5">
                  Quantity ({QUANTITY_BOUNDS.min}–{QUANTITY_BOUNDS.max})
                </label>
                <input
                  id="req-qty"
                  type="number"
                  min={QUANTITY_BOUNDS.min}
                  max={QUANTITY_BOUNDS.max}
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                  className="w-full rounded-xl border border-stone-300 px-3.5 py-2.5 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-amber-600"
                  aria-invalid={Boolean(fieldErrors.quantity)}
                />
                {fieldErrors.quantity && (
                  <p className="mt-1.5 text-xs font-medium text-rose-700">{fieldErrors.quantity}</p>
                )}
                <p className="mt-1 text-xs text-stone-500">
                  Immutable once submitted. One inventory source fulfills the entire quantity.
                </p>
              </div>

              <div className="rounded-xl border border-stone-200 bg-stone-50 p-3.5">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-stone-500">
                  Idempotency-Key (UUID)
                </p>
                <p className="mt-1 text-xs font-mono text-stone-700 break-all">{idempotencyKey}</p>
                <p className="mt-1 text-[11px] text-stone-500">
                  Used as `requestId` to prevent duplicate requests on retries.
                </p>
              </div>
            </div>

            {/* Matcher Preview */}
            <div className="rounded-2xl border border-stone-200 bg-[#FAF8F5] p-4 flex items-start gap-3">
              {matchPreview ? (
                <>
                  <CheckCircle2 className="h-5 w-5 text-emerald-700 shrink-0 mt-0.5" aria-hidden="true" />
                  <div className="text-xs text-stone-700 space-y-1">
                    <p className="font-bold text-[#1C2430]">
                      Candidate Proposal Available: {matchPreview.organisationId}
                    </p>
                    <p>
                      Inventory <span className="font-mono">{matchPreview.inventoryId}</span> has{' '}
                      <strong>{matchPreview.availableQty}</strong> available{' '}
                      {getItemTypeMeta(itemType).shortLabel.toLowerCase()} in{' '}
                      <span className="font-mono">{normalizedRegion}</span>. Submitting creates a{' '}
                      <span className="font-semibold">PENDING proposal</span> without reserving stock until coordinator approval.
                    </p>
                  </div>
                </>
              ) : (
                <>
                  <Info className="h-5 w-5 text-amber-700 shrink-0 mt-0.5" aria-hidden="true" />
                  <div className="text-xs text-stone-700 space-y-1">
                    <p className="font-bold text-[#1C2430]">Will Submit as UNMATCHED</p>
                    <p>
                      No regional inventory currently has enough unreserved stock for this request. You can still submit now and re-run matching once stock is added.
                    </p>
                  </div>
                </>
              )}
            </div>

            <div className="flex items-center justify-end gap-3 pt-2">
              <Button variant="outline" onClick={() => navigate('/requester')}>
                Cancel
              </Button>
              <Button type="submit" loading={submitting} size="lg">
                <Send className="h-4 w-4" aria-hidden="true" />
                Submit Emergency Request
              </Button>
            </div>
          </form>
        </CardBody>
      </Card>
    </div>
  )
}
