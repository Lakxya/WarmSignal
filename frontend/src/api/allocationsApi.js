import { apiRequest } from './client'

function buildPaginationQuery({ limit, nextToken } = {}) {
  const params = new URLSearchParams()
  if (limit !== undefined && limit !== null) {
    params.set('limit', String(limit))
  }
  if (nextToken !== undefined && nextToken !== null && nextToken !== '') {
    params.set('nextToken', nextToken)
  }
  const qs = params.toString()
  return qs ? `?${qs}` : ''
}

export function listMyProposals(query = {}, options = {}) {
  const qs = buildPaginationQuery(query)
  return apiRequest(`/organisations/me/proposals${qs}`, {
    ...options,
    method: 'GET',
  })
}

export async function approveAllocation(requestId, idempotencyKey, options = {}) {
  const normalizedKey = typeof idempotencyKey === 'string' ? idempotencyKey.trim() : ''
  if (!normalizedKey) {
    throw new Error('Idempotency-Key is required to approve allocation.')
  }

  const headers = new Headers(options.headers)
  headers.set('Idempotency-Key', normalizedKey)

  return apiRequest(`/requests/${encodeURIComponent(requestId)}/allocation`, {
    ...options,
    method: 'POST',
    headers,
  })
}

export function releaseAllocation(requestId, options = {}) {
  return apiRequest(`/requests/${encodeURIComponent(requestId)}/allocation/release`, {
    ...options,
    method: 'POST',
  })
}
