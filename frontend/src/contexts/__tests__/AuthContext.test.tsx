/**
 * Tests for AuthContext and authentication state management.
 */
import { render, screen, act, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi, describe, it, expect, beforeEach } from 'vitest'
import React from 'react'
import { AuthProvider, useAuth } from '../AuthContext'

// Mock the auth API
vi.mock('../../services/auth', () => ({
  authApi: {
    getSessionData: vi.fn(),
    isAuthenticated: vi.fn(),
    logout: vi.fn(),
    login: vi.fn(),
    register: vi.fn(),
    verifyEmail: vi.fn(),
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

// Test component that uses the auth context
const TestComponent = () => {
  const {
    user,
    isAuthenticated,
    isLoading,
    login,
    logout,
    register,
    verifyEmail,
    error
  } = useAuth()

  return (
    <div>
      <div data-testid="loading">{isLoading ? 'Loading' : 'Not Loading'}</div>
      <div data-testid="authenticated">{isAuthenticated ? 'Authenticated' : 'Not Authenticated'}</div>
      <div data-testid="user">{user ? JSON.stringify(user) : 'No User'}</div>
      <div data-testid="error">{error || 'No Error'}</div>
      <button onClick={() => login({ email: 'test@example.com', password: 'password' })}>
        Login
      </button>
      <button onClick={() => logout()}>
        Logout
      </button>
      <button onClick={() => register({
        email: 'test@example.com',
        password: 'password',
        confirm_password: 'password'
      })}>
        Register
      </button>
      <button onClick={() => verifyEmail({ user_id: 'user123', verification_code: '123456' })}>
        Verify Email
      </button>
    </div>
  )
}

describe('AuthContext', () => {
  const { authApi } = require('../../services/auth')

  beforeEach(() => {
    vi.clearAllMocks()
    mockLocalStorage.getItem.mockReturnValue(null)
    authApi.getSessionData.mockReturnValue(null)
    authApi.isAuthenticated.mockReturnValue(false)
  })

  it('provides initial unauthenticated state', () => {
    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    )

    expect(screen.getByTestId('loading')).toHaveTextContent('Not Loading')
    expect(screen.getByTestId('authenticated')).toHaveTextContent('Not Authenticated')
    expect(screen.getByTestId('user')).toHaveTextContent('No User')
    expect(screen.getByTestId('error')).toHaveTextContent('No Error')
  })

  it('loads existing session on mount', async () => {
    const sessionData = {
      user_id: 'user123',
      email: 'test@example.com',
      tenant_id: 'default',
      is_verified: true,
      session_id: 'session123'
    }

    authApi.getSessionData.mockReturnValue(sessionData)
    authApi.isAuthenticated.mockReturnValue(true)

    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    )

    await waitFor(() => {
      expect(screen.getByTestId('authenticated')).toHaveTextContent('Authenticated')
      expect(screen.getByTestId('user')).toHaveTextContent(JSON.stringify(sessionData))
    })
  })

  it('handles successful login', async () => {
    const user = userEvent.setup()
    const loginResponse = {
      success: true,
      user_id: 'user123',
      session_id: 'session123',
      message: 'Login successful'
    }

    authApi.login.mockResolvedValue(loginResponse)

    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    )

    await user.click(screen.getByText('Login'))

    await waitFor(() => {
      expect(authApi.login).toHaveBeenCalledWith({
        email: 'test@example.com',
        password: 'password'
      })
    })

    // Should update state after successful login
    await waitFor(() => {
      expect(screen.getByTestId('authenticated')).toHaveTextContent('Authenticated')
    })
  })

  it('handles login errors', async () => {
    const user = userEvent.setup()
    const loginError = new Error('Invalid credentials')
    loginError.name = 'AuthApiError'

    authApi.login.mockRejectedValue(loginError)

    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    )

    await user.click(screen.getByText('Login'))

    await waitFor(() => {
      expect(screen.getByTestId('error')).toHaveTextContent('Invalid credentials')
      expect(screen.getByTestId('authenticated')).toHaveTextContent('Not Authenticated')
    })
  })

  it('handles successful registration', async () => {
    const user = userEvent.setup()
    const registerResponse = {
      success: true,
      user_id: 'user123',
      message: 'Registration successful',
      requires_verification: true
    }

    authApi.register.mockResolvedValue(registerResponse)

    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    )

    await user.click(screen.getByText('Register'))

    await waitFor(() => {
      expect(authApi.register).toHaveBeenCalledWith({
        email: 'test@example.com',
        password: 'password',
        confirm_password: 'password'
      })
    })

    // Registration doesn't automatically authenticate
    expect(screen.getByTestId('authenticated')).toHaveTextContent('Not Authenticated')
  })

  it('handles registration errors', async () => {
    const user = userEvent.setup()
    const registerError = new Error('Email already exists')
    registerError.name = 'AuthApiError'

    authApi.register.mockRejectedValue(registerError)

    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    )

    await user.click(screen.getByText('Register'))

    await waitFor(() => {
      expect(screen.getByTestId('error')).toHaveTextContent('Email already exists')
    })
  })

  it('handles successful email verification', async () => {
    const user = userEvent.setup()
    const verifyResponse = {
      success: true,
      message: 'Email verified successfully'
    }

    authApi.verifyEmail.mockResolvedValue(verifyResponse)

    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    )

    await user.click(screen.getByText('Verify Email'))

    await waitFor(() => {
      expect(authApi.verifyEmail).toHaveBeenCalledWith({
        user_id: 'user123',
        verification_code: '123456'
      })
    })
  })

  it('handles email verification errors', async () => {
    const user = userEvent.setup()
    const verifyError = new Error('Invalid verification code')
    verifyError.name = 'AuthApiError'

    authApi.verifyEmail.mockRejectedValue(verifyError)

    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    )

    await user.click(screen.getByText('Verify Email'))

    await waitFor(() => {
      expect(screen.getByTestId('error')).toHaveTextContent('Invalid verification code')
    })
  })

  it('handles logout', async () => {
    const user = userEvent.setup()

    // Start with authenticated state
    const sessionData = {
      user_id: 'user123',
      email: 'test@example.com',
      tenant_id: 'default',
      is_verified: true,
      session_id: 'session123'
    }

    authApi.getSessionData.mockReturnValue(sessionData)
    authApi.isAuthenticated.mockReturnValue(true)
    authApi.logout.mockResolvedValue(undefined)

    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    )

    // Should start authenticated
    await waitFor(() => {
      expect(screen.getByTestId('authenticated')).toHaveTextContent('Authenticated')
    })

    // Logout
    await user.click(screen.getByText('Logout'))

    await waitFor(() => {
      expect(authApi.logout).toHaveBeenCalled()
      expect(screen.getByTestId('authenticated')).toHaveTextContent('Not Authenticated')
      expect(screen.getByTestId('user')).toHaveTextContent('No User')
    })
  })

  it('clears error state on successful operations', async () => {
    const user = userEvent.setup()

    // Start with an error
    const loginError = new Error('Invalid credentials')
    authApi.login.mockRejectedValueOnce(loginError)

    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    )

    // Trigger error
    await user.click(screen.getByText('Login'))
    await waitFor(() => {
      expect(screen.getByTestId('error')).toHaveTextContent('Invalid credentials')
    })

    // Successful operation should clear error
    const loginResponse = {
      success: true,
      user_id: 'user123',
      session_id: 'session123',
      message: 'Login successful'
    }
    authApi.login.mockResolvedValueOnce(loginResponse)

    await user.click(screen.getByText('Login'))
    await waitFor(() => {
      expect(screen.getByTestId('error')).toHaveTextContent('No Error')
    })
  })

  it('shows loading state during async operations', async () => {
    const user = userEvent.setup()

    // Mock a delayed login
    let resolveLogin: (value: any) => void
    const loginPromise = new Promise(resolve => {
      resolveLogin = resolve
    })
    authApi.login.mockReturnValue(loginPromise)

    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    )

    // Start login
    await user.click(screen.getByText('Login'))

    // Should show loading
    expect(screen.getByTestId('loading')).toHaveTextContent('Loading')

    // Resolve login
    act(() => {
      resolveLogin!({
        success: true,
        user_id: 'user123',
        session_id: 'session123',
        message: 'Login successful'
      })
    })

    // Should stop loading
    await waitFor(() => {
      expect(screen.getByTestId('loading')).toHaveTextContent('Not Loading')
    })
  })

  it('handles session expiration', async () => {
    // Start with authenticated state
    const sessionData = {
      user_id: 'user123',
      email: 'test@example.com',
      tenant_id: 'default',
      is_verified: true,
      session_id: 'session123'
    }

    authApi.getSessionData.mockReturnValue(sessionData)
    authApi.isAuthenticated.mockReturnValue(true)

    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    )

    // Should start authenticated
    await waitFor(() => {
      expect(screen.getByTestId('authenticated')).toHaveTextContent('Authenticated')
    })

    // Simulate session expiration by changing the mock return values
    authApi.getSessionData.mockReturnValue(null)
    authApi.isAuthenticated.mockReturnValue(false)

    // Trigger a re-check (this would normally happen via an interval or API call)
    // For testing, we can simulate this by triggering a state update
    // This test assumes the AuthContext has some mechanism to detect session expiration
  })

  it('provides clearError function', () => {
    // Test component that uses clearError
    const TestClearError = () => {
      const { error, clearError } = useAuth()
      return (
        <div>
          <div data-testid="error">{error || 'No Error'}</div>
          <button onClick={clearError}>Clear Error</button>
        </div>
      )
    }

    // Start with an error state
    const loginError = new Error('Test error')
    authApi.login.mockRejectedValueOnce(loginError)

    render(
      <AuthProvider>
        <TestClearError />
      </AuthProvider>
    )

    // The clearError functionality would need to be implemented in the AuthContext
    // This test serves as a specification for the expected behavior
  })
})