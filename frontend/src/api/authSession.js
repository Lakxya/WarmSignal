const DEV_TOKEN_STORAGE_KEY = 'warmsignal.dev.authToken'

let memoryTokenFallback = null

function getSafeSessionStorage() {
  try {
    if (typeof window !== 'undefined' && window.sessionStorage) {
      return window.sessionStorage
    }
  } catch {
    return null
  }
  return null
}

export function getToken() {
  const storage = getSafeSessionStorage()
  if (storage) {
    try {
      const value = storage.getItem(DEV_TOKEN_STORAGE_KEY)
      return value && value.trim() ? value : null
    } catch {
      return memoryTokenFallback
    }
  }
  return memoryTokenFallback
}

export function setToken(token) {
  const normalized = typeof token === 'string' ? token.trim() : ''
  if (!normalized) {
    clearToken()
    return
  }

  memoryTokenFallback = normalized
  const storage = getSafeSessionStorage()
  if (storage) {
    try {
      storage.setItem(DEV_TOKEN_STORAGE_KEY, normalized)
    } catch {
      // Fall back silently to memoryTokenFallback when browser storage is restricted
    }
  }
}

export function clearToken() {
  memoryTokenFallback = null
  const storage = getSafeSessionStorage()
  if (storage) {
    try {
      storage.removeItem(DEV_TOKEN_STORAGE_KEY)
    } catch {
      // Ignore storage errors when clearing unavailable sessionStorage
    }
  }
}
