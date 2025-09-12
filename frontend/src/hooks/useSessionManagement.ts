'use client'

import { useEffect, useCallback, useRef } from 'react'
import { useAuth } from '@/contexts/AuthContext'

interface UseSessionManagementOptions {
  /**
   * Interval in milliseconds to check session validity
   * Default: 5 minutes (300000ms)
   */
  checkInterval?: number
  
  /**
   * Whether to automatically validate session on user activity
   * Default: true
   */
  validateOnActivity?: boolean
  
  /**
   * Activity events to listen for
   * Default: ['mousedown', 'mousemove', 'keypress', 'scroll', 'touchstart']
   */
  activityEvents?: string[]
  
  /**
   * Debounce time for activity-based validation in milliseconds
   * Default: 30000ms (30 seconds)
   */
  activityDebounce?: number
}

/**
 * Hook for managing user session validation and automatic logout
 */
export function useSessionManagement(options: UseSessionManagementOptions = {}) {
  const {
    checkInterval = 5 * 60 * 1000, // 5 minutes
    validateOnActivity = true,
    activityEvents = ['mousedown', 'mousemove', 'keypress', 'scroll', 'touchstart'],
    activityDebounce = 30 * 1000, // 30 seconds
  } = options

  const { authState, validateSession } = useAuth()
  const lastActivityCheck = useRef<number>(0)
  const intervalRef = useRef<NodeJS.Timeout | null>(null)

  // Validate session with debouncing
  const debouncedValidateSession = useCallback(async () => {
    const now = Date.now()
    
    // Skip if we've checked recently
    if (now - lastActivityCheck.current < activityDebounce) {
      return
    }
    
    lastActivityCheck.current = now
    
    if (authState.isAuthenticated) {
      await validateSession()
    }
  }, [authState.isAuthenticated, validateSession, activityDebounce])

  // Handle user activity
  const handleActivity = useCallback(() => {
    if (validateOnActivity) {
      debouncedValidateSession()
    }
  }, [validateOnActivity, debouncedValidateSession])

  // Set up periodic session validation
  useEffect(() => {
    if (!authState.isAuthenticated) {
      return
    }

    // Clear existing interval
    if (intervalRef.current) {
      clearInterval(intervalRef.current)
    }

    // Set up new interval
    intervalRef.current = setInterval(async () => {
      if (authState.isAuthenticated) {
        await validateSession()
      }
    }, checkInterval)

    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current)
      }
    }
  }, [authState.isAuthenticated, validateSession, checkInterval])

  // Set up activity listeners
  useEffect(() => {
    if (!validateOnActivity || !authState.isAuthenticated) {
      return
    }

    // Add event listeners
    activityEvents.forEach(event => {
      document.addEventListener(event, handleActivity, { passive: true })
    })

    return () => {
      // Remove event listeners
      activityEvents.forEach(event => {
        document.removeEventListener(event, handleActivity)
      })
    }
  }, [validateOnActivity, authState.isAuthenticated, activityEvents, handleActivity])

  // Manual session validation
  const checkSession = useCallback(async () => {
    if (authState.isAuthenticated) {
      return await validateSession()
    }
    return false
  }, [authState.isAuthenticated, validateSession])

  return {
    checkSession,
    isAuthenticated: authState.isAuthenticated,
    isLoading: authState.isLoading,
  }
}

/**
 * Hook for session timeout warning
 */
export function useSessionTimeout(warningMinutes: number = 5) {
  const { authState } = useAuth()
  
  // This would need to be implemented with server-side session expiry information
  // For now, we'll return a placeholder
  return {
    showWarning: false,
    timeRemaining: 0,
    extendSession: async () => {
      // Placeholder for session extension
    },
  }
}