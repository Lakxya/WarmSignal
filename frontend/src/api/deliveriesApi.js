import { apiRequest } from './client'

function buildDispatchQuery({ dispatchStatus, limit, nextToken } = {}) {
  const params = new URLSearchParams()
  if (dispatchStatus !== undefined && dispatchStatus !== null && dispatchStatus !== '') {
    params.set('dispatchStatus', dispatchStatus)
  }
  if (limit !== undefined && limit !== null) {
    params.set('limit', String(limit))
  }
  if (nextToken !== undefined && nextToken !== null && nextToken !== '') {
    params.set('nextToken', nextToken)
  }
  const qs = params.toString()
  return qs ? `?${qs}` : ''
}

export function listOrganisationDispatch(query = {}, options = {}) {
  const qs = buildDispatchQuery(query)
  return apiRequest(`/organisations/me/dispatch${qs}`, {
    ...options,
    method: 'GET',
  })
}

export function listRequestAttempts(requestId, options = {}) {
  return apiRequest(`/requests/${encodeURIComponent(requestId)}/attempts`, {
    ...options,
    method: 'GET',
  })
}

export function listMyAssignments(query = {}, options = {}) {
  const qs = buildDispatchQuery({ limit: query.limit, nextToken: query.nextToken })
  return apiRequest(`/volunteers/me/assignments${qs}`, {
    ...options,
    method: 'GET',
  })
}

export function manualAssignVolunteer(requestId, payload, options = {}) {
  return apiRequest(`/requests/${encodeURIComponent(requestId)}/assignments`, {
    ...options,
    method: 'POST',
    body: payload,
  })
}

export function getDelivery(deliveryId, options = {}) {
  return apiRequest(`/deliveries/${encodeURIComponent(deliveryId)}`, {
    ...options,
    method: 'GET',
  })
}

export function acceptDelivery(deliveryId, options = {}) {
  return apiRequest(`/deliveries/${encodeURIComponent(deliveryId)}/accept`, {
    ...options,
    method: 'POST',
  })
}

export function declineDelivery(deliveryId, options = {}) {
  return apiRequest(`/deliveries/${encodeURIComponent(deliveryId)}/decline`, {
    ...options,
    method: 'POST',
  })
}

export function startDelivery(deliveryId, options = {}) {
  return apiRequest(`/deliveries/${encodeURIComponent(deliveryId)}/start`, {
    ...options,
    method: 'POST',
  })
}

export function completeDelivery(deliveryId, options = {}) {
  return apiRequest(`/deliveries/${encodeURIComponent(deliveryId)}/deliver`, {
    ...options,
    method: 'POST',
  })
}
