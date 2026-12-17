import { createContext, useCallback, useContext, useMemo, useState } from 'react'
import {
  ASSIGNMENT_ACCEPT_MINUTES,
  BLOCK_REASON,
  DELIVERY_STATUS,
  DISPATCH_STATUS,
  MATCH_STATUS,
  MAX_ASSIGNMENT_ATTEMPTS,
  MAX_REJECTED_INVENTORY_IDS,
  REQUEST_STATUS,
  ROLES,
  VOLUNTEER_AVAILABILITY,
} from '../data/constants'
import { createInitialMockState } from '../data/mockSeed'
import {
  formatUtcTimestamp,
  generateUuid,
  validateAvailableQtyDelta,
  validateDisplayName,
  validateInitialInventoryQty,
  validateItemType,
  validateQuantity,
  validateRegion,
} from '../data/validators'

const WarmSignalContext = createContext(null)

function findBestInventoryMatch(inventory, { region, itemType, quantity, rejectedInventoryIds = [] }) {
  const rejectedSet = new Set(rejectedInventoryIds)
  const candidates = inventory
    .filter(
      (row) =>
        row.region === region &&
        row.itemType === itemType &&
        row.availableQty >= quantity &&
        !rejectedSet.has(row.inventoryId)
    )
    .sort((a, b) => {
      if (b.availableQty !== a.availableQty) {
        return b.availableQty - a.availableQty
      }
      return a.inventoryId.localeCompare(b.inventoryId)
    })

  return candidates[0] ?? null
}

function attemptVolunteerAssignment(draft, requestId, nowIso, explicitVolunteerId = null) {
  const reqIndex = draft.requests.findIndex((r) => r.requestId === requestId)
  if (reqIndex === -1) return { assigned: false, delivery: null }

  const req = draft.requests[reqIndex]
  if (req.status !== REQUEST_STATUS.ALLOCATED || req.attemptCount >= MAX_ASSIGNMENT_ATTEMPTS) {
    draft.requests[reqIndex] = {
      ...req,
      dispatchStatus: DISPATCH_STATUS.NEEDS_COORDINATOR,
      assignmentBlockReason: BLOCK_REASON.ATTEMPT_LIMIT,
      updatedAt: nowIso,
    }
    return { assigned: false, delivery: null }
  }

  const attemptedSet = new Set(req.attemptedVolunteerIds)

  let volunteerIndex = -1
  if (explicitVolunteerId) {
    volunteerIndex = draft.profiles.findIndex(
      (p) =>
        p.userId === explicitVolunteerId &&
        p.role === ROLES.VOLUNTEER &&
        p.region === req.region &&
        p.availability === VOLUNTEER_AVAILABILITY.AVAILABLE &&
        !p.currentAssignmentId &&
        !attemptedSet.has(p.userId)
    )
    if (volunteerIndex === -1) {
      return {
        assigned: false,
        delivery: null,
        errorCode: 'VOLUNTEER_UNAVAILABLE',
        message: 'Selected volunteer is unavailable, outside the region, or already tried.',
      }
    }
  } else {
    volunteerIndex = draft.profiles.findIndex(
      (p) =>
        p.role === ROLES.VOLUNTEER &&
        p.region === req.region &&
        p.availability === VOLUNTEER_AVAILABILITY.AVAILABLE &&
        !p.currentAssignmentId &&
        !attemptedSet.has(p.userId)
    )
  }

  if (volunteerIndex === -1) {
    draft.requests[reqIndex] = {
      ...req,
      dispatchStatus: DISPATCH_STATUS.NEEDS_COORDINATOR,
      assignmentBlockReason: BLOCK_REASON.NO_ELIGIBLE_VOLUNTEER,
      updatedAt: nowIso,
    }
    return { assigned: false, delivery: null }
  }

  const volunteer = draft.profiles[volunteerIndex]
  const deliveryId = `del-${generateUuid().slice(0, 8)}`
  const attemptNumber = req.attemptCount + 1
  const expiresAt = formatUtcTimestamp(
    new Date(new Date(nowIso).getTime() + ASSIGNMENT_ACCEPT_MINUTES * 60 * 1000)
  )

  const newDelivery = {
    deliveryId,
    requestId: req.requestId,
    inventoryId: req.allocatedInventoryId,
    organisationId: req.allocatedOrganisationId,
    volunteerId: volunteer.userId,
    attemptNumber,
    status: DELIVERY_STATUS.PENDING_ACCEPTANCE,
    quantity: req.allocatedQuantity,
    region: req.region,
    itemType: req.itemType,
    expiresAt,
    createdAt: nowIso,
    updatedAt: nowIso,
  }

  draft.deliveries = [newDelivery, ...draft.deliveries]
  draft.profiles[volunteerIndex] = {
    ...volunteer,
    availability: VOLUNTEER_AVAILABILITY.OFFERED,
    currentAssignmentId: deliveryId,
    updatedAt: nowIso,
  }
  draft.requests[reqIndex] = {
    ...req,
    dispatchStatus: DISPATCH_STATUS.ASSIGNING,
    assignmentBlockReason: null,
    attemptCount: attemptNumber,
    attemptedVolunteerIds: [...req.attemptedVolunteerIds, volunteer.userId],
    activeDeliveryId: deliveryId,
    updatedAt: nowIso,
  }

  return { assigned: true, delivery: newDelivery }
}

