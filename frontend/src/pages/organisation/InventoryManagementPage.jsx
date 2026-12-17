import { useState } from 'react'
import { Minus, Package, Plus, PlusCircle } from 'lucide-react'
import {
  ITEM_TYPES,
  SUGGESTED_REGIONS,
  getItemTypeMeta,
} from '../../data/constants'
import {
  validateAvailableQtyDelta,
  validateInitialInventoryQty,
  validateRegion,
} from '../../data/validators'
import { useWarmSignal } from '../../context/WarmSignalContext'
import { AlertBanner } from '../../components/ui/AlertBanner'
import { Button } from '../../components/ui/Button'
import { Card, CardBody, CardHeader } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/EmptyState'

export function InventoryManagementPage() {
  const { store, currentUser, createInventory, adjustInventory } = useWarmSignal()

  const [region, setRegion] = useState(currentUser.region || 'BHOPAL')
  const [itemType, setItemType] = useState('BLANKETS')
  const [initialQty, setInitialQty] = useState('40')
  const [formError, setFormError] = useState('')
  const [deltaInputs, setDeltaInputs] = useState({})
  const [rowErrors, setRowErrors] = useState({})

  const myInventory = store.inventory.filter(
    (inv) => inv.organisationId === currentUser.organisationId
  )

  const handleCreate = (e) => {
    e.preventDefault()
    setFormError('')

    const normalizedRegion = region.trim().toUpperCase()
    const regErr = validateRegion(normalizedRegion)
    const qtyErr = validateInitialInventoryQty(Number(initialQty))
    if (regErr || qtyErr) {
      setFormError(regErr || qtyErr)
      return
    }

    const res = createInventory({
      region: normalizedRegion,
      itemType,
      availableQty: Number(initialQty),
    })
    if (!res.ok) {
      setFormError(res.message)
      return
    }
    setInitialQty('40')
  }

  const handleDeltaApply = (inv, sign = 1) => {
    const rawVal = deltaInputs[inv.inventoryId] ?? '10'
    const parsed = Number(rawVal) * sign
    const err = validateAvailableQtyDelta(parsed, inv.availableQty)
    if (err) {
      setRowErrors((prev) => ({ ...prev, [inv.inventoryId]: err }))
      return
    }
    const res = adjustInventory(inv.inventoryId, parsed)
    if (!res.ok) {
      setRowErrors((prev) => ({ ...prev, [inv.inventoryId]: res.message }))
      return
    }
    setRowErrors((prev) => ({ ...prev, [inv.inventoryId]: '' }))
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-[#1C2430]">Inventory Management</h1>
        <p className="text-sm text-stone-600 mt-1">
          Manage unreserved stock (`availableQty`) by region and item type. `reservedQty` is controlled exclusively by allocation and delivery transactions.
        </p>
      </div>

      {/* Add Stock Row */}
      <Card>
        <CardHeader
          title="Add Inventory Row"
          subtitle="Region and item type are immutable once created"
        />
        <CardBody className="space-y-4">
          {formError && <AlertBanner variant="error">{formError}</AlertBanner>}

          <form onSubmit={handleCreate} className="grid sm:grid-cols-4 gap-4 items-end">
            <div>
              <label htmlFor="inv-region" className="block text-xs font-semibold text-[#1C2430] mb-1.5">
                Region
              </label>
              <input
                id="inv-region"
                type="text"
                list="inv-regions"
                value={region}
                onChange={(e) => setRegion(e.target.value.toUpperCase())}
                className="w-full rounded-xl border border-stone-300 px-3 py-2 text-sm font-mono uppercase focus:outline-none focus:ring-2 focus:ring-amber-600"
              />
              <datalist id="inv-regions">
                {SUGGESTED_REGIONS.map((r) => (
                  <option key={r} value={r} />
                ))}
              </datalist>
            </div>

            <div>
              <label htmlFor="inv-item" className="block text-xs font-semibold text-[#1C2430] mb-1.5">
                Item Type
              </label>
              <select
                id="inv-item"
                value={itemType}
                onChange={(e) => setItemType(e.target.value)}
                className="w-full rounded-xl border border-stone-300 px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-amber-600"
              >
                {ITEM_TYPES.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="inv-qty" className="block text-xs font-semibold text-[#1C2430] mb-1.5">
                Initial Available Qty
              </label>
              <input
                id="inv-qty"
                type="number"
                min={0}
                max={1000}
                value={initialQty}
                onChange={(e) => setInitialQty(e.target.value)}
                className="w-full rounded-xl border border-stone-300 px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-amber-600"
              />
            </div>

            <Button type="submit" className="w-full">
              <PlusCircle className="h-4 w-4" aria-hidden="true" />
              Create Row
            </Button>
          </form>
        </CardBody>
      </Card>

      {/* Inventory List */}
      {myInventory.length === 0 ? (
        <EmptyState
          icon={Package}
          title="No inventory rows yet"
          description="Add blankets, warm clothing, or food packs above so the regional matcher can propose requests to your organisation."
        />
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {myInventory.map((inv) => {
            const itemMeta = getItemTypeMeta(inv.itemType)
            const deltaVal = deltaInputs[inv.inventoryId] ?? '10'
            const err = rowErrors[inv.inventoryId]

            return (
              <Card key={inv.inventoryId}>
                <CardBody className="space-y-4">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="text-base font-bold text-[#1C2430]">{itemMeta.label}</h3>
                        <span className="px-2 py-0.5 rounded bg-stone-100 font-mono text-xs font-semibold text-stone-700">
                          {inv.region}
                        </span>
                      </div>
                      <p className="text-xs font-mono text-stone-400 mt-0.5">{inv.inventoryId}</p>
                    </div>
                  </div>

                  {/* Available vs Reserved */}
                  <div className="grid grid-cols-2 gap-3">
                    <div className="rounded-xl bg-teal-50/70 border border-teal-200 p-3">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-teal-900">
                        Available (Unreserved)
                      </p>
                      <p className="text-2xl font-extrabold text-[#0F5E59] tabular-nums mt-0.5">
                        {inv.availableQty}
                      </p>
                    </div>
                    <div className="rounded-xl bg-amber-50/70 border border-amber-200 p-3">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-amber-900">
                        Reserved (Locked)
                      </p>
                      <p className="text-2xl font-extrabold text-[#C25E00] tabular-nums mt-0.5">
                        {inv.reservedQty}
                      </p>
                    </div>
                  </div>

                  {/* Adjust availableQtyDelta */}
                  <div className="pt-1 space-y-2">
                    <label
                      htmlFor={`delta-${inv.inventoryId}`}
                      className="block text-xs font-semibold text-stone-600"
                    >
                      Adjust Available Stock (`availableQtyDelta`)
                    </label>
                    <div className="flex items-center gap-2">
                      <input
                        id={`delta-${inv.inventoryId}`}
                        type="number"
                        min={1}
                        max={1000}
                        value={deltaVal}
                        onChange={(e) =>
                          setDeltaInputs((prev) => ({ ...prev, [inv.inventoryId]: e.target.value }))
                        }
                        className="w-24 rounded-xl border border-stone-300 px-3 py-1.5 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-amber-600"
                      />
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => handleDeltaApply(inv, 1)}
                      >
                        <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                        Restock
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleDeltaApply(inv, -1)}
                      >
                        <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                        Shrink
                      </Button>
                    </div>
                    {err && <p className="text-xs font-medium text-rose-700">{err}</p>}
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
