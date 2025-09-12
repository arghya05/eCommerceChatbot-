// Authentication API client service
// Handles all authentication-related API calls with proper error handling and session management

export interface RegisterRequest {
  email: string
  password: string
  confirm_password: string
  tenant_id?: string
}

export interface LoginRequest {
  email: string
  password: string
  tenant_id?: string
}

export interface VerifyEmailRequest {
  user_id: string
  verification_code: string
}

export interface ResendVerificationRequest {
  email: string
}

export interface AuthResponse {
  success: boolean
  message: string
  user_id?: string
  session_id?: string
  requires_verification?: boolean
}

export interface AuthError {
  error_code: string
  message: string
  user_message?: string
  details?: Record<string, any>
  field_errors?: Record<string, string[]>
}

export interface SessionData {
  user_id: string
  email: string
  tenant_id: string
  is_verified: boolean
  session_id: string
  csrf_token?: string
}

class AuthApiClient {
  private baseUrl: string
  
  constructor() {
    // Use the Next.js API proxy in development, direct URL in production
    this.baseUrl = process.env.NODE_ENV === 'development' ? '/api' : (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000')
  }

  /**
   * Register a new user account
   */
  async register(data: RegisterRequest): Promise<AuthResponse> {
    try {
      const response = await fetch(`${this.baseUrl}/auth/register`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
        },
        credentials: 'include', // Include cookies for session management
        body: JSON.stringify(data),
      })

      const result = await response.json()

      if (!response.ok) {
        throw new AuthApiError(result, response.status)
      }

      return result
    } catch (error) {
      if (error instanceof AuthApiError) {
        throw error
      }
      throw new AuthApiError({
        error_code: 'NETWORK_ERROR',
        message: 'Network error occurred. Please check your connection and try again.',
      }, 0)
    }
  }

  /**
   * Login with email and password
   */
  async login(data: LoginRequest): Promise<AuthResponse> {
    try {
      const response = await fetch(`${this.baseUrl}/auth/login`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
        },
        credentials: 'include', // Include cookies for session management
        body: JSON.stringify(data),
      })

      const result = await response.json()

      if (!response.ok) {
        throw new AuthApiError(result, response.status)
      }

      // Store session data in localStorage for persistence
      if (result.session_id) {
        this.setSessionData({
          user_id: result.user_id,
          email: data.email,
          tenant_id: data.tenant_id || 'default',
          is_verified: true,
          session_id: result.session_id,
          csrf_token: result.csrf_token,
        })
      }

      return result
    } catch (error) {
      if (error instanceof AuthApiError) {
        throw error
      }
      throw new AuthApiError({
        error_code: 'NETWORK_ERROR',
        message: 'Network error occurred. Please check your connection and try again.',
      }, 0)
    }
  }

  /**
   * Verify email with verification code
   */
  async verifyEmail(data: VerifyEmailRequest): Promise<AuthResponse> {
    try {
      const response = await fetch(`${this.baseUrl}/auth/verify-email`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify(data),
      })

      const result = await response.json()

      if (!response.ok) {
        throw new AuthApiError(result, response.status)
      }

      return result
    } catch (error) {
      if (error instanceof AuthApiError) {
        throw error
      }
      throw new AuthApiError({
        error_code: 'NETWORK_ERROR',
        message: 'Network error occurred. Please check your connection and try again.',
      }, 0)
    }
  }

  /**
   * Resend verification email
   */
  async resendVerification(data: ResendVerificationRequest): Promise<AuthResponse> {
    try {
      const response = await fetch(`${this.baseUrl}/auth/resend-verification`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify(data),
      })

      const result = await response.json()

      if (!response.ok) {
        throw new AuthApiError(result, response.status)
      }

      return result
    } catch (error) {
      if (error instanceof AuthApiError) {
        throw error
      }
      throw new AuthApiError({
        error_code: 'NETWORK_ERROR',
        message: 'Network error occurred. Please check your connection and try again.',
      }, 0)
    }
  }

  /**
   * Get CSRF token from server
   */
  private async getCsrfToken(): Promise<string | null> {
    try {
      const response = await fetch(`${this.baseUrl}/auth/csrf-token`, {
        method: 'GET',
        headers: { 'Accept': 'application/json' },
        credentials: 'include',
      })

      if (!response.ok) {
        return null
      }

      const result = await response.json()
      return result.csrf_token || null
    } catch (error) {
      console.warn('Failed to get CSRF token:', error)
      return null
    }
  }

  /**
   * Logout and clear session
   */
  async logout(): Promise<void> {
    // Always call server logout to properly invalidate the session
    try {
      const sessionData = this.getSessionData()
      const headers: Record<string, string> = { 'Accept': 'application/json' }
      
      // Get CSRF token - try from session first, then fetch from server
      let csrfToken = sessionData?.csrf_token
      if (!csrfToken) {
        csrfToken = await this.getCsrfToken()
      }
      
      // Add CSRF token if available
      if (csrfToken) {
        headers['X-CSRF-Token'] = csrfToken
      }
      
      await fetch(`${this.baseUrl}/auth/logout`, {
        method: 'POST',
        headers,
        credentials: 'include',
      })
    } catch (error) {
      // Continue with local cleanup even if server request fails
      console.warn('Logout request failed, continuing with local cleanup:', error)
    }
    
    // Always clear local session data
    this.clearSessionData()
  }

  /**
   * Check if user is currently authenticated
   */
  async checkAuthStatus(): Promise<SessionData | null> {
    try {
      const response = await fetch(`${this.baseUrl}/auth/me`, {
        method: 'GET',
        headers: { 'Accept': 'application/json' },
        credentials: 'include',
      })

      if (response.ok) {
        const sessionData = await response.json()
        this.setSessionData(sessionData)
        return sessionData
      } else {
        this.clearSessionData()
        return null
      }
    } catch (error) {
      console.warn('Auth status check failed:', error)
      // Fall back to local session data if available
      return this.getSessionData()
    }
  }

  /**
   * Get stored session data from localStorage
   */
  getSessionData(): SessionData | null {
    if (typeof window === 'undefined') return null
    
    try {
      const data = localStorage.getItem('auth_session')
      return data ? JSON.parse(data) : null
    } catch (error) {
      console.warn('Failed to parse session data:', error)
      return null
    }
  }

  /**
   * Store session data in localStorage
   */
  private setSessionData(data: SessionData): void {
    if (typeof window === 'undefined') return
    
    try {
      localStorage.setItem('auth_session', JSON.stringify(data))
    } catch (error) {
      console.warn('Failed to store session data:', error)
    }
  }

  /**
   * Clear session data from localStorage
   */
  clearSessionData(): void {
    if (typeof window === 'undefined') return
    
    try {
      localStorage.removeItem('auth_session')
    } catch (error) {
      console.warn('Failed to clear session data:', error)
    }
  }

  /**
   * Check if user is authenticated (has valid session)
   */
  isAuthenticated(): boolean {
    const sessionData = this.getSessionData()
    return sessionData !== null && sessionData.is_verified
  }
}

