import { apiRequest } from './client'

export function checkHealth(options = {}) {
  return apiRequest('/health', {
    ...options,
    method: 'GET',
    auth: false,
  })
}
