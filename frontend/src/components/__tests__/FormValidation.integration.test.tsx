/**
 * Integration tests for form validation across authentication components.
 * Tests validation logic, error handling, and user experience.
 */
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi, describe, it, expect, beforeEach } from 'vitest'
import LoginScreen from '../LoginScreen'
import SignupScreen from '../SignupScreen'
import EmailVerificationScreen from '../EmailVerificationScreen'

// Mock fetch
global.fetch = vi.fn()

describe('Form Validation Integration', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    ;(fetch as any).mockClear()
  })

  describe('LoginScreen Validation', () => {
    const mockProps = {
      onLoginSuccess: vi.fn(),
      onNavigateToSignup: vi.fn()
    }

    it('validates email format in real-time', async () => {
      const user = userEvent.setup()
      render(<LoginScreen {...mockProps} />)

      const emailInput = screen.getByLabelText(/email address/i)

      // Test invalid email formats
      const invalidEmails = [
        'invalid',
        'invalid@',
        '@invalid.com',
        'invalid.com',
        'invalid@.com',
        'invalid@com.',
        'invalid..email@test.com'
      ]

      for (const email of invalidEmails) {
        await user.clear(emailInput)
        await user.type(emailInput, email)
        expect(screen.getByText('Invalid email format')).toBeInTheDocument()
      }

      // Test valid email formats
      const validEmails = [
        'test@example.com',
        'user.name@domain.co.uk',
        'user+tag@example.org',
        'user123@test-domain.com'
      ]

      for (const email of validEmails) {
        await user.clear(emailInput)
        await user.type(emailInput, email)
        expect(screen.queryByText('Invalid email format')).not.toBeInTheDocument()
      }
    })

    it('validates required fields on submit', async () => {
      const user = userEvent.setup()
      render(<LoginScreen {...mockProps} />)

      const submitButton = screen.getByRole('button', { name: /log in/i })

      // Submit empty form
      await user.click(submitButton)

      expect(screen.getByText('Email is required')).toBeInTheDocument()
      expect(screen.getByText('Password is required')).toBeInTheDocument()

      // Fill email only
      await user.type(screen.getByLabelText(/email address/i), 'test@example.com')
      await user.click(submitButton)

      expect(screen.queryByText('Email is required')).not.toBeInTheDocument()
      expect(screen.getByText('Password is required')).toBeInTheDocument()

      // Fill password only (clear email first)
      await user.clear(screen.getByLabelText(/email address/i))
      await user.type(screen.getByLabelText(/password/i), 'password123')
      await user.click(submitButton)

      expect(screen.getByText('Email is required')).toBeInTheDocument()
      expect(screen.queryByText('Password is required')).not.toBeInTheDocument()
    })

    it('prevents submission with invalid data', async () => {
      const user = userEvent.setup()
      render(<LoginScreen {...mockProps} />)

      // Fill with invalid email
      await user.type(screen.getByLabelText(/email address/i), 'invalid-email')
      await user.type(screen.getByLabelText(/password/i), 'password123')

      const submitButton = screen.getByRole('button', { name: /log in/i })
      await user.click(submitButton)

      // Should not make API call with invalid data
      expect(fetch).not.toHaveBeenCalled()
      expect(screen.getByText('Invalid email format')).toBeInTheDocument()
    })

    it('handles API validation errors', async () => {
      const user = userEvent.setup()
      render(<LoginScreen {...mockProps} />)

      // Fill valid form
      await user.type(screen.getByLabelText(/email address/i), 'test@example.com')
      await user.type(screen.getByLabelText(/password/i), 'password123')

      // Mock API error response
      const mockErrorResponse = {
        ok: false,
        status: 400,
        json: () => Promise.resolve({
          error_code: 'VALIDATION_ERROR',
          message: 'Validation failed',
          field_errors: {
            email: ['Email not found'],
            password: ['Password is incorrect']
          }
        })
      }
      ;(fetch as any).mockResolvedValueOnce(mockErrorResponse)

      await user.click(screen.getByRole('button', { name: /log in/i }))

      await waitFor(() => {
        expect(screen.getByText('Email not found')).toBeInTheDocument()
        expect(screen.getByText('Password is incorrect')).toBeInTheDocument()
      })
    })
  })

  describe('SignupScreen Validation', () => {
    const mockProps = {
      onSignupSuccess: vi.fn(),
      onNavigateToLogin: vi.fn()
    }

    it('validates password strength requirements', async () => {
      const user = userEvent.setup()
      render(<SignupScreen {...mockProps} />)

      const passwordInput = screen.getByLabelText(/^password$/i)

      // Test weak passwords
      const weakPasswords = [
        { password: 'short', error: 'Password must be at least 8 characters' },
        { password: '1234567', error: 'Password must be at least 8 characters' },
      ]

      for (const { password, error } of weakPasswords) {
        await user.clear(passwordInput)
        await user.type(passwordInput, password)
        expect(screen.getByText(error)).toBeInTheDocument()
      }

      // Test acceptable passwords (meets minimum 8 character requirement)
      const acceptablePasswords = [
        'password123',
        'abcdefgh',
        'Password1',
        'MySecurePass123!'
      ]

      for (const password of acceptablePasswords) {
        await user.clear(passwordInput)
        await user.type(passwordInput, password)
        expect(screen.getByText('✓ Password meets requirements')).toBeInTheDocument()
      }
    })

    it('validates password confirmation matching', async () => {
      const user = userEvent.setup()
      render(<SignupScreen {...mockProps} />)

      const passwordInput = screen.getByLabelText(/^password$/i)
      const confirmInput = screen.getByLabelText(/confirm password/i)

      // Set password
      await user.type(passwordInput, 'password123')

      // Test non-matching confirmation
      await user.type(confirmInput, 'different123')
      expect(screen.getByText('Passwords don\'t match')).toBeInTheDocument()

      // Test matching confirmation
      await user.clear(confirmInput)
      await user.type(confirmInput, 'password123')
      expect(screen.getByText('✓ Passwords match')).toBeInTheDocument()
    })

    it('validates all required fields', async () => {
      const user = userEvent.setup()
      render(<SignupScreen {...mockProps} />)

      const submitButton = screen.getByRole('button', { name: /create account/i })

      // Submit empty form
      await user.click(submitButton)

      expect(screen.getByText('Email is required')).toBeInTheDocument()
      expect(screen.getByText('Password is required')).toBeInTheDocument()
      expect(screen.getByText('Please confirm your password')).toBeInTheDocument()
    })

    it('disables submit button when form is invalid', async () => {
      const user = userEvent.setup()
      render(<SignupScreen {...mockProps} />)

      const submitButton = screen.getByRole('button', { name: /create account/i })

      // Initially disabled
      expect(submitButton).toBeDisabled()

      // Fill email only
      await user.type(screen.getByLabelText(/email address/i), 'test@example.com')
      expect(submitButton).toBeDisabled()

      // Add password
      await user.type(screen.getByLabelText(/^password$/i), 'password123')
      expect(submitButton).toBeDisabled()

      // Add matching confirmation
      await user.type(screen.getByLabelText(/confirm password/i), 'password123')
      expect(submitButton).not.toBeDisabled()

      // Make passwords not match
      await user.clear(screen.getByLabelText(/confirm password/i))
      await user.type(screen.getByLabelText(/confirm password/i), 'different')
      expect(submitButton).toBeDisabled()
    })

    it('handles complex validation scenarios', async () => {
      const user = userEvent.setup()
      render(<SignupScreen {...mockProps} />)

      const emailInput = screen.getByLabelText(/email address/i)
      const passwordInput = screen.getByLabelText(/^password$/i)
      const confirmInput = screen.getByLabelText(/confirm password/i)

      // Invalid email + weak password + non-matching confirmation
      await user.type(emailInput, 'invalid-email')
      await user.type(passwordInput, 'weak')
      await user.type(confirmInput, 'different')

      expect(screen.getByText('Invalid email format')).toBeInTheDocument()
      expect(screen.getByText('Password must be at least 8 characters')).toBeInTheDocument()
      expect(screen.getByText('Passwords don\'t match')).toBeInTheDocument()

      // Fix email
      await user.clear(emailInput)
      await user.type(emailInput, 'test@example.com')
      expect(screen.queryByText('Invalid email format')).not.toBeInTheDocument()

      // Fix password
      await user.clear(passwordInput)
      await user.type(passwordInput, 'strongpassword123')
      expect(screen.queryByText('Password must be at least 8 characters')).not.toBeInTheDocument()

      // Fix confirmation
      await user.clear(confirmInput)
      await user.type(confirmInput, 'strongpassword123')
      expect(screen.queryByText('Passwords don\'t match')).not.toBeInTheDocument()
      expect(screen.getByText('✓ Passwords match')).toBeInTheDocument()
    })
  })

  describe('EmailVerificationScreen Validation', () => {
    const mockProps = {
      userId: 'user123',
      email: 'test@example.com',
      onVerificationSuccess: vi.fn(),
      onNavigateBack: vi.fn()
    }

    it('validates verification code format', async () => {
      const user = userEvent.setup()
      render(<EmailVerificationScreen {...mockProps} />)

      const inputs = screen.getAllByRole('textbox')

      // Test non-numeric input
      await user.type(inputs[0], 'a')
      expect(inputs[0]).toHaveValue('')

      // Test numeric input
      await user.type(inputs[0], '1')
      expect(inputs[0]).toHaveValue('1')

      // Test multiple characters (should only accept one)
      await user.type(inputs[1], '23')
      expect(inputs[1]).toHaveValue('2')
    })

    it('validates complete code before submission', async () => {
      const user = userEvent.setup()
      render(<EmailVerificationScreen {...mockProps} />)

      const submitButton = screen.getByRole('button', { name: /verify email/i })

      // Submit with incomplete code
      const inputs = screen.getAllByRole('textbox')
      await user.type(inputs[0], '1')
      await user.type(inputs[1], '2')
      await user.type(inputs[2], '3')
      // Leave last 3 inputs empty

      await user.click(submitButton)

      expect(screen.getByText('Please enter the complete 6-digit code')).toBeInTheDocument()
      expect(fetch).not.toHaveBeenCalled()
    })

    it('handles paste validation', async () => {
      const user = userEvent.setup()
      render(<EmailVerificationScreen {...mockProps} />)

      const firstInput = screen.getAllByRole('textbox')[0]

      // Test valid 6-digit paste
      await user.click(firstInput)
      await user.paste('123456')

      const inputs = screen.getAllByRole('textbox')
      expect(inputs[0]).toHaveValue('1')
      expect(inputs[1]).toHaveValue('2')
      expect(inputs[2]).toHaveValue('3')
      expect(inputs[3]).toHaveValue('4')
      expect(inputs[4]).toHaveValue('5')
      expect(inputs[5]).toHaveValue('6')

      // Test invalid paste (non-numeric)
      await user.clear(firstInput)
      await user.paste('abc123')
      
      // Should only accept numeric characters
      expect(inputs[0]).toHaveValue('1')
      expect(inputs[1]).toHaveValue('2')
      expect(inputs[2]).toHaveValue('3')
      expect(inputs[3]).toHaveValue('')
      expect(inputs[4]).toHaveValue('')
      expect(inputs[5]).toHaveValue('')
    })

    it('handles API validation errors', async () => {
      const user = userEvent.setup()
      render(<EmailVerificationScreen {...mockProps} />)

      // Fill complete code
      const inputs = screen.getAllByRole('textbox')
      for (let i = 0; i < 6; i++) {
        await user.type(inputs[i], (i + 1).toString())
      }

      // Mock API error
      const mockErrorResponse = {
        ok: false,
        status: 400,
        json: () => Promise.resolve({
          error_code: 'INVALID_CODE',
          message: 'Invalid verification code'
        })
      }
      ;(fetch as any).mockResolvedValueOnce(mockErrorResponse)

      await waitFor(() => {
        expect(screen.getByText(/invalid verification code/i)).toBeInTheDocument()
      })

      // Should allow retry
      expect(inputs[0]).toHaveValue('1')
    })
  })

  describe('Cross-Component Validation Consistency', () => {
    it('uses consistent email validation across components', async () => {
      const user = userEvent.setup()
      
      // Test login screen
      const { unmount: unmountLogin } = render(
        <LoginScreen onLoginSuccess={vi.fn()} onNavigateToSignup={vi.fn()} />
      )

      await user.type(screen.getByLabelText(/email address/i), 'invalid-email')
      expect(screen.getByText('Invalid email format')).toBeInTheDocument()

      unmountLogin()

      // Test signup screen
      render(
        <SignupScreen onSignupSuccess={vi.fn()} onNavigateToLogin={vi.fn()} />
      )

      await user.type(screen.getByLabelText(/email address/i), 'invalid-email')
      expect(screen.getByText('Invalid email format')).toBeInTheDocument()
    })

    it('provides consistent error messaging', async () => {
      const user = userEvent.setup()

      // Test required field messages are consistent
      const { unmount: unmountLogin } = render(
        <LoginScreen onLoginSuccess={vi.fn()} onNavigateToSignup={vi.fn()} />
      )

      await user.click(screen.getByRole('button', { name: /log in/i }))
      const loginEmailError = screen.getByText('Email is required')
      expect(loginEmailError).toBeInTheDocument()

      unmountLogin()

      render(
        <SignupScreen onSignupSuccess={vi.fn()} onNavigateToLogin={vi.fn()} />
      )

      await user.click(screen.getByRole('button', { name: /create account/i }))
      const signupEmailError = screen.getByText('Email is required')
      expect(signupEmailError).toBeInTheDocument()
    })
  })

  describe('Accessibility and User Experience', () => {
    it('focuses first invalid field on validation error', async () => {
      const user = userEvent.setup()
      render(<LoginScreen onLoginSuccess={vi.fn()} onNavigateToSignup={vi.fn()} />)

      // Submit empty form
      await user.click(screen.getByRole('button', { name: /log in/i }))

      // First invalid field (email) should be focused
      expect(screen.getByLabelText(/email address/i)).toHaveFocus()
    })

    it('provides real-time feedback without being intrusive', async () => {
      const user = userEvent.setup()
      render(<SignupScreen onSignupSuccess={vi.fn()} onNavigateToLogin={vi.fn()} />)

      const passwordInput = screen.getByLabelText(/^password$/i)

      // Should not show error immediately
      expect(screen.queryByText('Password must be at least 8 characters')).not.toBeInTheDocument()

      // Show error after user starts typing
      await user.type(passwordInput, 'short')
      expect(screen.getByText('Password must be at least 8 characters')).toBeInTheDocument()

      // Clear error when fixed
      await user.clear(passwordInput)
      await user.type(passwordInput, 'longenoughpassword')
      expect(screen.queryByText('Password must be at least 8 characters')).not.toBeInTheDocument()
    })

    it('maintains form state during validation', async () => {
      const user = userEvent.setup()
      render(<SignupScreen onSignupSuccess={vi.fn()} onNavigateToLogin={vi.fn()} />)

      // Fill form partially
      await user.type(screen.getByLabelText(/email address/i), 'test@example.com')
      await user.type(screen.getByLabelText(/^password$/i), 'password123')

      // Trigger validation error
      await user.type(screen.getByLabelText(/confirm password/i), 'different')

      // Original values should be preserved
      expect(screen.getByLabelText(/email address/i)).toHaveValue('test@example.com')
      expect(screen.getByLabelText(/^password$/i)).toHaveValue('password123')
    })
  })
})