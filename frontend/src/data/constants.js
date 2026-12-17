export const ROLES = {
  REQUESTER: 'REQUESTER',
  ORGANISATION: 'ORGANISATION',
  VOLUNTEER: 'VOLUNTEER',
}

export const ROLE_META = {
  REQUESTER: {
    label: 'Requester',
    group: 'Requester',
    description: 'Create winter emergency requests, track proposals, and monitor deliveries.',
    homePath: '/requester',
  },
  ORGANISATION: {
    label: 'Organisation',
    group: 'Organisation',
    description: 'Manage inventory, approve allocations, and coordinate delivery interventions.',
    homePath: '/organisation',
  },
  VOLUNTEER: {
    label: 'Volunteer',
    group: 'Volunteer',
    description: 'Review 15-minute delivery offers, accept assignments, and mark completion.',
    homePath: '/volunteer',
  },
}

export const ITEM_TYPES = [
  {
    value: 'BLANKETS',
    label: 'Thermal Blankets',
    shortLabel: 'Blankets',
    description: 'Heavy-duty wool and thermal emergency blankets',
  },
  {
    value: 'WARM_CLOTHING',
    label: 'Warm Clothing',
    shortLabel: 'Warm Clothing',
    description: 'Winter coats, sweaters, thermal layers, and caps',
  },
  {
    value: 'FOOD_PACKS',
    label: 'Food Packs',
    shortLabel: 'Food Packs',
    description: 'Dry rations and ready-to-eat winter nutrition kits',
  },
]

export const SUGGESTED_REGIONS = ['BHOPAL', 'DELHI', 'JAIPUR', 'LUCKNOW', 'SHIMLA']

export const REQUEST_STATUS = {
  OPEN: 'OPEN',
  ALLOCATED: 'ALLOCATED',
  FULFILLED: 'FULFILLED',
  CANCELLED: 'CANCELLED',
}

export const DISPATCH_STATUS = {
  READY: 'READY',
  ASSIGNING: 'ASSIGNING',
  NEEDS_COORDINATOR: 'NEEDS_COORDINATOR',
  COMPLETED: 'COMPLETED',
  CANCELLED: 'CANCELLED',
}

export const MATCH_STATUS = {
  PENDING: 'PENDING',
  UNMATCHED: 'UNMATCHED',
  APPROVED: 'APPROVED',
}

export const BLOCK_REASON = {
  NO_ELIGIBLE_VOLUNTEER: 'NO_ELIGIBLE_VOLUNTEER',
  ATTEMPT_LIMIT: 'ATTEMPT_LIMIT',
}

export const DELIVERY_STATUS = {
  PENDING_ACCEPTANCE: 'PENDING_ACCEPTANCE',
  ACCEPTED: 'ACCEPTED',
  IN_TRANSIT: 'IN_TRANSIT',
  DELIVERED: 'DELIVERED',
  EXPIRED: 'EXPIRED',
  DECLINED: 'DECLINED',
  CANCELLED: 'CANCELLED',
}

export const VOLUNTEER_AVAILABILITY = {
  AVAILABLE: 'AVAILABLE',
  OFFERED: 'OFFERED',
  ASSIGNED: 'ASSIGNED',
  UNAVAILABLE: 'UNAVAILABLE',
}

export const ASSIGNMENT_ACCEPT_MINUTES = 15
export const MAX_ASSIGNMENT_ATTEMPTS = 3
export const MAX_REJECTED_INVENTORY_IDS = 10
export const QUANTITY_BOUNDS = { min: 1, max: 100 }
export const DELTA_BOUNDS = { min: -1000, max: 1000 }
export const REGION_REGEX = /^[A-Z][A-Z0-9]{1,31}$/

export function getItemTypeMeta(itemType) {
  return (
    ITEM_TYPES.find((item) => item.value === itemType) ?? {
      value: itemType,
      label: itemType,
      shortLabel: itemType,
      description: '',
    }
  )
}
