'use client'

import React, { createContext, useContext, useReducer, useEffect, ReactNode } from 'react'
import { authApi, AuthApiError } from '@/services/auth'
import type { AuthState, AuthContextType, AuthAction, LoginCredentials, SignupData, EmailVerificationData, User } from '@/types/auth'

// Initial auth state
const initialAuthState: AuthState = {
  isAuthenticated: false,
  isLoading: true, // Start with loading true to check existing session
  user: null,
  sessionId: null,
  error: null,
}

// Auth reducer
function authReducer(state: AuthState, action: AuthAction): AuthState {
  switch (action.type) {
    case 'AUTH_START':
      return {
        ...state,
        isLoading: true,
        error: null,
      }
    
    case 'AUTH_SUCCESS':
      return {
        ...state,
        isAuthenticated: true,
        isLoading: false,
        user: action.payload.user,
        sessionId: action.payload.sessionId,
        error: null,
      }
    
    case 'AUTH_FAILURE':
      return {
        ...state,
        isAuthenticated: false,
        isLoading: false,
        user: null,
        sessionId: null,
        error: action.payload.error,
      }
    
    case 'AUTH_LOGOUT':
      return {
        ...state,
        isAuthenticated: false,
        isLoading: false,
        user: null,
        sessionId: null,
        error: null,
      }
    
    case 'AUTH_CLEAR_ERROR':
      return {
        ...state,
        error: null,
      }
    
    case 'AUTH_SET_LOADING':
      return {
        ...state,
        isLoading: action.payload.isLoading,
      }
    
    default:
      return state
  }
}

// Create context
const AuthContext = createContext<AuthContextType | undefined>(undefined)

// Auth provider component
interface AuthProviderProps {
  children: ReactNode
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [authState, dispatch] = useReducer(authReducer, initialAuthState)

  // Check authentication status on mount and set up session validation
  useEffect(() => {
    // Avoid noisy 401 requests and loading spinners on public auth routes
    const isAuthRoute = typeof window !== 'undefined' && (
      window.location.pathname === '/auth' ||
      window.location.pathname.startsWith('/auth/')
    )

    if (!isAuthRoute) {
      checkAuthStatus()
    } else {
      // Immediately stop loading so auth pages render their content
      dispatch({ type: 'AUTH_SET_LOADING', payload: { isLoading: false } })
    }
    
    // Set up periodic session validation
    const sessionCheckInterval = setInterval(() => {
      if (authState.isAuthenticated) {
        validateSession()
      }
    }, 5 * 60 * 1000) // Check every 5 minutes
    
    return () => clearInterval(sessionCheckInterval)
  }, [authState.isAuthenticated])

  const checkAuthStatus = async (): Promise<void> => {
    try {
      dispatch({ type: 'AUTH_START' })
      
      const sessionData = await authApi.checkAuthStatus()
      
      if (sessionData && sessionData.is_verified) {
        const user: User = {
          id: sessionData.user_id,
          email: sessionData.email,
          tenant_id: sessionData.tenant_id,
          is_verified: sessionData.is_verified,
          created_at: '', // These would come from a full user profile endpoint
          updated_at: '',
        }
        
        dispatch({
          type: 'AUTH_SUCCESS',
          payload: {
            user,
            sessionId: sessionData.session_id,
          },
        })
      } else {
        // No active session on initial check is not an error; just clear auth state
        dispatch({ type: 'AUTH_LOGOUT' })
      }
    } catch (error) {
      console.warn('Auth status check failed:', error)
      dispatch({
        type: 'AUTH_FAILURE',
        payload: { error: 'Failed to check authentication status' },
      })
    }
  }

  const validateSession = async (): Promise<boolean> => {
    try {
      const sessionData = await authApi.checkAuthStatus()
      
      if (sessionData && sessionData.is_verified) {
        // Session is still valid, update user data if needed
        const user: User = {
          id: sessionData.user_id,
          email: sessionData.email,
          tenant_id: sessionData.tenant_id,
          is_verified: sessionData.is_verified,
          created_at: '',
          updated_at: '',
        }
        
        dispatch({
          type: 'AUTH_SUCCESS',
          payload: {
            user,
            sessionId: sessionData.session_id,
          },
        })
        return true
      } else {
        // Session expired or invalid
        handleSessionExpiration()
        return false
      }
    } catch (error) {
      console.warn('Session validation failed:', error)
      handleSessionExpiration()
      return false
    }
  }

  const handleSessionExpiration = (): void => {
    dispatch({
      type: 'AUTH_FAILURE',
      payload: { error: 'Your session has expired. Please log in again.' },
    })
    
    // Clear any stored session data
    authApi.clearSessionData()
    
    // Redirect to login page if we're not already there
    if (typeof window !== 'undefined' && !window.location.pathname.includes('/auth')) {
      window.location.href = '/auth?expired=true'
    }
  }