export function WarmSignalProvider({ children }) {
  const [store, setStore] = useState(() => createInitialMockState())
  const [activeUserId, setActiveUserId] = useState(null)
  const [toast, setToast] = useState(null)

  const showToast = useCallback((type, title, detail = '') => {
    const id = Date.now()
    setToast({ id, type, title, detail })
    setTimeout(() => {
      setToast((prev) => (prev?.id === id ? null : prev))
    }, 5200)
  }, [])

  const dismissToast = useCallback(() => setToast(null), [])

  const currentUser = useMemo(
    () => store.profiles.find((p) => p.userId === activeUserId) ?? null,
    [store.profiles, activeUserId]
  )

  const signInWithPersona = useCallback(
    (userId) => {
      const target = store.profiles.find((p) => p.userId === userId)
      if (!target) return { ok: false, message: 'Demo profile not found.' }
      setActiveUserId(target.userId)
      showToast('success', `Signed in as ${target.displayName}`, `Role: ${target.role} · Region: ${target.region}`)
      return { ok: true, profile: target }
    },
    [store.profiles, showToast]
  )

  const signInDemoForm = useCallback(
    ({ email, role }) => {
      const normalizedEmail = String(email ?? '').trim().toLowerCase()
      const existingByEmail = store.profiles.find(
        (p) => p.demoEmail?.toLowerCase() === normalizedEmail && (!role || p.role === role)
      )
      if (existingByEmail) {
        setActiveUserId(existingByEmail.userId)
        showToast('success', `Welcome back, ${existingByEmail.displayName}`, `Demo session active (${existingByEmail.role})`)
        return { ok: true, profile: existingByEmail }
      }
      const fallbackByRole = store.profiles.find((p) => p.role === (role || ROLES.REQUESTER))
      if (fallbackByRole) {
        setActiveUserId(fallbackByRole.userId)
        showToast('success', `Signed in to demo ${fallbackByRole.role.toLowerCase()} account`, fallbackByRole.displayName)
        return { ok: true, profile: fallbackByRole }
      }
      return { ok: false, message: 'No matching demo persona.' }
    },
    [store.profiles, showToast]
  )

  const registerDemoAccount = useCallback(
    ({ displayName, region, role, email }) => {
      const nameErr = validateDisplayName(displayName)
      const normalizedRegion = String(region ?? '').trim().toUpperCase()
      const regionErr = validateRegion(normalizedRegion)
      if (nameErr) return { ok: false, message: nameErr }
      if (regionErr) return { ok: false, message: regionErr }
      if (!Object.values(ROLES).includes(role)) {
        return { ok: false, message: 'Select Requester, Organisation, or Volunteer.' }
      }

      const nowIso = formatUtcTimestamp()
      const userId = `demo-${role.toLowerCase()}-${generateUuid().slice(0, 6)}`
      const newProfile = {
        userId,
        role,
        membershipRole: role === ROLES.ORGANISATION ? 'coordinator' : null,
        organisationId: role === ROLES.ORGANISATION ? `ORG_${generateUuid().slice(0, 6).toUpperCase()}` : null,
        displayName: displayName.trim(),
        region: normalizedRegion,
        availability: role === ROLES.VOLUNTEER ? VOLUNTEER_AVAILABILITY.AVAILABLE : null,
        currentAssignmentId: null,
        demoEmail: String(email ?? '').trim().toLowerCase() || `${userId}@example.org`,
        createdAt: nowIso,
        updatedAt: nowIso,
      }

      setStore((prev) => ({
        ...prev,
        profiles: [newProfile, ...prev.profiles],
      }))
      setActiveUserId(userId)
      showToast('success', 'Demo profile bootstrapped', `${newProfile.displayName} (${newProfile.role})`)
      return { ok: true, profile: newProfile }
    },
    [showToast]
  )

  const signOut = useCallback(() => {
    setActiveUserId(null)
    showToast('info', 'Signed out of demo session')
  }, [showToast])

  const resetDemoData = useCallback(() => {
    setStore(createInitialMockState())
    showToast('info', 'Demo workspace reset', 'Restored initial requests, inventory, and 3-attempt audit examples.')
  }, [showToast])

  const updateProfile = useCallback(
    ({ displayName, region, availability }) => {
      if (!currentUser) return { ok: false, errorCode: 'UNAUTHENTICATED', message: 'Sign in first.' }
      const nameErr = validateDisplayName(displayName)
      const normalizedRegion = String(region ?? '').trim().toUpperCase()
      const regionErr = validateRegion(normalizedRegion)
      if (nameErr) return { ok: false, errorCode: 'VALIDATION_ERROR', message: nameErr }
      if (regionErr) return { ok: false, errorCode: 'VALIDATION_ERROR', message: regionErr }

      if (
        currentUser.role === ROLES.VOLUNTEER &&
        availability &&
        availability !== currentUser.availability
      ) {
        if (![VOLUNTEER_AVAILABILITY.AVAILABLE, VOLUNTEER_AVAILABILITY.UNAVAILABLE].includes(availability)) {
          return {
            ok: false,
            errorCode: 'ILLEGAL_TRANSITION',
            message: 'Volunteers may only toggle between AVAILABLE and UNAVAILABLE.',
          }
        }
        if (currentUser.currentAssignmentId) {
          return {
            ok: false,
            errorCode: 'ILLEGAL_TRANSITION',
            message: 'Cannot change availability while an active offer or assignment lock exists.',
          }
        }
      }

      const nowIso = formatUtcTimestamp()
      setStore((prev) => ({
        ...prev,
        profiles: prev.profiles.map((p) => {
          if (p.userId !== currentUser.userId) return p
          return {
            ...p,
            displayName: displayName.trim(),
            region: normalizedRegion,
            availability:
              p.role === ROLES.VOLUNTEER && availability && !p.currentAssignmentId
                ? availability
                : p.availability,
            updatedAt: nowIso,
          }
        }),
      }))
      showToast('success', 'Profile saved', `${displayName.trim()} · ${normalizedRegion}`)
      return { ok: true }
    },
    [currentUser, showToast]
  )

  const createRequest = useCallback(
    ({ region, itemType, quantity, idempotencyKey }) => {
      if (!currentUser || currentUser.role !== ROLES.REQUESTER) {
        return { ok: false, errorCode: 'FORBIDDEN', message: 'Only Requesters can create requests.' }
      }
      const normalizedRegion = String(region ?? '').trim().toUpperCase()
      const regionErr = validateRegion(normalizedRegion)
      const itemErr = validateItemType(itemType)
      const qtyErr = validateQuantity(quantity)
      if (regionErr || itemErr || qtyErr) {
        return { ok: false, errorCode: 'VALIDATION_ERROR', message: regionErr || itemErr || qtyErr }
      }

      const requestId = idempotencyKey || generateUuid()
      const existing = store.requests.find((r) => r.requestId === requestId)
      if (existing) {
        return { ok: true, request: existing, replayed: true }
      }

      const nowIso = formatUtcTimestamp()
      const parsedQty = Number(quantity)
      const match = findBestInventoryMatch(store.inventory, {
        region: normalizedRegion,
        itemType,
        quantity: parsedQty,
      })

      const newRequest = {
        requestId,
        requesterId: currentUser.userId,
        region: normalizedRegion,
        itemType,
        quantity: parsedQty,
        status: REQUEST_STATUS.OPEN,
        dispatchStatus: DISPATCH_STATUS.READY,
        allocatedInventoryId: null,
        allocatedOrganisationId: null,
        allocatedQuantity: null,
        proposedInventoryId: match ? match.inventoryId : null,
        proposedOrganisationId: match ? match.organisationId : null,
        matchStatus: match ? MATCH_STATUS.PENDING : MATCH_STATUS.UNMATCHED,
        rejectedInventoryIds: [],
        attemptCount: 0,
        attemptedVolunteerIds: [],
        activeDeliveryId: null,
        assignmentBlockReason: null,
        allocationIdempotencyKey: null,
        createdAt: nowIso,
        updatedAt: nowIso,
      }

      setStore((prev) => ({
        ...prev,
        requests: [newRequest, ...prev.requests],
      }))

      showToast(
        'success',
        match ? 'Request created & proposal matched' : 'Request created (currently unmatched)',
        match
          ? `Proposed to organisation ${match.organisationId} without reserving stock yet.`
          : `No inventory in ${normalizedRegion} has ${parsedQty}+ unreserved units right now.`
      )
      return { ok: true, request: newRequest }
    },
    [currentUser, store.requests, store.inventory, showToast]
  )

  const cancelRequest = useCallback(
    (requestId) => {
      if (!currentUser || currentUser.role !== ROLES.REQUESTER) {
        return { ok: false, errorCode: 'FORBIDDEN', message: 'Only the owning requester can cancel.' }
      }
      const req = store.requests.find((r) => r.requestId === requestId && r.requesterId === currentUser.userId)
      if (!req) return { ok: false, errorCode: 'NOT_FOUND', message: 'Request not found.' }
      if (req.status !== REQUEST_STATUS.OPEN) {
        return {
          ok: false,
          errorCode: 'ILLEGAL_TRANSITION',
          message: 'Requesters can only cancel OPEN requests before coordinator allocation.',
        }
      }

      const nowIso = formatUtcTimestamp()
      setStore((prev) => ({
        ...prev,
        requests: prev.requests.map((r) =>
          r.requestId === requestId
            ? {
                ...r,
                status: REQUEST_STATUS.CANCELLED,
                dispatchStatus: DISPATCH_STATUS.CANCELLED,
                proposedInventoryId: null,
                proposedOrganisationId: null,
                updatedAt: nowIso,
              }
            : r
        ),
      }))
      showToast('info', 'Request cancelled', 'No inventory had been reserved.')
      return { ok: true }
    },
    [currentUser, store.requests, showToast]
  )

  const rematchRequest = useCallback(
    (requestId) => {
      if (!currentUser || currentUser.role !== ROLES.REQUESTER) {
        return { ok: false, errorCode: 'FORBIDDEN', message: 'Only the owning requester can re-run matching.' }
      }
      const req = store.requests.find((r) => r.requestId === requestId && r.requesterId === currentUser.userId)
      if (!req) return { ok: false, errorCode: 'NOT_FOUND', message: 'Request not found.' }
      if (req.status !== REQUEST_STATUS.OPEN || req.matchStatus !== MATCH_STATUS.UNMATCHED) {
        return {
          ok: false,
          errorCode: 'ILLEGAL_TRANSITION',
          message: 'Re-matching is allowed only when status is OPEN and matchStatus is UNMATCHED.',
        }
      }

      const nowIso = formatUtcTimestamp()
      const match = findBestInventoryMatch(store.inventory, {
        region: req.region,
        itemType: req.itemType,
        quantity: req.quantity,
        rejectedInventoryIds: req.rejectedInventoryIds,
      })

      setStore((prev) => ({
        ...prev,
        requests: prev.requests.map((r) =>
          r.requestId === requestId
            ? {
                ...r,
                proposedInventoryId: match ? match.inventoryId : null,
                proposedOrganisationId: match ? match.organisationId : null,
                matchStatus: match ? MATCH_STATUS.PENDING : MATCH_STATUS.UNMATCHED,
                updatedAt: nowIso,
              }
            : r
        ),
      }))

      showToast(
        match ? 'success' : 'warning',
        match ? 'Match proposal found' : 'Still no matching inventory',
        match ? `Proposed inventory ${match.inventoryId}` : 'Try again once an organisation adds stock.'
      )
      return { ok: true, matched: Boolean(match) }
    },
    [currentUser, store.requests, store.inventory, showToast]
  )

  const createInventory = useCallback(
    ({ region, itemType, availableQty }) => {
      if (!currentUser || currentUser.role !== ROLES.ORGANISATION) {
        return { ok: false, errorCode: 'FORBIDDEN', message: 'Only Organisation users can create inventory.' }
      }
      const normalizedRegion = String(region ?? '').trim().toUpperCase()
      const regionErr = validateRegion(normalizedRegion)
      const itemErr = validateItemType(itemType)
      const qtyErr = validateInitialInventoryQty(availableQty)
      if (regionErr || itemErr || qtyErr) {
        return { ok: false, errorCode: 'VALIDATION_ERROR', message: regionErr || itemErr || qtyErr }
      }

      const nowIso = formatUtcTimestamp()
      const newInv = {
        inventoryId: `inv-${generateUuid().slice(0, 8)}`,
        organisationId: currentUser.organisationId,
        region: normalizedRegion,
        itemType,
        availableQty: Number(availableQty),
        reservedQty: 0,
        createdAt: nowIso,
        updatedAt: nowIso,
      }

      setStore((prev) => ({
        ...prev,
        inventory: [newInv, ...prev.inventory],
      }))
      showToast('success', 'Inventory row added', `${newInv.availableQty} ${itemType} in ${normalizedRegion}`)
      return { ok: true, inventory: newInv }
    },
    [currentUser, showToast]
  )

  const adjustInventory = useCallback(
    (inventoryId, availableQtyDelta) => {
      if (!currentUser || currentUser.role !== ROLES.ORGANISATION) {
        return { ok: false, errorCode: 'FORBIDDEN', message: 'Organisation membership required.' }
      }
      const inv = store.inventory.find(
        (i) => i.inventoryId === inventoryId && i.organisationId === currentUser.organisationId
      )
      if (!inv) {
        return { ok: false, errorCode: 'NOT_FOUND', message: 'Inventory row not found for your organisation.' }
      }
      const deltaErr = validateAvailableQtyDelta(availableQtyDelta, inv.availableQty)
      if (deltaErr) {
        return { ok: false, errorCode: 'VALIDATION_ERROR', message: deltaErr }
      }

      const nowIso = formatUtcTimestamp()
      const deltaNum = Number(availableQtyDelta)
      setStore((prev) => ({
        ...prev,
        inventory: prev.inventory.map((row) =>
          row.inventoryId === inventoryId
            ? { ...row, availableQty: row.availableQty + deltaNum, updatedAt: nowIso }
            : row
        ),
      }))
      showToast(
        'success',
        'Available stock updated',
        `${deltaNum > 0 ? `+${deltaNum}` : deltaNum} applied. Reserved stock (${inv.reservedQty}) unchanged.`
      )
      return { ok: true }
    },
    [currentUser, store.inventory, showToast]
  )

  const dismissProposal = useCallback(
    (requestId) => {
      if (!currentUser || currentUser.role !== ROLES.ORGANISATION) {
        return { ok: false, errorCode: 'NOT_FOUND', message: 'Proposal not found.' }
      }
      const req = store.requests.find(
        (r) =>
          r.requestId === requestId &&
          r.status === REQUEST_STATUS.OPEN &&
          r.proposedOrganisationId === currentUser.organisationId
      )
      if (!req) return { ok: false, errorCode: 'NOT_FOUND', message: 'Proposal not found.' }
      if (currentUser.membershipRole !== 'coordinator') {
        return { ok: false, errorCode: 'FORBIDDEN', message: 'Coordinator permission is required to dismiss proposals.' }
      }

      const nowIso = formatUtcTimestamp()
      const nextRejected = [...req.rejectedInventoryIds, req.proposedInventoryId].slice(0, MAX_REJECTED_INVENTORY_IDS)
      const nextMatch = findBestInventoryMatch(store.inventory, {
        region: req.region,
        itemType: req.itemType,
        quantity: req.quantity,
        rejectedInventoryIds: nextRejected,
      })

      setStore((prev) => ({
        ...prev,
        requests: prev.requests.map((r) =>
          r.requestId === requestId
            ? {
                ...r,
                rejectedInventoryIds: nextRejected,
                proposedInventoryId: nextMatch ? nextMatch.inventoryId : null,
                proposedOrganisationId: nextMatch ? nextMatch.organisationId : null,
                matchStatus: nextMatch ? MATCH_STATUS.PENDING : MATCH_STATUS.UNMATCHED,
                updatedAt: nowIso,
              }
            : r
        ),
      }))

      showToast(
        'info',
        'Proposal dismissed',
        nextMatch
          ? `Matcher reassigned proposal to ${nextMatch.organisationId}. Zero stock was reserved.`
          : 'No alternate stock candidate available; request moved to UNMATCHED.'
      )
      return { ok: true }
    },
    [currentUser, store.requests, store.inventory, showToast]
  )

  const approveAllocation = useCallback(
    (requestId, idempotencyKey = generateUuid()) => {
      if (!currentUser || currentUser.role !== ROLES.ORGANISATION) {
        return { ok: false, errorCode: 'NOT_FOUND', message: 'Proposal not found.' }
      }
      const req = store.requests.find((r) => r.requestId === requestId)
      if (!req) return { ok: false, errorCode: 'NOT_FOUND', message: 'Request not found.' }

      if (req.allocationIdempotencyKey === idempotencyKey && req.allocatedOrganisationId === currentUser.organisationId) {
        const existingDelivery = store.deliveries.find((d) => d.deliveryId === req.activeDeliveryId) ?? null
        return { ok: true, request: req, assignment: existingDelivery, replayed: true }
      }

      if (req.proposedOrganisationId !== currentUser.organisationId) {
        return { ok: false, errorCode: 'NOT_FOUND', message: 'Proposal does not belong to your organisation.' }
      }
      if (currentUser.membershipRole !== 'coordinator') {
        return { ok: false, errorCode: 'FORBIDDEN', message: 'Coordinator permission required to approve allocation.' }
      }
      if (req.status !== REQUEST_STATUS.OPEN) {
        return { ok: false, errorCode: 'REQUEST_NOT_OPEN', message: 'Request is no longer OPEN.' }
      }

      const inv = store.inventory.find((i) => i.inventoryId === req.proposedInventoryId)
      if (!inv || inv.organisationId !== req.proposedOrganisationId || inv.region !== req.region || inv.itemType !== req.itemType) {
        return { ok: false, errorCode: 'PROPOSAL_MISMATCH', message: 'Proposed inventory no longer matches request parameters.' }
      }
      if (inv.availableQty < req.quantity) {
        return {
          ok: false,
          errorCode: 'INSUFFICIENT_STOCK',
          message: `Insufficient stock (${inv.availableQty} available, ${req.quantity} requested).`,
        }
      }

      const nowIso = formatUtcTimestamp()
      let assignmentOutcome = { assigned: false, delivery: null }

      setStore((prev) => {
        const draft = {
          ...prev,
          profiles: [...prev.profiles],
          inventory: prev.inventory.map((row) =>
            row.inventoryId === inv.inventoryId
              ? {
                  ...row,
                  availableQty: row.availableQty - req.quantity,
                  reservedQty: row.reservedQty + req.quantity,
                  updatedAt: nowIso,
                }
              : row
          ),
          requests: prev.requests.map((r) =>
            r.requestId === requestId
              ? {
                  ...r,
                  status: REQUEST_STATUS.ALLOCATED,
                  dispatchStatus: DISPATCH_STATUS.ASSIGNING,
                  matchStatus: MATCH_STATUS.APPROVED,
                  allocatedInventoryId: inv.inventoryId,
                  allocatedOrganisationId: currentUser.organisationId,
                  allocatedQuantity: req.quantity,
                  allocationIdempotencyKey: idempotencyKey,
                  updatedAt: nowIso,
                }
              : r
          ),
          deliveries: [...prev.deliveries],
        }

        assignmentOutcome = attemptVolunteerAssignment(draft, requestId, nowIso)
        return draft
      })

      showToast(
        assignmentOutcome.assigned ? 'success' : 'warning',
        'Step 1: Allocation committed · Step 2: Assignment run',
        assignmentOutcome.assigned
          ? `Reserved ${req.quantity} units and offered Attempt 1 (15-min window) to a volunteer.`
          : `Reserved ${req.quantity} units, but no eligible volunteer was free in ${req.region}. Moved to NEEDS_COORDINATOR.`
      )
      return { ok: true, assignment: assignmentOutcome.delivery }
    },
    [currentUser, store.requests, store.inventory, store.deliveries, showToast]
  )

  const coordinatorAssignVolunteer = useCallback(
    (requestId, volunteerId) => {
      if (!currentUser || currentUser.role !== ROLES.ORGANISATION) {
        return { ok: false, errorCode: 'NOT_FOUND', message: 'Request not found.' }
      }
      const req = store.requests.find(
        (r) => r.requestId === requestId && r.allocatedOrganisationId === currentUser.organisationId
      )
      if (!req) return { ok: false, errorCode: 'NOT_FOUND', message: 'Allocated request not found for your organisation.' }
      if (currentUser.membershipRole !== 'coordinator') {
        return { ok: false, errorCode: 'FORBIDDEN', message: 'Coordinator permission required.' }
      }
      if (req.attemptCount >= MAX_ASSIGNMENT_ATTEMPTS) {
        return {
          ok: false,
          errorCode: 'ATTEMPT_LIMIT',
          message: 'Maximum 3 assignment attempts reached. A 4th attempt is never allowed.',
        }
      }
      if (
        req.dispatchStatus !== DISPATCH_STATUS.NEEDS_COORDINATOR ||
        req.assignmentBlockReason !== BLOCK_REASON.NO_ELIGIBLE_VOLUNTEER
      ) {
        return {
          ok: false,
          errorCode: 'ILLEGAL_TRANSITION',
          message: 'Manual assignment is only allowed when dispatch is blocked on NO_ELIGIBLE_VOLUNTEER.',
        }
      }

      const nowIso = formatUtcTimestamp()
      let outcome = null

      setStore((prev) => {
        const draft = {
          ...prev,
          profiles: [...prev.profiles],
          inventory: [...prev.inventory],
          requests: [...prev.requests],
          deliveries: [...prev.deliveries],
        }
        outcome = attemptVolunteerAssignment(draft, requestId, nowIso, volunteerId)
        return outcome.assigned ? draft : prev
      })

      if (!outcome?.assigned) {
        return {
          ok: false,
          errorCode: outcome?.errorCode || 'VOLUNTEER_UNAVAILABLE',
          message: outcome?.message || 'Selected volunteer is unavailable.',
        }
      }

      showToast(
        'success',
        `Attempt ${outcome.delivery.attemptNumber} of 3 created`,
        '15-minute volunteer acceptance window started. Inventory reservation unchanged.'
      )
      return { ok: true, delivery: outcome.delivery }
    },
    [currentUser, store.requests, showToast]
  )

  const releaseAllocation = useCallback(
    (requestId) => {
      if (!currentUser || currentUser.role !== ROLES.ORGANISATION) {
        return { ok: false, errorCode: 'NOT_FOUND', message: 'Request not found.' }
      }
      const req = store.requests.find(
        (r) => r.requestId === requestId && r.allocatedOrganisationId === currentUser.organisationId
      )
      if (!req) return { ok: false, errorCode: 'NOT_FOUND', message: 'Allocated request not found.' }
      if (currentUser.membershipRole !== 'coordinator') {
        return { ok: false, errorCode: 'FORBIDDEN', message: 'Coordinator permission required.' }
      }
      if (req.status !== REQUEST_STATUS.ALLOCATED) {
        return { ok: false, errorCode: 'ILLEGAL_TRANSITION', message: 'Only ALLOCATED requests can be released.' }
      }

      const activeDel = store.deliveries.find((d) => d.deliveryId === req.activeDeliveryId) ?? null
      if (
        activeDel &&
        [DELIVERY_STATUS.ACCEPTED, DELIVERY_STATUS.IN_TRANSIT, DELIVERY_STATUS.DELIVERED].includes(activeDel.status)
      ) {
        return {
          ok: false,
          errorCode: 'ILLEGAL_TRANSITION',
          message: 'Cannot release reservation after a volunteer has accepted or delivered.',
        }
      }

      const nowIso = formatUtcTimestamp()
      setStore((prev) => ({
        ...prev,
        inventory: prev.inventory.map((inv) =>
          inv.inventoryId === req.allocatedInventoryId
            ? {
                ...inv,
                availableQty: inv.availableQty + req.allocatedQuantity,
                reservedQty: Math.max(0, inv.reservedQty - req.allocatedQuantity),
                updatedAt: nowIso,
              }
            : inv
        ),
        deliveries: prev.deliveries.map((d) =>
          activeDel && d.deliveryId === activeDel.deliveryId && d.status === DELIVERY_STATUS.PENDING_ACCEPTANCE
            ? { ...d, status: DELIVERY_STATUS.CANCELLED, updatedAt: nowIso }
            : d
        ),
        profiles: prev.profiles.map((p) =>
          activeDel && p.currentAssignmentId === activeDel.deliveryId
            ? { ...p, availability: VOLUNTEER_AVAILABILITY.AVAILABLE, currentAssignmentId: null, updatedAt: nowIso }
            : p
        ),
        requests: prev.requests.map((r) =>
          r.requestId === requestId
            ? {
                ...r,
                status: REQUEST_STATUS.CANCELLED,
                dispatchStatus: DISPATCH_STATUS.CANCELLED,
                updatedAt: nowIso,
              }
            : r
        ),
      }))

      showToast(
        'info',
        'Reservation released',
        `Returned ${req.allocatedQuantity} units to available stock and cancelled the request.`
      )
      return { ok: true }
    },
    [currentUser, store.requests, store.deliveries, showToast]
  )

  const acceptDelivery = useCallback(
    (deliveryId) => {
      if (!currentUser || currentUser.role !== ROLES.VOLUNTEER) {
        return { ok: false, errorCode: 'FORBIDDEN', message: 'Only the assigned volunteer can accept.' }
      }
      const del = store.deliveries.find((d) => d.deliveryId === deliveryId && d.volunteerId === currentUser.userId)
      if (!del) return { ok: false, errorCode: 'NOT_FOUND', message: 'Delivery offer not found.' }
      if (del.status === DELIVERY_STATUS.ACCEPTED) return { ok: true, delivery: del }
      if (del.status !== DELIVERY_STATUS.PENDING_ACCEPTANCE) {
        return { ok: false, errorCode: 'ILLEGAL_TRANSITION', message: `Cannot accept delivery in ${del.status} state.` }
      }

      if (new Date(del.expiresAt).getTime() <= Date.now()) {
        return {
          ok: false,
          errorCode: 'ASSIGNMENT_EXPIRED',
          message: 'The 15-minute acceptance window has expired.',
        }
      }

      const nowIso = formatUtcTimestamp()
      setStore((prev) => ({
        ...prev,
        deliveries: prev.deliveries.map((d) =>
          d.deliveryId === deliveryId ? { ...d, status: DELIVERY_STATUS.ACCEPTED, updatedAt: nowIso } : d
        ),
        profiles: prev.profiles.map((p) =>
          p.userId === currentUser.userId
            ? { ...p, availability: VOLUNTEER_AVAILABILITY.ASSIGNED, updatedAt: nowIso }
            : p
        ),
      }))

      showToast('success', 'Delivery offer accepted', 'You are now assigned to this delivery.')
      return { ok: true }
    },
    [currentUser, store.deliveries, showToast]
  )

  const declineDelivery = useCallback(
    (deliveryId) => {
      if (!currentUser || currentUser.role !== ROLES.VOLUNTEER) {
        return { ok: false, errorCode: 'FORBIDDEN', message: 'Only the assigned volunteer can decline.' }
      }
      const del = store.deliveries.find((d) => d.deliveryId === deliveryId && d.volunteerId === currentUser.userId)
      if (!del) return { ok: false, errorCode: 'NOT_FOUND', message: 'Delivery offer not found.' }
      if (del.status === DELIVERY_STATUS.DECLINED) return { ok: true }
      if (del.status !== DELIVERY_STATUS.PENDING_ACCEPTANCE) {
        return { ok: false, errorCode: 'ILLEGAL_TRANSITION', message: `Cannot decline from ${del.status}.` }
      }

      const nowIso = formatUtcTimestamp()
      let outcome = { assigned: false }

      setStore((prev) => {
        const draft = {
          ...prev,
          deliveries: prev.deliveries.map((d) =>
            d.deliveryId === deliveryId ? { ...d, status: DELIVERY_STATUS.DECLINED, updatedAt: nowIso } : d
          ),
          profiles: prev.profiles.map((p) =>
            p.userId === currentUser.userId && p.currentAssignmentId === deliveryId
              ? { ...p, availability: VOLUNTEER_AVAILABILITY.AVAILABLE, currentAssignmentId: null, updatedAt: nowIso }
              : p
          ),
          requests: [...prev.requests],
          inventory: [...prev.inventory],
        }
        outcome = attemptVolunteerAssignment(draft, del.requestId, nowIso)
        return draft
      })

      showToast(
        'info',
        'Offer declined (inventory untouched)',
        outcome.assigned
          ? 'System automatically offered the next attempt to another eligible volunteer.'
          : 'Case moved to NEEDS_COORDINATOR for coordinator review.'
      )
      return { ok: true }
    },
    [currentUser, store.deliveries, showToast]
  )

  const startDeliveryTransit = useCallback(
    (deliveryId) => {
      if (!currentUser || currentUser.role !== ROLES.VOLUNTEER) {
        return { ok: false, errorCode: 'FORBIDDEN', message: 'Only the assigned volunteer can mark in-transit.' }
      }
      const del = store.deliveries.find((d) => d.deliveryId === deliveryId && d.volunteerId === currentUser.userId)
      if (!del) return { ok: false, errorCode: 'NOT_FOUND', message: 'Delivery not found.' }
      if (del.status === DELIVERY_STATUS.IN_TRANSIT) return { ok: true }
      if (del.status !== DELIVERY_STATUS.ACCEPTED) {
        return { ok: false, errorCode: 'ILLEGAL_TRANSITION', message: 'Delivery must be ACCEPTED before IN_TRANSIT.' }
      }

      const nowIso = formatUtcTimestamp()
      setStore((prev) => ({
        ...prev,
        deliveries: prev.deliveries.map((d) =>
          d.deliveryId === deliveryId ? { ...d, status: DELIVERY_STATUS.IN_TRANSIT, updatedAt: nowIso } : d
        ),
      }))
      showToast('info', 'Marked In Transit', 'You can mark Delivered once hand-off completes.')
      return { ok: true }
    },
    [currentUser, store.deliveries, showToast]
  )

  const completeDelivery = useCallback(
    (deliveryId) => {
      if (!currentUser) return { ok: false, errorCode: 'UNAUTHENTICATED', message: 'Sign in first.' }
      const del = store.deliveries.find((d) => d.deliveryId === deliveryId)
      if (!del) return { ok: false, errorCode: 'NOT_FOUND', message: 'Delivery not found.' }

      const isAssignedVolunteer = currentUser.role === ROLES.VOLUNTEER && del.volunteerId === currentUser.userId
      const isOrgCoordinator =
        currentUser.role === ROLES.ORGANISATION &&
        currentUser.membershipRole === 'coordinator' &&
        del.organisationId === currentUser.organisationId

      if (!isAssignedVolunteer && !isOrgCoordinator) {
        return { ok: false, errorCode: 'FORBIDDEN', message: 'Not permitted to complete this delivery.' }
      }
      if (del.status === DELIVERY_STATUS.DELIVERED) return { ok: true }
      if (![DELIVERY_STATUS.ACCEPTED, DELIVERY_STATUS.IN_TRANSIT].includes(del.status)) {
        return {
          ok: false,
          errorCode: 'ILLEGAL_TRANSITION',
          message: 'Delivery must be ACCEPTED or IN_TRANSIT to mark DELIVERED.',
        }
      }

      const req = store.requests.find((r) => r.requestId === del.requestId)
      if (!req || req.status !== REQUEST_STATUS.ALLOCATED) {
        return { ok: false, errorCode: 'CONFLICT', message: 'Parent request is not in ALLOCATED state.' }
      }

      const nowIso = formatUtcTimestamp()
      setStore((prev) => ({
        ...prev,
        deliveries: prev.deliveries.map((d) =>
          d.deliveryId === deliveryId ? { ...d, status: DELIVERY_STATUS.DELIVERED, updatedAt: nowIso } : d
        ),
        profiles: prev.profiles.map((p) =>
          p.userId === del.volunteerId && p.currentAssignmentId === deliveryId
            ? { ...p, availability: VOLUNTEER_AVAILABILITY.AVAILABLE, currentAssignmentId: null, updatedAt: nowIso }
            : p
        ),
        inventory: prev.inventory.map((inv) =>
          inv.inventoryId === req.allocatedInventoryId
            ? {
                ...inv,
                reservedQty: Math.max(0, inv.reservedQty - req.allocatedQuantity),
                updatedAt: nowIso,
              }
            : inv
        ),
        requests: prev.requests.map((r) =>
          r.requestId === req.requestId
            ? {
                ...r,
                status: REQUEST_STATUS.FULFILLED,
                dispatchStatus: DISPATCH_STATUS.COMPLETED,
                updatedAt: nowIso,
              }
            : r
        ),
      }))

      showToast(
        'success',
        'Delivery completed!',
        `Request fulfilled and ${req.allocatedQuantity} reserved units finalized out of stock.`
      )
      return { ok: true }
    },
    [currentUser, store.deliveries, store.requests, showToast]
  )

  const simulateOfferExpiry = useCallback(
    (deliveryId) => {
      const del = store.deliveries.find((d) => d.deliveryId === deliveryId)
      if (!del || del.status !== DELIVERY_STATUS.PENDING_ACCEPTANCE) {
        return { ok: false, message: 'Only PENDING_ACCEPTANCE offers can expire.' }
      }

      const nowIso = formatUtcTimestamp()
      let outcome = { assigned: false }

      setStore((prev) => {
        const draft = {
          ...prev,
          deliveries: prev.deliveries.map((d) =>
            d.deliveryId === deliveryId
              ? { ...d, status: DELIVERY_STATUS.EXPIRED, expiresAt: nowIso, updatedAt: nowIso }
              : d
          ),
          profiles: prev.profiles.map((p) =>
            p.userId === del.volunteerId && p.currentAssignmentId === deliveryId
              ? { ...p, availability: VOLUNTEER_AVAILABILITY.AVAILABLE, currentAssignmentId: null, updatedAt: nowIso }
              : p
          ),
          requests: [...prev.requests],
          inventory: [...prev.inventory],
        }
        outcome = attemptVolunteerAssignment(draft, del.requestId, nowIso)
        return draft
      })

      showToast(
        'warning',
        'Simulated 15-min expiry worker run',
        outcome.assigned
          ? 'Expired offer closed and reassigned without changing inventory reservation.'
          : 'Expired offer closed. Case now requires coordinator intervention.'
      )
      return { ok: true }
    },
    [store.deliveries, showToast]
  )

  const value = useMemo(
    () => ({
      store,
      currentUser,
      toast,
      dismissToast,
      signInWithPersona,
      signInDemoForm,
      registerDemoAccount,
      signOut,
      resetDemoData,
      updateProfile,
      createRequest,
      cancelRequest,
      rematchRequest,
      createInventory,
      adjustInventory,
      dismissProposal,
      approveAllocation,
      coordinatorAssignVolunteer,
      releaseAllocation,
      acceptDelivery,
      declineDelivery,
      startDeliveryTransit,
      completeDelivery,
      simulateOfferExpiry,
    }),
    [
      store,
      currentUser,
      toast,
      dismissToast,
      signInWithPersona,
      signInDemoForm,
      registerDemoAccount,
      signOut,
      resetDemoData,
      updateProfile,
      createRequest,
      cancelRequest,
      rematchRequest,
      createInventory,
      adjustInventory,
      dismissProposal,
      approveAllocation,
      coordinatorAssignVolunteer,
      releaseAllocation,
      acceptDelivery,
      declineDelivery,
      startDeliveryTransit,
      completeDelivery,
      simulateOfferExpiry,
    ]
  )

  return <WarmSignalContext.Provider value={value}>{children}</WarmSignalContext.Provider>
}

export function useWarmSignal() {
  const ctx = useContext(WarmSignalContext)
  if (!ctx) {
    throw new Error('useWarmSignal must be used inside WarmSignalProvider')
  }
  return ctx
}
