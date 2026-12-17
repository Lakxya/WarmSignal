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

export function listMyInventory(query = {}, options = {}) {
  const qs = buildPaginationQuery(query)
  return apiRequest(`/organisations/me/inventory${qs}`, {
    ...options,
    method: 'GET',
  })
}

export function createInventory(payload, options = {}) {
  return apiRequest('/inventory', {
    ...options,
    method: 'POST',
    body: payload,
  })
}

export function getInventory(inventoryId, options = {}) {
  return apiRequest(`/inventory/${encodeURIComponent(inventoryId)}`, {
    ...options,
    method: 'GET',
  })
}

export function adjustInventory(inventoryId, payload, options = {}) {
  return apiRequest(`/inventory/${encodeURIComponent(inventoryId)}`, {
    ...options,
    method: 'PATCH',
    body: payload,
  })
}
