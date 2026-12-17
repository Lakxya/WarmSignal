import { clearToken, getToken } from './authSession'
import { getApiBaseUrl } from './config'

export class ApiError extends Error {
  constructor(status, errorCode, message) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.errorCode = errorCode
  }
}

function buildUrl(path) {
  const base = getApiBaseUrl()
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  return `${base}${normalizedPath}`
}

function getFallbackErrorCode(status) {
  if (status === 400) return 'VALIDATION_ERROR'
  if (status === 401) return 'UNAUTHENTICATED'
  if (status === 403) return 'FORBIDDEN'
  if (status === 404) return 'NOT_FOUND'
  if (status === 409) return 'CONFLICT'
  return 'HTTP_ERROR'
}

export async function apiRequest(path, options = {}) {
  const {
    method = 'GET',
    body,
    headers: customHeaders = {},
    auth = true,
    signal,
  } = options

  const headers = new Headers(customHeaders)
  if (!headers.has('Accept')) {
    headers.set('Accept', 'application/json')
  }

  if (auth) {
    const token = getToken()
    if (token && !headers.has('Authorization')) {
      headers.set('Authorization', `Bearer ${token}`)
    }
  }

  const fetchOptions = {
    method,
    headers,
    signal,
  }

  if (body !== undefined && body !== null) {
    const isFormData = typeof FormData !== 'undefined' && body instanceof FormData
    if (typeof body === 'string' || isFormData) {
      fetchOptions.body = body
    } else {
      if (!headers.has('Content-Type')) {
        headers.set('Content-Type', 'application/json')
      }
      fetchOptions.body = JSON.stringify(body)
    }
  }

  let response
  try {
    response = await fetch(buildUrl(path), fetchOptions)
  } catch (err) {
    if (err?.name === 'AbortError' || signal?.aborted) {
      throw err
    }
    throw new ApiError(
      0,
      'NETWORK_ERROR',
      'Unable to reach the WarmSignal API. Please check your connection and backend server.'
    )
  }

  if (response.status === 401) {
    clearToken()
  }

  let rawText = ''
  if (response.status !== 204 && typeof response.text === 'function') {
    rawText = await response.text()
  }

  let parsed = null
  let jsonParseFailed = false
  if (rawText) {
    try {
      parsed = JSON.parse(rawText)
    } catch {
      jsonParseFailed = true
    }
  }

  if (!response.ok) {
    const errorCode =
      parsed && typeof parsed.error === 'string' && parsed.error
        ? parsed.error
        : getFallbackErrorCode(response.status)
    const message =
      parsed && typeof parsed.message === 'string' && parsed.message
        ? parsed.message
        : `Request failed with status ${response.status}.`

    throw new ApiError(response.status, errorCode, message)
  }

  if (!rawText) {
    return null
  }

  if (jsonParseFailed) {
    throw new ApiError(
      response.status,
      'INVALID_RESPONSE',
      'Received malformed JSON response from the WarmSignal API.'
    )
  }

  return parsed
}
