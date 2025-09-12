/**
 * Tests for useSessionManagement hook.
 */
import { renderHook, act, waitFor } from '@testing-library/react'
import { vi, describe, it, expect, beforeEach, afterEach } from 'vitest'
import useSessionManagement from '../useSessionManagement'

// Mock the auth API
vi.mock('../../services/auth', () => ({
  authApi: {
    getSessionData: vi.fn(),
    isAuthenticated: vi.fn(),
    logout: vi.fn(),
  }
}))

// Mock localStorage
const mockLocalStorage = {
  getItem: vi.fn(),
  setItem: vi.fn(),
  removeItem: vi.fn(),
}
Object.defineProperty(window, 'localStorage', {
  value: mockLocalStorage,
})

// Mock window.location
const mockLocation = {
  href: 'http://localhost:3000/',
  pathname: '/',
  search: '',
  hash: '',
  reload: vi.fn(),
}
Object.defineProperty(window, 'location', {
  value: mockLocation,
  writable: true,
})

describe('useSessionManagement', () => {
  const { authApi } = require('../../services/auth')

  beforeEach(() => {
    vi.clearAllMocks()
    vi.useFakeTimers()
    mockLocalStorage.getItem.mockReturnValue(null)
    authApi.getSessionData.mockReturnValue(null)
    authApi.isAuthenticated.mockReturnValue(false)
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('initializes with no session', () => {
    const { result } = renderHook(() => useSessionManagement())

    expect(result.current.isAuthenticated).toBe(false)
    expect(result.current.sessionData).toBeNull()
    expect(result.current.isSessionExpired).toBe(false)
    expect(result.current.timeUntilExpiry).toBeNull()
  })

  it('loads existing session on mount', () => {
    const sessionData = {
      user_id: 'user123',
      email: 'test@example.com',
      tenant_id: 'default',
      is_verified: true,
      session_id: 'session123',
      expires_at: new Date(Date.now() + 3600000).toISOString() // 1 hour from now
    }

    authApi.getSessionData.mockReturnValue(sessionData)
    authApi.isAuthenticated.mockReturnValue(true)

    const { result } = renderHook(() => useSessionManagement())

    expect(result.current.isAuthenticated).toBe(true)
    expect(result.current.sessionData).toEqual(sessionData)
    expect(result.current.isSessionExpired).toBe(false)
  })

  it('detects expired session', () => {
    const expiredSessionData = {
      user_id: 'user123',
      email: 'test@example.com',
      tenant_id: 'default',
      is_verified: true,
      session_id: 'session123',
      expires_at: new Date(Date.now() - 3600000).toISOString() // 1 hour ago
    }

    authApi.getSessionData.mockReturnValue(expiredSessionData)
    authApi.isAuthenticated.mockReturnValue(false)

    const { result } = renderHook(() => useSessionManagement())

    expect(result.current.isAuthenticated).toBe(false)
    expect(result.current.isSessionExpired).toBe(true)
  })

  it('calculates time until expiry correctly', () => {
    const expiryTime = Date.now() + 1800000 // 30 minutes from now
    const sessionData = {
      user_id: 'user123',
      email: 'test@example.com',
      tenant_id: 'default',
      is_verified: true,
      session_id: 'session123',
      expires_at: new Date(expiryTime).toISOString()
    }

    authApi.getSessionData.mockReturnValue(sessionData)
    authApi.isAuthenticated.mockReturnValue(true)

    const { result } = renderHook(() => useSessionManagement())

    expect(result.current.timeUntilExpiry).toBeCloseTo(1800000, -3) // Within 1 second
  })

  it('refreshes session data periodically', async () => {
    const initialSessionData = {
      user_id: 'user123',
      email: 'test@example.com',
      tenant_id: 'default',
      is_verified: true,
      session_id: 'session123',
      expires_at: new Date(Date.now() + 3600000).toISOString()
    }

    authApi.getSessionData.mockReturnValue(initialSessionData)
    authApi.isAuthenticated.mockReturnValue(true)

    const { result } = renderHook(() => useSessionManagement())

    expect(result.current.isAuthenticated).toBe(true)

    // Simulate session becoming invalid
    authApi.getSessionData.mockReturnValue(null)
    authApi.isAuthenticated.mockReturnValue(false)

    // Fast-forward time to trigger refresh
    act(() => {
      vi.advanceTimersByTime(60000) // 1 minute
    })

    await waitFor(() => {
      expect(result.current.isAuthenticated).toBe(false)
    })
  })

  it('handles session refresh', async () => {
    const sessionData = {
      user_id: 'user123',
      email: 'test@example.com',
      tenant_id: 'default',
      is_verified: true,
      session_id: 'session123',
      expires_at: new Date(Date.now() + 3600000).toISOString()
    }

    authApi.getSessionData.mockReturnValue(sessionData)
    authApi.isAuthenticated.mockReturnValue(true)

    const { result } = renderHook(() => useSessionManagement())

    // Manually trigger refresh
    await act(async () => {
      await result.current.refreshSession()
    })

    expect(authApi.getSessionData).toHaveBeenCalled()
  })

  it('handles logout', async () => {
    const sessionData = {
      user_id: 'user123',
      email: 'test@example.com',
      tenant_id: 'default',
      is_verified: true,
      session_id: 'session123',
      expires_at: new Date(Date.now() + 3600000).toISOString()
    }

    authApi.getSessionData.mockReturnValue(sessionData)
    authApi.isAuthenticated.mockReturnValue(true)
    authApi.logout.mockResolvedValue(undefined)

    const { result } = renderHook(() => useSessionManagement())

    expect(result.current.isAuthenticated).toBe(true)

    // Logout
    await act(async () => {
      await result.current.logout()
    })

    expect(authApi.logout).toHaveBeenCalled()
    
    // Mock the state after logout
    authApi.getSessionData.mockReturnValue(null)
    authApi.isAuthenticated.mockReturnValue(false)

    await waitFor(() => {
      expect(result.current.isAuthenticated).toBe(false)
      expect(result.current.sessionData).toBeNull()
    })
  })

  it('provides session warning when close to expiry', () => {
    const expiryTime = Date.now() + 300000 // 5 minutes from now
    const sessionData = {
      user_id: 'user123',
      email: 'test@example.com',
      tenant_id: 'default',
      is_verified: true,
      session_id: 'session123',
      expires_at: new Date(expiryTime).toISOString()
    }

    authApi.getSessionData.mockReturnValue(sessionData)
    authApi.isAuthenticated.mockReturnValue(true)

    const { result } = renderHook(() => useSessionManagement({
      warningThreshold: 600000 // 10 minutes
    }))

    expect(result.current.showExpiryWarning).toBe(true)
  })

  it('does not show warning when session has plenty of time', () => {
    const expiryTime = Date.now() + 1800000 // 30 minutes from now
    const sessionData = {
      user_id: 'user123',
      email: 'test@example.com',
      tenant_id: 'default',
      is_verified: true,
      session_id: 'session123',
      expires_at: new Date(expiryTime).toISOString()
    }

    authApi.getSessionData.mockReturnValue(sessionData)
    authApi.isAuthenticated.mockReturnValue(true)

    const { result } = renderHook(() => useSessionManagement({
      warningThreshold: 600000 // 10 minutes
    }))

    expect(result.current.showExpiryWarning).toBe(false)
  })

  it('handles session extension', async () => {
    const sessionData = {
      user_id: 'user123',
      email: 'test@example.com',
      tenant_id: 'default',
      is_verified: true,
      session_id: 'session123',
      expires_at: new Date(Date.now() + 300000).toISOString() // 5 minutes
    }

    authApi.getSessionData.mockReturnValue(sessionData)
    authApi.isAuthenticated.mockReturnValue(true)

    const { result } = renderHook(() => useSessionManagement())

    // Mock extended session
    const extendedSessionData = {
      ...sessionData,
      expires_at: new Date(Date.now() + 3600000).toISOString() // 1 hour
    }

    // Simulate session extension (this would typically be done via an API call)
    await act(async () => {
      authApi.getSessionData.mockReturnValue(extendedSessionData)
      await result.current.refreshSession()
    })

    expect(result.current.timeUntilExpiry).toBeGreaterThan(3000000) // More than 50 minutes
  })

  it('cleans up timers on unmount', () => {
    const { unmount } = renderHook(() => useSessionManagement())

    const clearIntervalSpy = vi.spyOn(global, 'clearInterval')

    unmount()

    expect(clearIntervalSpy).toHaveBeenCalled()
  })

  it('handles invalid session data gracefully', () => {
    // Mock invalid session data
    authApi.getSessionData.mockReturnValue({
      invalid: 'data'
    })
    authApi.isAuthenticated.mockReturnValue(false)

    const { result } = renderHook(() => useSessionManagement())

    expect(result.current.isAuthenticated).toBe(false)
    expect(result.current.sessionData).toBeNull()
  })

  it('handles network errors during refresh', async () => {
    const sessionData = {
      user_id: 'user123',
      email: 'test@example.com',
      tenant_id: 'default',
      is_verified: true,
      session_id: 'session123',
      expires_at: new Date(Date.now() + 3600000).toISOString()
    }

    authApi.getSessionData.mockReturnValue(sessionData)
    authApi.isAuthenticated.mockReturnValue(true)

    const { result } = renderHook(() => useSessionManagement())

    // Mock network error during refresh
    authApi.getSessionData.mockImplementationOnce(() => {
      throw new Error('Network error')
    })

    // Should handle error gracefully
    await act(async () => {
      await result.current.refreshSession()
    })

    // Should maintain previous state on error
    expect(result.current.isAuthenticated).toBe(true)
  })
})