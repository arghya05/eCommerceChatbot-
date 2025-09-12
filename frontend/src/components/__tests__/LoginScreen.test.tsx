import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import LoginScreen from '../LoginScreen'

// Mock fetch
global.fetch = jest.fn()

describe('LoginScreen', () => {
  const mockOnLoginSuccess = jest.fn()
  const mockOnNavigateToSignup = jest.fn()

  beforeEach(() => {
    jest.clearAllMocks()
    ;(fetch as jest.Mock).mockClear()
  })

  it('renders login form with all required fields', () => {
    render(
      <LoginScreen 
        onLoginSuccess={mockOnLoginSuccess} 
        onNavigateToSignup={mockOnNavigateToSignup} 
      />
    )

    expect(screen.getByText('Chat & Shop')).toBeInTheDocument()
    expect(screen.getByText('Welcome Back')).toBeInTheDocument()
    expect(screen.getByLabelText(/email address/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/tenant id/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /log in/i })).toBeInTheDocument()
  })

  it('validates email format in real-time', async () => {
    const user = userEvent.setup()
    render(
      <LoginScreen 
        onLoginSuccess={mockOnLoginSuccess} 
        onNavigateToSignup={mockOnNavigateToSignup} 
      />
    )

    const emailInput = screen.getByLabelText(/email address/i)
    
    await user.type(emailInput, 'invalid-email')
    expect(screen.getByText('Invalid email format')).toBeInTheDocument()

    await user.clear(emailInput)
    await user.type(emailInput, 'valid@email.com')
    expect(screen.queryByText('Invalid email format')).not.toBeInTheDocument()
  })

  it('validates required fields', async () => {
    const user = userEvent.setup()
    render(
      <LoginScreen 
        onLoginSuccess={mockOnLoginSuccess} 
        onNavigateToSignup={mockOnNavigateToSignup} 
      />
    )

    const submitButton = screen.getByRole('button', { name: /log in/i })
    await user.click(submitButton)

    expect(screen.getByText('Email is required')).toBeInTheDocument()
    expect(screen.getByText('Password is required')).toBeInTheDocument()
  })

  it('calls onNavigateToSignup when signup link is clicked', async () => {
    const user = userEvent.setup()
    render(
      <LoginScreen 
        onLoginSuccess={mockOnLoginSuccess} 
        onNavigateToSignup={mockOnNavigateToSignup} 
      />
    )

    const signupLink = screen.getByText('Sign Up')
    await user.click(signupLink)

    expect(mockOnNavigateToSignup).toHaveBeenCalledTimes(1)
  })

  it('submits form with valid data', async () => {
    const user = userEvent.setup()
    const mockResponse = { ok: true, json: () => Promise.resolve({ success: true }) }
    ;(fetch as jest.Mock).mockResolvedValueOnce(mockResponse)

    render(
      <LoginScreen 
        onLoginSuccess={mockOnLoginSuccess} 
        onNavigateToSignup={mockOnNavigateToSignup} 
      />
    )

    await user.type(screen.getByLabelText(/email address/i), 'test@example.com')
    await user.type(screen.getByLabelText(/password/i), 'password123')
    await user.click(screen.getByRole('button', { name: /log in/i }))

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: 'test@example.com',
          password: 'password123',
          tenant_id: 'default'
        })
      })
    })
  })
})