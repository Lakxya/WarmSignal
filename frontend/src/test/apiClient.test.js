import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearToken, getToken, setToken } from '../api/authSession'
import { ApiError, apiRequest } from '../api/client'
import { API_BASE_URL } from '../api/config'
import { checkHealth } from '../api/healthApi'

function mockJsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: vi.fn().mockResolvedValue(body === null || body === undefined ? '' : JSON.stringify(body)),
  }
}

describe('Phase 1 API Foundation', () => {
  beforeEach(() => {
    clearToken()
    vi.restoreAllMocks()
  })

  afterEach(() => {
    clearToken()
    vi.unstubAllGlobals()
  })

  it('uses http://127.0.0.1:8000 as the default base URL', () => {
    expect(API_BASE_URL).toBe('http://127.0.0.1:8000')
  })

  it('handles successful JSON responses and serializes JSON request bodies', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      mockJsonResponse(201, { requestId: 'req-123', status: 'OPEN' })
    )
    vi.stubGlobal('fetch', fetchMock)

    setToken('dev:req-1:Requester')
    const data = await apiRequest('/requests', {
      method: 'POST',
      headers: { 'Idempotency-Key': '11111111-1111-4111-8111-111111111111' },
      body: { region: 'BHOPAL', itemType: 'BLANKETS', quantity: 20 },
    })

    expect(data).toEqual({ requestId: 'req-123', status: 'OPEN' })
    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, options] = fetchMock.mock.calls[0]
    expect(url).toBe('http://127.0.0.1:8000/requests')
    expect(options.method).toBe('POST')
    expect(options.headers.get('Authorization')).toBe('Bearer dev:req-1:Requester')
    expect(options.headers.get('Content-Type')).toBe('application/json')
    expect(options.headers.get('Idempotency-Key')).toBe('11111111-1111-4111-8111-111111111111')
    expect(options.body).toBe(
      JSON.stringify({ region: 'BHOPAL', itemType: 'BLANKETS', quantity: 20 })
    )
  })

  it('omits Authorization header when no token exists or when calling checkHealth()', async () => {
    const fetchMock = vi.fn().mockResolvedValue(mockJsonResponse(200, { status: 'ok' }))
    vi.stubGlobal('fetch', fetchMock)

    // Case 1: no token stored
    const res1 = await apiRequest('/public-check')
    expect(res1).toEqual({ status: 'ok' })
    expect(fetchMock.mock.calls[0][1].headers.get('Authorization')).toBeNull()

    // Case 2: token exists, but checkHealth() must not send Authorization
    setToken('dev:org-1:Organisation')
    const res2 = await checkHealth()
    expect(res2).toEqual({ status: 'ok' })
    expect(fetchMock.mock.calls[1][0]).toBe('http://127.0.0.1:8000/health')
    expect(fetchMock.mock.calls[1][1].headers.get('Authorization')).toBeNull()
  })

  it('parses backend validation errors into ApiError', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      mockJsonResponse(400, {
        error: 'VALIDATION_ERROR',
        message: 'quantity must be between 1 and 100.',
      })
    )
    vi.stubGlobal('fetch', fetchMock)

    setToken('dev:req-1:Requester')

    let caught = null
    try {
      await apiRequest('/requests', {
        method: 'POST',
        body: { region: 'BHOPAL', itemType: 'BLANKETS', quantity: 150 },
      })
    } catch (err) {
      caught = err
    }

    expect(caught).toBeInstanceOf(ApiError)
    expect(caught.status).toBe(400)
    expect(caught.errorCode).toBe('VALIDATION_ERROR')
    expect(caught.message).toBe('quantity must be between 1 and 100.')
    expect(getToken()).toBe('dev:req-1:Requester')
  })

  it('clears the dev session token on HTTP 401 responses', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      mockJsonResponse(401, {
        error: 'UNAUTHENTICATED',
        message: 'Authentication token has expired.',
      })
    )
    vi.stubGlobal('fetch', fetchMock)

    setToken('dev:req-1:Requester:expired')
    expect(getToken()).toBe('dev:req-1:Requester:expired')

    await expect(apiRequest('/profiles/me')).rejects.toMatchObject({
      name: 'ApiError',
      status: 401,
      errorCode: 'UNAUTHENTICATED',
      message: 'Authentication token has expired.',
    })
    expect(getToken()).toBeNull()
  })

  it('throws a clear ApiError on network failures', async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'))
    vi.stubGlobal('fetch', fetchMock)

    await expect(checkHealth()).rejects.toMatchObject({
      name: 'ApiError',
      status: 0,
      errorCode: 'NETWORK_ERROR',
    })
  })

  it('handles 204 and empty success responses safely', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, status: 204, text: vi.fn() })
      .mockResolvedValueOnce(mockJsonResponse(200, null))
    vi.stubGlobal('fetch', fetchMock)

    const res204 = await apiRequest('/empty-204', { method: 'POST' })
    const res200 = await apiRequest('/empty-200')

    expect(res204).toBeNull()
    expect(res200).toBeNull()
  })

  it('degrades gracefully when sessionStorage is unavailable', () => {
    const spy = vi.spyOn(window, 'sessionStorage', 'get').mockImplementation(() => {
      throw new DOMException('Storage disabled', 'SecurityError')
    })

    expect(() => setToken('dev:vol-1:Volunteer')).not.toThrow()
    expect(getToken()).toBe('dev:vol-1:Volunteer')
    expect(() => clearToken()).not.toThrow()
    expect(getToken()).toBeNull()

    spy.mockRestore()
  })

  it('preserves AbortError cancellation instead of converting to NETWORK_ERROR', async () => {
    const controller = new AbortController()
    const abortErr = new DOMException('The operation was aborted.', 'AbortError')
    const fetchMock = vi.fn().mockRejectedValue(abortErr)
    vi.stubGlobal('fetch', fetchMock)

    controller.abort()

    let caught = null
    try {
      await apiRequest('/requests/mine', { signal: controller.signal })
    } catch (err) {
      caught = err
    }

    expect(caught).toBe(abortErr)
    expect(caught).not.toBeInstanceOf(ApiError)
    expect(caught.name).toBe('AbortError')
  })

  it('supports string request bodies without double-encoding', async () => {
    const fetchMock = vi.fn().mockResolvedValue(mockJsonResponse(200, { ok: true }))
    vi.stubGlobal('fetch', fetchMock)

    const rawBody = JSON.stringify({ region: 'BHOPAL' })
    await apiRequest('/profiles/me', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: rawBody,
    })

    expect(fetchMock.mock.calls[0][1].body).toBe(rawBody)
  })

  it('handles environments where FormData is unavailable', async () => {
    const fetchMock = vi.fn().mockResolvedValue(mockJsonResponse(200, { ok: true }))
    vi.stubGlobal('fetch', fetchMock)
    vi.stubGlobal('FormData', undefined)

    const result = await apiRequest('/profiles/me', {
      method: 'PUT',
      body: { displayName: 'Winter Aid' },
    })

    expect(result).toEqual({ ok: true })
    expect(fetchMock.mock.calls[0][1].body).toBe(JSON.stringify({ displayName: 'Winter Aid' }))
  })

  it('uses a safe fallback message for malformed JSON error responses', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 502,
      text: vi.fn().mockResolvedValue('<html>Bad Gateway internal trace</html>'),
    })
    vi.stubGlobal('fetch', fetchMock)

    let caught = null
    try {
      await apiRequest('/requests/mine')
    } catch (err) {
      caught = err
    }

    expect(caught).toBeInstanceOf(ApiError)
    expect(caught.status).toBe(502)
    expect(caught.errorCode).toBe('HTTP_ERROR')
    expect(caught.message).toBe('Request failed with status 502.')
    expect(caught.message).not.toContain('Bad Gateway internal trace')
  })
})
