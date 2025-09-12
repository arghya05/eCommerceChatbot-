import { describe, it, expect, beforeEach, vi, afterEach } from 'vitest'
import { authApi, AuthApiError } from '../auth'

// Mock fetch
const mockFetch = vi.fn()
global.fetch = mockFetch

// Mock localStorage
const mockLocalStorage = {
  getItem: vi.fn(),
  setItem: vi.fn(),
  removeItem: vi.fn(),
}
Object.defineProperty(window, 'localStorage', {
  value: mockLocalStorage,
})

describe('AuthApiClient', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockLocalStorage.getItem.mockReturnValue(null)
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  describe('register', () => {
    it('should register a user successfully', async () => {
      const mockResponse = {
        success: true,
        user_id: 'user123',
        message: 'Registration successful',
        requires_verification: true,
      }

      mockFetch.mockResolvedValueOnce({
        ok: true,
        json: () => Promise.resolve(mockResponse),
      })

      const result = await authApi.register({
        email: 'test@example.com',
        password: 'password123',
        confirm_password: 'password123',
        tenant_id: 'default',
      })

      expect(result).toEqual(mockResponse)
      expect(mockFetch).toHaveBeenCalledWith(
        'http://localhost:8000/auth/register',
        expect.objectContaining({
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({
            email: 'test@example.com',
            password: 'password123',
            confirm_password: 'password123',
            tenant_id: 'default',
          }),
        })
      )
    })

    it('should throw AuthApiError on registration failure', async () => {
      const mockError = {
        error_code: 'EMAIL_ALREADY_EXISTS',
        message: 'Email already exists',
        field_errors: { email: ['Email is already registered'] },
      }

      mockFetch.mockResolvedValueOnce({
        ok: false,
        status: 400,
        json: () => Promise.resolve(mockError),
      })

      await expect(
        authApi.register({
          email: 'test@example.com',
          password: 'password123',
          confirm_password: 'password123',
        })
      ).rejects.toThrow(AuthApiError)
    })
  })

  describe('login', () => {
    it('should login successfully and store session data', async () => {
      const mockResponse = {
        success: true,
        user_id: 'user123',
        session_id: 'session123',
        message: 'Login successful',
      }

      mockFetch.mockResolvedValueOnce({
        ok: true,
        json: () => Promise.resolve(mockResponse),
      })

      const result = await authApi.login({
        email: 'test@example.com',
        password: 'password123',
        tenant_id: 'default',
      })

      expect(result).toEqual(mockResponse)
      expect(mockLocalStorage.setItem).toHaveBeenCalledWith(
        'auth_session',
        JSON.stringify({
          user_id: 'user123',
          email: 'test@example.com',
          tenant_id: 'default',
          is_verified: true,
          session_id: 'session123',
        })
      )
    })

    it('should throw AuthApiError on login failure', async () => {
      const mockError = {
        error_code: 'INVALID_CREDENTIALS',
        message: 'Invalid credentials',
      }

      mockFetch.mockResolvedValueOnce({
        ok: false,
        status: 401,
        json: () => Promise.resolve(mockError),
      })

      await expect(
        authApi.login({
          email: 'test@example.com',
          password: 'wrongpassword',
        })
      ).rejects.toThrow(AuthApiError)
    })
  })

  describe('verifyEmail', () => {
    it('should verify email successfully', async () => {
      const mockResponse = {
        success: true,
        message: 'Email verified successfully',
      }

      mockFetch.mockResolvedValueOnce({
        ok: true,
        json: () => Promise.resolve(mockResponse),
      })

      const result = await authApi.verifyEmail({
        user_id: 'user123',
        verification_code: '123456',
      })

      expect(result).toEqual(mockResponse)
    })
  })

  describe('logout', () => {
    it('should logout and clear session data', async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
      })

      await authApi.logout()

      expect(mockFetch).toHaveBeenCalledWith(
        'http://localhost:8000/auth/logout',
        expect.objectContaining({
          method: 'POST',
          credentials: 'include',
        })
      )
      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('auth_session')
    })

    it('should clear session data even if logout request fails', async () => {
      mockFetch.mockRejectedValueOnce(new Error('Network error'))

      await authApi.logout()

      expect(mockLocalStorage.removeItem).toHaveBeenCalledWith('auth_session')
    })
  })

  describe('session management', () => {
    it('should get session data from localStorage', () => {
      const sessionData = {
        user_id: 'user123',
        email: 'test@example.com',
        tenant_id: 'default',
        is_verified: true,
        session_id: 'session123',
      }

      mockLocalStorage.getItem.mockReturnValue(JSON.stringify(sessionData))

      const result = authApi.getSessionData()

      expect(result).toEqual(sessionData)
      expect(mockLocalStorage.getItem).toHaveBeenCalledWith('auth_session')
    })

    it('should return null if no session data exists', () => {
      mockLocalStorage.getItem.mockReturnValue(null)

      const result = authApi.getSessionData()

      expect(result).toBeNull()
    })

    it('should check if user is authenticated', () => {
      const sessionData = {
        user_id: 'user123',
        email: 'test@example.com',
        tenant_id: 'default',
        is_verified: true,
        session_id: 'session123',
      }

      mockLocalStorage.getItem.mockReturnValue(JSON.stringify(sessionData))

      expect(authApi.isAuthenticated()).toBe(true)

      mockLocalStorage.getItem.mockReturnValue(null)

      expect(authApi.isAuthenticated()).toBe(false)
    })
  })
})

describe('AuthApiError', () => {
  it('should create error with correct properties', () => {
    const errorData = {
      error_code: 'INVALID_CREDENTIALS',
      message: 'Invalid credentials',
      field_errors: { email: ['Invalid email'] },
    }

    const error = new AuthApiError(errorData, 401)

    expect(error.errorCode).toBe('INVALID_CREDENTIALS')
    expect(error.message).toBe('Invalid credentials')
    expect(error.statusCode).toBe(401)
    expect(error.fieldErrors).toEqual({ email: ['Invalid email'] })
  })

  it('should return user-friendly messages', () => {
    const testCases = [
      {
        errorCode: 'INVALID_CREDENTIALS',
        expected: 'Invalid email or password. Please check your credentials and try again.',
      },
      {
        errorCode: 'EMAIL_ALREADY_EXISTS',
        expected: 'An account with this email already exists. Please use a different email or try logging in.',
      },
      {
        errorCode: 'ACCOUNT_NOT_VERIFIED',
        expected: 'Your account is not verified. Please check your email for the verification code.',
      },
      {
        errorCode: 'UNKNOWN_ERROR',
        expected: 'An unexpected error occurred. Please try again.',
      },
    ]

    testCases.forEach(({ errorCode, expected }) => {
      const error = new AuthApiError({ error_code: errorCode, message: 'Original message' }, 400)
      expect(error.getUserMessage()).toBe(expected)
    })
  })

  it('should get field errors correctly', () => {
    const error = new AuthApiError({
      error_code: 'VALIDATION_ERROR',
      message: 'Validation failed',
      field_errors: {
        email: ['Invalid email format', 'Email is required'],
        password: ['Password too short'],
      },
    }, 400)

    const fieldErrors = error.getFieldErrors()

    expect(fieldErrors).toEqual({
      email: 'Invalid email format',
      password: 'Password too short',
    })
  })
})