/**
 * Custom error class for authentication API errors
 */
export class AuthApiError extends Error {
  public readonly errorCode: string
  public readonly statusCode: number
  public readonly userMessage?: string
  public readonly fieldErrors?: Record<string, string[]>
  public readonly details?: Record<string, any>

  constructor(errorData: AuthError, statusCode: number) {
    super(errorData.message)
    this.name = 'AuthApiError'
    this.errorCode = errorData.error_code
    this.statusCode = statusCode
    this.userMessage = errorData.user_message
    this.fieldErrors = errorData.field_errors
    this.details = errorData.details
  }

  /**
   * Get user-friendly error message
   */
  getUserMessage(): string {
    // Use the user_message from the backend if available
    if (this.userMessage) {
      return this.userMessage
    }
    
    // Fallback to predefined messages based on error code
    switch (this.errorCode) {
      case 'INVALID_CREDENTIALS':
        return 'Invalid email or password. Please check your credentials and try again.'
      case 'EMAIL_ALREADY_EXISTS':
        return 'An account with this email already exists. Please use a different email or try logging in.'
      case 'EMAIL_NOT_VERIFIED':
        return 'Your account is not verified. Please check your email for the verification code.'
      case 'INVALID_VERIFICATION_CODE':
        return 'Invalid verification code. Please check the code and try again.'
      case 'VERIFICATION_CODE_EXPIRED':
        return 'Verification code has expired. Please request a new code.'
      case 'NETWORK_ERROR':
        return this.message
      default:
        return 'An unexpected error occurred. Please try again.'
    }
  }

  /**
   * Get field-specific error messages
   */
  getFieldErrors(): Record<string, string> {
    if (!this.fieldErrors) return {}
    
    const result: Record<string, string> = {}
    for (const [field, errors] of Object.entries(this.fieldErrors)) {
      result[field] = errors[0] // Take the first error for each field
    }
    return result
  }
}

// Export singleton instance
export const authApi = new AuthApiClient()