import { apiRequest } from './client'

export function getMyProfile(options = {}) {
  return apiRequest('/profiles/me', {
    ...options,
    method: 'GET',
  })
}

export function updateMyProfile(payload, options = {}) {
  return apiRequest('/profiles/me', {
    ...options,
    method: 'PUT',
    body: payload,
  })
}
