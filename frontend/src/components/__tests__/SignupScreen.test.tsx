import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import SignupScreen from '../SignupScreen'

// Mock fetch
global.fetch = jest.fn()

describe('SignupScreen', () => {
  const mockOnSignupSuccess = jest.fn()
  const mockOnNavigateToLogin = jest.fn()

  beforeEach(() => {
    jest.clearAllMocks()
    ;(fetch as jest.Mock).mockClear()
  })

  it('renders signup form with all required fields', () => {
    render(
      <SignupScreen 
        onSignupSuccess={mockOnSignupSuccess} 
        onNavigateToLogin={mockOnNavigateToLogin} 
      />
    )

    expect(screen.getByText('Chat & Shop')).toBeInTheDocument()
    expect(screen.getByText('Create Account')).toBeInTheDocument()
    expect(screen.getByLabelText(/email address/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/^password$/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/confirm password/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/tenant id/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /create account/i })).toBeInTheDocument()
  })

  it('validates password strength', async () => {
    const user = userEvent.setup()
    render(
      <SignupScreen 
        onSignupSuccess={mockOnSignupSuccess} 
        onNavigateToLogin={mockOnNavigateToLogin} 
      />
    )

    const passwordInput = screen.getByLabelText(/^password$/i)
    
    await user.type(passwordInput, 'short')
    expect(screen.getByText('Password must be at least 8 characters')).toBeInTheDocument()

    await user.clear(passwordInput)
    await user.type(passwordInput, 'validpassword123')
    expect(screen.getByText('✓ Password meets requirements')).toBeInTheDocument()
  })

  it('validates password confirmation', async () => {
    const user = userEvent.setup()
    render(
      <SignupScreen 
        onSignupSuccess={mockOnSignupSuccess} 
        onNavigateToLogin={mockOnNavigateToLogin} 
      />
    )

    const passwordInput = screen.getByLabelText(/^password$/i)
    const confirmPasswordInput = screen.getByLabelText(/confirm password/i)
    
    await user.type(passwordInput, 'password123')
    await user.type(confirmPasswordInput, 'different123')
    expect(screen.getByText('Passwords don\'t match')).toBeInTheDocument()

    await user.clear(confirmPasswordInput)
    await user.type(confirmPasswordInput, 'password123')
    expect(screen.getByText('✓ Passwords match')).toBeInTheDocument()
  })

  it('calls onNavigateToLogin when login link is clicked', async () => {
    const user = userEvent.setup()
    render(
      <SignupScreen 
        onSignupSuccess={mockOnSignupSuccess} 
        onNavigateToLogin={mockOnNavigateToLogin} 
      />
    )

    const loginLink = screen.getByText('Log In')
    await user.click(loginLink)

    expect(mockOnNavigateToLogin).toHaveBeenCalledTimes(1)
  })

  it('submits form with valid data', async () => {
    const user = userEvent.setup()
    const mockResponse = { 
      ok: true, 
      json: () => Promise.resolve({ user_id: 'test-user-id' }) 
    }
    ;(fetch as jest.Mock).mockResolvedValueOnce(mockResponse)

    render(
      <SignupScreen 
        onSignupSuccess={mockOnSignupSuccess} 
        onNavigateToLogin={mockOnNavigateToLogin} 
      />
    )

    await user.type(screen.getByLabelText(/email address/i), 'test@example.com')
    await user.type(screen.getByLabelText(/^password$/i), 'password123')
    await user.type(screen.getByLabelText(/confirm password/i), 'password123')
    await user.click(screen.getByRole('button', { name: /create account/i }))

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith('/api/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: 'test@example.com',
          password: 'password123',
          confirm_password: 'password123',
          tenant_id: 'default'
        })
      })
    })
  })

  it('disables submit button when form is invalid', () => {
    render(
      <SignupScreen 
        onSignupSuccess={mockOnSignupSuccess} 
        onNavigateToLogin={mockOnNavigateToLogin} 
      />
    )

    const submitButton = screen.getByRole('button', { name: /create account/i })
    expect(submitButton).toBeDisabled()
  })
})