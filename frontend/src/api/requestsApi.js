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

export function createRequest(payload, idempotencyKey, options = {}) {
  const headers = new Headers(options.headers)
  const normalizedKey = typeof idempotencyKey === 'string' ? idempotencyKey.trim() : ''
  if (normalizedKey) {
    headers.set('Idempotency-Key', normalizedKey)
  }
  return apiRequest('/requests', {
    ...options,
    method: 'POST',
    headers,
    body: payload,
  })
}

export function listMyRequests(query = {}, options = {}) {
  const qs = buildPaginationQuery(query)
  return apiRequest(`/requests/mine${qs}`, {
    ...options,
    method: 'GET',
  })
}

export function getRequest(requestId, options = {}) {
  return apiRequest(`/requests/${encodeURIComponent(requestId)}`, {
    ...options,
    method: 'GET',
  })
}

export function cancelRequest(requestId, options = {}) {
  return apiRequest(`/requests/${encodeURIComponent(requestId)}/cancel`, {
    ...options,
    method: 'POST',
  })
}

export function rematchRequest(requestId, options = {}) {
  return apiRequest(`/requests/${encodeURIComponent(requestId)}/match`, {
    ...options,
    method: 'POST',
  })
}

export function rejectProposal(requestId, options = {}) {
  return apiRequest(`/requests/${encodeURIComponent(requestId)}/proposal/reject`, {
    ...options,
    method: 'POST',
  })
}