  const login = async (credentials: LoginCredentials): Promise<void> => {
    try {
      dispatch({ type: 'AUTH_START' })
      
      const result = await authApi.login({
        email: credentials.email,
        password: credentials.password,
        tenant_id: credentials.tenantId || 'default',
      })

      if (result.success && result.session_id) {
        const user: User = {
          id: result.user_id!,
          email: credentials.email,
          tenant_id: credentials.tenantId || 'default',
          is_verified: true,
          created_at: '',
          updated_at: '',
        }

        dispatch({
          type: 'AUTH_SUCCESS',
          payload: {
            user,
            sessionId: result.session_id,
          },
        })
        
        // Handle redirect after successful login
        if (typeof window !== 'undefined') {
          const urlParams = new URLSearchParams(window.location.search)
          const redirectUrl = urlParams.get('redirect')
          
          if (redirectUrl) {
            // Validate and redirect
            try {
              const decodedUrl = decodeURIComponent(redirectUrl)
              if (decodedUrl.startsWith('/') && !decodedUrl.includes('://')) {
                window.location.href = decodedUrl
                return
              }
            } catch (error) {
              console.warn('Invalid redirect URL:', redirectUrl)
            }
          }
          
          // Default redirect to home page
          window.location.href = '/'
        }
      } else {
        throw new Error(result.message || 'Login failed')
      }
    } catch (error) {
      const errorMessage = error instanceof AuthApiError 
        ? error.getUserMessage() 
        : error instanceof Error 
        ? error.message 
        : 'Login failed'
      
      dispatch({
        type: 'AUTH_FAILURE',
        payload: { error: errorMessage },
      })
      throw error // Re-throw so components can handle specific errors
    }
  }

  const signup = async (data: SignupData): Promise<string> => {
    try {
      dispatch({ type: 'AUTH_START' })
      
      const result = await authApi.register({
        email: data.email,
        password: data.password,
        confirm_password: data.confirmPassword,
        tenant_id: data.tenantId || 'default',
      })

      if (result.success && result.user_id) {
        // Don't set as authenticated yet - user needs to verify email
        dispatch({ type: 'AUTH_SET_LOADING', payload: { isLoading: false } })
        return result.user_id
      } else {
        throw new Error(result.message || 'Registration failed')
      }
    } catch (error) {
      const errorMessage = error instanceof AuthApiError 
        ? error.getUserMessage() 
        : error instanceof Error 
        ? error.message 
        : 'Registration failed'
      
      dispatch({
        type: 'AUTH_FAILURE',
        payload: { error: errorMessage },
      })
      throw error // Re-throw so components can handle specific errors
    }
  }

  const verifyEmail = async (data: EmailVerificationData): Promise<void> => {
    try {
      dispatch({ type: 'AUTH_START' })
      
      const result = await authApi.verifyEmail({
        user_id: data.userId,
        verification_code: data.verificationCode,
      })

      if (result.success) {
        // Email verified successfully - user can now login
        dispatch({ type: 'AUTH_SET_LOADING', payload: { isLoading: false } })
      } else {
        throw new Error(result.message || 'Email verification failed')
      }
    } catch (error) {
      const errorMessage = error instanceof AuthApiError 
        ? error.getUserMessage() 
        : error instanceof Error 
        ? error.message 
        : 'Email verification failed'
      
      dispatch({
        type: 'AUTH_FAILURE',
        payload: { error: errorMessage },
      })
      throw error // Re-throw so components can handle specific errors
    }
  }

  const resendVerification = async (email: string): Promise<void> => {
    try {
      const result = await authApi.resendVerification({ email })

      if (!result.success) {
        throw new Error(result.message || 'Failed to resend verification code')
      }
    } catch (error) {
      const errorMessage = error instanceof AuthApiError 
        ? error.getUserMessage() 
        : error instanceof Error 
        ? error.message 
        : 'Failed to resend verification code'
      
      throw new Error(errorMessage)
    }
  }

  const logout = async (): Promise<void> => {
    try {
      await authApi.logout()
    } catch (error) {
      console.warn('Logout request failed:', error)
    } finally {
      dispatch({ type: 'AUTH_LOGOUT' })
    }
  }

  const contextValue: AuthContextType = {
    authState,
    login,
    signup,
    verifyEmail,
    resendVerification,
    logout,
    checkAuthStatus,
    validateSession,
  }

  return (
    <AuthContext.Provider value={contextValue}>
      {children}
    </AuthContext.Provider>
  )
}

// Hook to use auth context
export function useAuth(): AuthContextType {
  const context = useContext(AuthContext)
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}

// Hook to check if user is authenticated
export function useIsAuthenticated(): boolean {
  const { authState } = useAuth()
  return authState.isAuthenticated
}

// Hook to get current user
export function useCurrentUser(): User | null {
  const { authState } = useAuth()
  return authState.user
}