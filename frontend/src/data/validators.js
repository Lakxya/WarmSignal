import {
  DELTA_BOUNDS,
  ITEM_TYPES,
  QUANTITY_BOUNDS,
  REGION_REGEX,
} from './constants'

const VALID_ITEM_TYPES = new Set(ITEM_TYPES.map((item) => item.value))

export function validateRegion(value) {
  const normalized = String(value ?? '').trim().toUpperCase()
  if (!normalized) {
    return 'Region code is required.'
  }
  if (!REGION_REGEX.test(normalized)) {
    return 'Region must be 2–32 uppercase letters or digits starting with a letter (e.g. BHOPAL).'
  }
  return null
}

export function validateItemType(value) {
  if (!VALID_ITEM_TYPES.has(value)) {
    return 'Select one of BLANKETS, WARM_CLOTHING, or FOOD_PACKS.'
  }
  return null
}

export function validateQuantity(value) {
  const num = Number(value)
  if (!Number.isInteger(num)) {
    return 'Quantity must be a whole number.'
  }
  if (num < QUANTITY_BOUNDS.min || num > QUANTITY_BOUNDS.max) {
    return `Quantity must be between ${QUANTITY_BOUNDS.min} and ${QUANTITY_BOUNDS.max}.`
  }
  return null
}

export function validateDisplayName(value) {
  const trimmed = String(value ?? '').trim()
  if (!trimmed) {
    return 'Display name is required.'
  }
  if (trimmed.length > 80) {
    return 'Display name must be 80 characters or fewer.'
  }
  return null
}

export function validateAvailableQtyDelta(delta, currentAvailableQty) {
  const num = Number(delta)
  if (!Number.isInteger(num) || num === 0) {
    return 'Stock adjustment must be a non-zero whole number.'
  }
  if (num < DELTA_BOUNDS.min || num > DELTA_BOUNDS.max) {
    return `Adjustment must be between ${DELTA_BOUNDS.min} and ${DELTA_BOUNDS.max}.`
  }
  if (currentAvailableQty + num < 0) {
    return `Adjustment cannot reduce available stock below 0 (current available: ${currentAvailableQty}).`
  }
  return null
}

export function validateInitialInventoryQty(value) {
  const num = Number(value)
  if (!Number.isInteger(num) || num < 0 || num > 1000) {
    return 'Initial available quantity must be an integer from 0 to 1000.'
  }
  return null
}

export function formatUtcTimestamp(dateInput = new Date()) {
  const d = typeof dateInput === 'string' ? new Date(dateInput) : dateInput
  return d.toISOString().replace(/\.\d{3}Z$/, 'Z')
}

export function formatFriendlyTime(isoString) {
  if (!isoString) return '—'
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return isoString
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function generateUuid() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    const v = c === 'x' ? r : (r & 0x3) | 0x8
    return v.toString(16)
  })
}
