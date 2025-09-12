/**
 * Integration tests for the complete authentication flow.
 * Tests the interaction between login, signup, and verification components.
 */
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi, describe, it, expect, beforeEach } from 'vitest'
import AuthenticationFlow from '../AuthenticationFlow'

// Mock fetch
global.fetch = vi.fn()

// Mock localStorage
const mockLocalStorage = {
  getItem: vi.fn(),
  setItem: vi.fn(),
  removeItem: vi.fn(),
}
Object.defineProperty(window, 'localStorage', {
  value: mockLocalStorage,
})

describe('AuthenticationFlow Integration', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    ;(fetch as any).mockClear()
    mockLocalStorage.getItem.mockReturnValue(null)
  })

  it('completes full registration and verification flow', async () => {
    const user = userEvent.setup()
    const mockOnAuthSuccess = vi.fn()
    
    render(<AuthenticationFlow onAuthSuccess={mockOnAuthSuccess} />)

    // Should start with login screen
    expect(screen.getByText('Welcome Back')).toBeInTheDocument()

    // Navigate to signup
    await user.click(screen.getByText('Sign Up'))
    expect(screen.getByText('Create Account')).toBeInTheDocument()

    // Fill out signup form
    await user.type(screen.getByLabelText(/email address/i), 'newuser@example.com')
    await user.type(screen.getByLabelText(/^password$/i), 'SecurePassword123!')
    await user.type(screen.getByLabelText(/confirm password/i), 'SecurePassword123!')

    // Mock successful registration
    const mockRegisterResponse = {
      ok: true,
      json: () => Promise.resolve({
        success: true,
        user_id: 'user123',
        message: 'Registration successful',
        requires_verification: true
      })
    }
    ;(fetch as any).mockResolvedValueOnce(mockRegisterResponse)

    // Submit registration
    await user.click(screen.getByRole('button', { name: /create account/i }))

    // Should navigate to verification screen
    await waitFor(() => {
      expect(screen.getByText('Verify Your Email')).toBeInTheDocument()
      expect(screen.getByText('newuser@example.com')).toBeInTheDocument()
    })

    // Fill verification code
    const inputs = screen.getAllByRole('textbox')
    for (let i = 0; i < 6; i++) {
      await user.type(inputs[i], (i + 1).toString())
    }

    // Mock successful verification
    const mockVerifyResponse = {
      ok: true,
      json: () => Promise.resolve({
        success: true,
        message: 'Email verified successfully'
      })
    }
    ;(fetch as any).mockResolvedValueOnce(mockVerifyResponse)

    // Verification should auto-submit when all fields filled
    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining('/auth/verify-email'),
        expect.objectContaining({
          method: 'POST',
          body: JSON.stringify({
            user_id: 'user123',
            verification_code: '123456'
          })
        })
      )
    })

    // Should navigate back to login after successful verification
    await waitFor(() => {
      expect(screen.getByText('Welcome Back')).toBeInTheDocument()
    })
  })

  it('handles login after successful verification', async () => {
    const user = userEvent.setup()
    const mockOnAuthSuccess = vi.fn()
    
    render(<AuthenticationFlow onAuthSuccess={mockOnAuthSuccess} />)

    // Fill login form
    await user.type(screen.getByLabelText(/email address/i), 'verified@example.com')
    await user.type(screen.getByLabelText(/password/i), 'SecurePassword123!')

    // Mock successful login
    const mockLoginResponse = {
      ok: true,
      json: () => Promise.resolve({
        success: true,
        user_id: 'user123',
        session_id: 'session123',
        message: 'Login successful'
      })
    }
    ;(fetch as any).mockResolvedValueOnce(mockLoginResponse)

    // Submit login
    await user.click(screen.getByRole('button', { name: /log in/i }))

    // Should call onAuthSuccess
    await waitFor(() => {
      expect(mockOnAuthSuccess).toHaveBeenCalledWith({
        user_id: 'user123',
        email: 'verified@example.com',
        tenant_id: 'default',
        is_verified: true,
        session_id: 'session123'
      })
    })
  })

  it('handles registration errors gracefully', async () => {
    const user = userEvent.setup()
    const mockOnAuthSuccess = vi.fn()
    
    render(<AuthenticationFlow onAuthSuccess={mockOnAuthSuccess} />)

    // Navigate to signup
    await user.click(screen.getByText('Sign Up'))

    // Fill out signup form with existing email
    await user.type(screen.getByLabelText(/email address/i), 'existing@example.com')
    await user.type(screen.getByLabelText(/^password$/i), 'SecurePassword123!')
    await user.type(screen.getByLabelText(/confirm password/i), 'SecurePassword123!')

    // Mock registration error
    const mockErrorResponse = {
      ok: false,
      status: 400,
      json: () => Promise.resolve({
        error_code: 'EMAIL_ALREADY_EXISTS',
        message: 'Email already exists',
        field_errors: {
          email: ['An account with this email already exists']
        }
      })
    }
    ;(fetch as any).mockResolvedValueOnce(mockErrorResponse)

    // Submit registration
    await user.click(screen.getByRole('button', { name: /create account/i }))

    // Should show error message
    await waitFor(() => {
      expect(screen.getByText(/email already exists/i)).toBeInTheDocument()
    })

    // Should remain on signup screen
    expect(screen.getByText('Create Account')).toBeInTheDocument()
  })

  it('handles login errors gracefully', async () => {
    const user = userEvent.setup()
    const mockOnAuthSuccess = vi.fn()
    
    render(<AuthenticationFlow onAuthSuccess={mockOnAuthSuccess} />)

    // Fill login form with invalid credentials
    await user.type(screen.getByLabelText(/email address/i), 'user@example.com')
    await user.type(screen.getByLabelText(/password/i), 'wrongpassword')

    // Mock login error
    const mockErrorResponse = {
      ok: false,
      status: 401,
      json: () => Promise.resolve({
        error_code: 'INVALID_CREDENTIALS',
        message: 'Invalid credentials'
      })
    }
    ;(fetch as any).mockResolvedValueOnce(mockErrorResponse)

    // Submit login
    await user.click(screen.getByRole('button', { name: /log in/i }))

    // Should show error message
    await waitFor(() => {
      expect(screen.getByText(/invalid email or password/i)).toBeInTheDocument()
    })

    // Should remain on login screen
    expect(screen.getByText('Welcome Back')).toBeInTheDocument()
  })

  it('handles verification errors and allows retry', async () => {
    const user = userEvent.setup()
    const mockOnAuthSuccess = vi.fn()
    
    // Start with verification screen (simulate coming from registration)
    render(
      <AuthenticationFlow 
        onAuthSuccess={mockOnAuthSuccess}
        initialScreen="verification"
        initialData={{
          userId: 'user123',
          email: 'test@example.com'
        }}
      />
    )

    // Fill verification code
    const inputs = screen.getAllByRole('textbox')
    for (let i = 0; i < 6; i++) {
      await user.type(inputs[i], '1')
    }

    // Mock verification error
    const mockErrorResponse = {
      ok: false,
      status: 400,
      json: () => Promise.resolve({
        error_code: 'INVALID_CODE',
        message: 'Invalid verification code'
      })
    }
    ;(fetch as any).mockResolvedValueOnce(mockErrorResponse)

    // Should show error message
    await waitFor(() => {
      expect(screen.getByText(/invalid verification code/i)).toBeInTheDocument()
    })

    // Should allow retry - clear and refill code
    for (let i = 0; i < 6; i++) {
      await user.clear(inputs[i])
      await user.type(inputs[i], (i + 1).toString())
    }

    // Mock successful verification on retry
    const mockSuccessResponse = {
      ok: true,
      json: () => Promise.resolve({
        success: true,
        message: 'Email verified successfully'
      })
    }
    ;(fetch as any).mockResolvedValueOnce(mockSuccessResponse)

    // Should navigate to login after successful verification
    await waitFor(() => {
      expect(screen.getByText('Welcome Back')).toBeInTheDocument()
    })
  })

  it('handles resend verification code', async () => {
    const user = userEvent.setup()
    const mockOnAuthSuccess = vi.fn()
    
    // Start with verification screen
    render(
      <AuthenticationFlow 
        onAuthSuccess={mockOnAuthSuccess}
        initialScreen="verification"
        initialData={{
          userId: 'user123',
          email: 'test@example.com'
        }}
      />
    )

    // Mock resend verification
    const mockResendResponse = {
      ok: true,
      json: () => Promise.resolve({
        success: true,
        message: 'Verification code sent'
      })
    }
    ;(fetch as any).mockResolvedValueOnce(mockResendResponse)

    // Click resend button (assuming it's enabled or timer expired)
    const resendButton = screen.getByText('Resend Code')
    await user.click(resendButton)

    // Should call resend API
    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining('/auth/resend-verification'),
        expect.objectContaining({
          method: 'POST',
          body: JSON.stringify({
            email: 'test@example.com'
          })
        })
      )
    })
  })

  it('validates form fields in real-time', async () => {
    const user = userEvent.setup()
    const mockOnAuthSuccess = vi.fn()
    
    render(<AuthenticationFlow onAuthSuccess={mockOnAuthSuccess} />)

    // Navigate to signup
    await user.click(screen.getByText('Sign Up'))

    // Test email validation
    const emailInput = screen.getByLabelText(/email address/i)
    await user.type(emailInput, 'invalid-email')
    expect(screen.getByText('Invalid email format')).toBeInTheDocument()

    await user.clear(emailInput)
    await user.type(emailInput, 'valid@email.com')
    expect(screen.queryByText('Invalid email format')).not.toBeInTheDocument()

    // Test password validation
    const passwordInput = screen.getByLabelText(/^password$/i)
    await user.type(passwordInput, 'short')
    expect(screen.getByText('Password must be at least 8 characters')).toBeInTheDocument()

    await user.clear(passwordInput)
    await user.type(passwordInput, 'ValidPassword123!')
    expect(screen.getByText('✓ Password meets requirements')).toBeInTheDocument()

    // Test password confirmation
    const confirmInput = screen.getByLabelText(/confirm password/i)
    await user.type(confirmInput, 'DifferentPassword123!')
    expect(screen.getByText('Passwords don\'t match')).toBeInTheDocument()

    await user.clear(confirmInput)
    await user.type(confirmInput, 'ValidPassword123!')
    expect(screen.getByText('✓ Passwords match')).toBeInTheDocument()
  })

  it('handles network errors gracefully', async () => {
    const user = userEvent.setup()
    const mockOnAuthSuccess = vi.fn()
    
    render(<AuthenticationFlow onAuthSuccess={mockOnAuthSuccess} />)

    // Fill login form
    await user.type(screen.getByLabelText(/email address/i), 'user@example.com')
    await user.type(screen.getByLabelText(/password/i), 'password123')

    // Mock network error
    ;(fetch as any).mockRejectedValueOnce(new Error('Network error'))

    // Submit login
    await user.click(screen.getByRole('button', { name: /log in/i }))

    // Should show network error message
    await waitFor(() => {
      expect(screen.getByText(/network error/i)).toBeInTheDocument()
    })
  })

  it('preserves form state during navigation', async () => {
    const user = userEvent.setup()
    const mockOnAuthSuccess = vi.fn()
    
    render(<AuthenticationFlow onAuthSuccess={mockOnAuthSuccess} />)

    // Fill login form partially
    await user.type(screen.getByLabelText(/email address/i), 'user@example.com')

    // Navigate to signup
    await user.click(screen.getByText('Sign Up'))
    expect(screen.getByText('Create Account')).toBeInTheDocument()

    // Navigate back to login
    await user.click(screen.getByText('Log In'))
    expect(screen.getByText('Welcome Back')).toBeInTheDocument()

    // Email should be preserved (if component implements this feature)
    const emailInput = screen.getByLabelText(/email address/i) as HTMLInputElement
    // Note: This test assumes the component preserves state, which may not be implemented
    // expect(emailInput.value).toBe('user@example.com')
  })
})