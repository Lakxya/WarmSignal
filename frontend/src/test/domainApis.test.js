import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../api/client', () => ({
  apiRequest: vi.fn(),
}))

import { apiRequest } from '../api/client'
import { getMyProfile, updateMyProfile } from '../api/profilesApi'
import {
  cancelRequest,
  createRequest,
  getRequest,
  listMyRequests,
  rejectProposal,
  rematchRequest,
} from '../api/requestsApi'
import {
  adjustInventory,
  createInventory,
  getInventory,
  listMyInventory,
} from '../api/inventoryApi'
import {
  approveAllocation,
  listMyProposals,
  releaseAllocation,
} from '../api/allocationsApi'
import {
  acceptDelivery,
  completeDelivery,
  declineDelivery,
  getDelivery,
  listMyAssignments,
  listOrganisationDispatch,
  listRequestAttempts,
  manualAssignVolunteer,
  startDelivery,
} from '../api/deliveriesApi'

describe('Phase 2 Domain API Modules', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('profilesApi', () => {
    it('calls GET /profiles/me and PUT /profiles/me', async () => {
      const profile = { userId: 'req-1', role: 'REQUESTER', displayName: 'Asha' }
      apiRequest.mockResolvedValueOnce(profile).mockResolvedValueOnce({ ...profile, region: 'BHOPAL' })

      const me = await getMyProfile()
      expect(me).toEqual(profile)
      expect(apiRequest).toHaveBeenNthCalledWith(1, '/profiles/me', { method: 'GET' })

      const updated = await updateMyProfile({ displayName: 'Asha', region: 'BHOPAL' })
      expect(updated).toEqual({ ...profile, region: 'BHOPAL' })
      expect(apiRequest).toHaveBeenNthCalledWith(2, '/profiles/me', {
        method: 'PUT',
        body: { displayName: 'Asha', region: 'BHOPAL' },
      })
    })
  })

  describe('requestsApi', () => {
    it('creates requests with optional Idempotency-Key, replaces conflicting header casing, and lists paginated requests', async () => {
      const reqObj = { requestId: 'uuid-1', status: 'OPEN', matchStatus: 'PENDING' }
      const page = { items: [reqObj], nextToken: 'abc' }
      apiRequest
        .mockResolvedValueOnce(reqObj)
        .mockResolvedValueOnce(reqObj)
        .mockResolvedValueOnce(page)

      const createdWithKey = await createRequest(
        { region: 'BHOPAL', itemType: 'BLANKETS', quantity: 20 },
        'uuid-1',
        { headers: { 'idempotency-key': 'old-key', 'X-Trace-Id': 'trace-req' } }
      )
      expect(createdWithKey).toEqual(reqObj)
      const firstCallOptions = apiRequest.mock.calls[0][1]
      expect(apiRequest.mock.calls[0][0]).toBe('/requests')
      expect(firstCallOptions.method).toBe('POST')
      expect(firstCallOptions.headers).toBeInstanceOf(Headers)
      expect(firstCallOptions.headers.get('Idempotency-Key')).toBe('uuid-1')
      expect(firstCallOptions.headers.get('X-Trace-Id')).toBe('trace-req')
      expect(
        Array.from(firstCallOptions.headers.keys()).filter((k) => k === 'idempotency-key')
      ).toHaveLength(1)
      expect(firstCallOptions.body).toEqual({ region: 'BHOPAL', itemType: 'BLANKETS', quantity: 20 })

      const createdWithoutKey = await createRequest(
        { region: 'BHOPAL', itemType: 'BLANKETS', quantity: 10 },
        undefined,
        { headers: { 'X-Trace-Id': 'trace-no-key' } }
      )
      expect(createdWithoutKey).toEqual(reqObj)
      const secondCallOptions = apiRequest.mock.calls[1][1]
      expect(secondCallOptions.headers).toBeInstanceOf(Headers)
      expect(secondCallOptions.headers.get('Idempotency-Key')).toBeNull()
      expect(secondCallOptions.headers.get('X-Trace-Id')).toBe('trace-no-key')

      const listRes = await listMyRequests({ limit: 10, nextToken: 'tok-1' })
      expect(listRes).toEqual(page)
      expect(apiRequest).toHaveBeenNthCalledWith(3, '/requests/mine?limit=10&nextToken=tok-1', {
        method: 'GET',
      })
    })

    it('encodes requestId safely for get, cancel, match, and proposal/reject', async () => {
      apiRequest.mockResolvedValue({ requestId: 'req/1' })

      await getRequest('req/1')
      await cancelRequest('req/1')
      await rematchRequest('req/1')
      await rejectProposal('req/1')

      expect(apiRequest).toHaveBeenNthCalledWith(1, '/requests/req%2F1', { method: 'GET' })
      expect(apiRequest).toHaveBeenNthCalledWith(2, '/requests/req%2F1/cancel', { method: 'POST' })
      expect(apiRequest).toHaveBeenNthCalledWith(3, '/requests/req%2F1/match', { method: 'POST' })
      expect(apiRequest).toHaveBeenNthCalledWith(4, '/requests/req%2F1/proposal/reject', {
        method: 'POST',
      })
    })
  })

  describe('inventoryApi', () => {
    it('supports list, create, get, and PATCH adjust operations', async () => {
      const inv = { inventoryId: 'inv-1', availableQty: 50, reservedQty: 0 }
      const page = { items: [inv], nextToken: null }
      apiRequest
        .mockResolvedValueOnce(page)
        .mockResolvedValueOnce(inv)
        .mockResolvedValueOnce(inv)
        .mockResolvedValueOnce({ ...inv, availableQty: 60 })

      expect(await listMyInventory()).toEqual(page)
      expect(await createInventory({ region: 'BHOPAL', itemType: 'BLANKETS', availableQty: 50 })).toEqual(inv)
      expect(await getInventory('inv/1')).toEqual(inv)
      expect(await adjustInventory('inv/1', { availableQtyDelta: 10 })).toEqual({
        ...inv,
        availableQty: 60,
      })

      expect(apiRequest).toHaveBeenNthCalledWith(1, '/organisations/me/inventory', { method: 'GET' })
      expect(apiRequest).toHaveBeenNthCalledWith(2, '/inventory', {
        method: 'POST',
        body: { region: 'BHOPAL', itemType: 'BLANKETS', availableQty: 50 },
      })
      expect(apiRequest).toHaveBeenNthCalledWith(3, '/inventory/inv%2F1', { method: 'GET' })
      expect(apiRequest).toHaveBeenNthCalledWith(4, '/inventory/inv%2F1', {
        method: 'PATCH',
        body: { availableQtyDelta: 10 },
      })
    })
  })

  describe('allocationsApi', () => {
    it('rejects missing or blank Idempotency-Key without calling apiRequest', async () => {
      await expect(approveAllocation('req-1')).rejects.toThrow(/Idempotency-Key/i)
      await expect(approveAllocation('req-1', '   ')).rejects.toThrow(/Idempotency-Key/i)
      expect(apiRequest).not.toHaveBeenCalled()
    })

    it('lists proposals, approves with Idempotency-Key replacing conflicting header casing and preserving custom headers, and releases', async () => {
      const proposals = { items: [{ requestId: 'req-1' }], nextToken: null }
      const allocationResult = {
        request: { requestId: 'req-1', status: 'ALLOCATED', dispatchStatus: 'ASSIGNING' },
        assignment: { deliveryId: 'del-1', status: 'PENDING_ACCEPTANCE', attemptNumber: 1 },
      }
      const released = { requestId: 'req-1', status: 'CANCELLED', dispatchStatus: 'CANCELLED' }

      apiRequest
        .mockResolvedValueOnce(proposals)
        .mockResolvedValueOnce(allocationResult)
        .mockResolvedValueOnce(released)

      expect(await listMyProposals({ limit: 5 })).toEqual(proposals)
      expect(
        await approveAllocation('req-1', 'idem-uuid-1', {
          headers: { 'idempotency-key': 'stale-key', 'X-Custom-Header': 'keep-me' },
        })
      ).toEqual(allocationResult)
      expect(await releaseAllocation('req/1')).toEqual(released)

      expect(apiRequest).toHaveBeenNthCalledWith(1, '/organisations/me/proposals?limit=5', {
        method: 'GET',
      })

      const approveCall = apiRequest.mock.calls[1]
      expect(approveCall[0]).toBe('/requests/req-1/allocation')
      expect(approveCall[1].method).toBe('POST')
      expect(approveCall[1].headers).toBeInstanceOf(Headers)
      expect(approveCall[1].headers.get('Idempotency-Key')).toBe('idem-uuid-1')
      expect(approveCall[1].headers.get('X-Custom-Header')).toBe('keep-me')
      expect(
        Array.from(approveCall[1].headers.keys()).filter((k) => k === 'idempotency-key')
      ).toHaveLength(1)

      expect(apiRequest).toHaveBeenNthCalledWith(3, '/requests/req%2F1/allocation/release', {
        method: 'POST',
      })
    })
  })

  describe('deliveriesApi', () => {
    it('supports dispatch, attempts, volunteer assignments, and manual assignment', async () => {
      const dispatchPage = { items: [{ requestId: 'req-1' }], nextToken: 'n1' }
      const attempts = { items: [{ deliveryId: 'del-1', attemptNumber: 1 }] }
      const volunteerPage = { items: [{ deliveryId: 'del-1' }], nextToken: null }
      const assigned = { deliveryId: 'del-2', attemptNumber: 2 }

      apiRequest
        .mockResolvedValueOnce(dispatchPage)
        .mockResolvedValueOnce(attempts)
        .mockResolvedValueOnce(volunteerPage)
        .mockResolvedValueOnce(assigned)

      expect(
        await listOrganisationDispatch({
          dispatchStatus: 'NEEDS_COORDINATOR',
          limit: 20,
          nextToken: 'tok',
        })
      ).toEqual(dispatchPage)
      expect(await listRequestAttempts('req/1')).toEqual(attempts)
      expect(await listMyAssignments({ limit: 15 })).toEqual(volunteerPage)
      expect(await manualAssignVolunteer('req/1', { volunteerId: 'vol-2' })).toEqual(assigned)

      expect(apiRequest).toHaveBeenNthCalledWith(
        1,
        '/organisations/me/dispatch?dispatchStatus=NEEDS_COORDINATOR&limit=20&nextToken=tok',
        { method: 'GET' }
      )
      expect(apiRequest).toHaveBeenNthCalledWith(2, '/requests/req%2F1/attempts', { method: 'GET' })
      expect(apiRequest).toHaveBeenNthCalledWith(3, '/volunteers/me/assignments?limit=15', {
        method: 'GET',
      })
      expect(apiRequest).toHaveBeenNthCalledWith(4, '/requests/req%2F1/assignments', {
        method: 'POST',
        body: { volunteerId: 'vol-2' },
      })
    })

    it('supports get, accept, decline, start, and deliver preserving response wrappers', async () => {
      const del = { deliveryId: 'del/1', status: 'ACCEPTED' }
      const declineRes = {
        delivery: { deliveryId: 'del/1', status: 'DECLINED' },
        requestId: 'req-1',
        dispatchStatus: 'ASSIGNING',
        attemptCount: 2,
        assignmentBlockReason: null,
        nextAssignment: { deliveryId: 'del-2', attemptNumber: 2 },
      }
      const deliverRes = {
        delivery: { deliveryId: 'del/1', status: 'DELIVERED' },
        requestStatus: 'FULFILLED',
        dispatchStatus: 'COMPLETED',
      }

      apiRequest
        .mockResolvedValueOnce(del)
        .mockResolvedValueOnce(del)
        .mockResolvedValueOnce(declineRes)
        .mockResolvedValueOnce({ ...del, status: 'IN_TRANSIT' })
        .mockResolvedValueOnce(deliverRes)

      expect(await getDelivery('del/1')).toEqual(del)
      expect(await acceptDelivery('del/1')).toEqual(del)
      expect(await declineDelivery('del/1')).toEqual(declineRes)
      expect(await startDelivery('del/1')).toEqual({ ...del, status: 'IN_TRANSIT' })
      expect(await completeDelivery('del/1')).toEqual(deliverRes)

      expect(apiRequest).toHaveBeenNthCalledWith(1, '/deliveries/del%2F1', { method: 'GET' })
      expect(apiRequest).toHaveBeenNthCalledWith(2, '/deliveries/del%2F1/accept', { method: 'POST' })
      expect(apiRequest).toHaveBeenNthCalledWith(3, '/deliveries/del%2F1/decline', { method: 'POST' })
      expect(apiRequest).toHaveBeenNthCalledWith(4, '/deliveries/del%2F1/start', { method: 'POST' })
      expect(apiRequest).toHaveBeenNthCalledWith(5, '/deliveries/del%2F1/deliver', { method: 'POST' })
    })
  })
})
