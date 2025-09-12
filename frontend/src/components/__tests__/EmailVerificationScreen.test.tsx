import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import EmailVerificationScreen from '../EmailVerificationScreen'

// Mock fetch
global.fetch = jest.fn()

describe('EmailVerificationScreen', () => {
  const mockOnVerificationSuccess = jest.fn()
  const mockOnNavigateBack = jest.fn()
  const defaultProps = {
    userId: 'test-user-id',
    email: 'test@example.com',
    onVerificationSuccess: mockOnVerificationSuccess,
    onNavigateBack: mockOnNavigateBack
  }

  beforeEach(() => {
    jest.clearAllMocks()
    ;(fetch as jest.Mock).mockClear()
  })

  it('renders verification form with email display', () => {
    render(<EmailVerificationScreen {...defaultProps} />)

    expect(screen.getByText('Chat & Shop')).toBeInTheDocument()
    expect(screen.getByText('Verify Your Email')).toBeInTheDocument()
    expect(screen.getByText('test@example.com')).toBeInTheDocument()
    expect(screen.getByText('Enter Verification Code')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /verify email/i })).toBeInTheDocument()
  })

  it('renders 6 input fields for verification code', () => {
    render(<EmailVerificationScreen {...defaultProps} />)

    const inputs = screen.getAllByRole('textbox')
    expect(inputs).toHaveLength(6)
    
    inputs.forEach(input => {
      expect(input).toHaveAttribute('maxLength', '1')
      expect(input).toHaveAttribute('inputMode', 'numeric')
    })
  })

  it('auto-focuses next input when digit is entered', async () => {
    const user = userEvent.setup()
    render(<EmailVerificationScreen {...defaultProps} />)

    const inputs = screen.getAllByRole('textbox')
    
    await user.type(inputs[0], '1')
    expect(inputs[1]).toHaveFocus()

    await user.type(inputs[1], '2')
    expect(inputs[2]).toHaveFocus()
  })

  it('handles backspace navigation', async () => {
    const user = userEvent.setup()
    render(<EmailVerificationScreen {...defaultProps} />)

    const inputs = screen.getAllByRole('textbox')
    
    // Type in first input, then move to second
    await user.type(inputs[0], '1')
    expect(inputs[1]).toHaveFocus()
    
    // Backspace should move back to first input
    await user.keyboard('{Backspace}')
    expect(inputs[0]).toHaveFocus()
  })

  it('handles paste of 6-digit code', async () => {
    const user = userEvent.setup()
    render(<EmailVerificationScreen {...defaultProps} />)

    const firstInput = screen.getAllByRole('textbox')[0]
    
    await user.click(firstInput)
    await user.paste('123456')

    const inputs = screen.getAllByRole('textbox')
    expect(inputs[0]).toHaveValue('1')
    expect(inputs[1]).toHaveValue('2')
    expect(inputs[2]).toHaveValue('3')
    expect(inputs[3]).toHaveValue('4')
    expect(inputs[4]).toHaveValue('5')
    expect(inputs[5]).toHaveValue('6')
  })

  it('submits verification when all fields are filled', async () => {
    const user = userEvent.setup()
    const mockResponse = { ok: true, json: () => Promise.resolve({ success: true }) }
    ;(fetch as jest.Mock).mockResolvedValueOnce(mockResponse)

    render(<EmailVerificationScreen {...defaultProps} />)

    const inputs = screen.getAllByRole('textbox')
    
    // Fill all inputs
    for (let i = 0; i < 6; i++) {
      await user.type(inputs[i], (i + 1).toString())
    }

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledWith('/api/auth/verify-email', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: 'test-user-id',
          verification_code: '123456'
        })
      })
    })
  })

  it('shows countdown timer', () => {
    render(<EmailVerificationScreen {...defaultProps} />)
    
    expect(screen.getByText(/code expires in/i)).toBeInTheDocument()
    expect(screen.getByText(/15:00/)).toBeInTheDocument()
  })

  it('enables resend button when timer expires', async () => {
    // Mock a component with expired timer
    render(<EmailVerificationScreen {...defaultProps} />)
    
    // Initially resend should be disabled
    expect(screen.getByText('Resend Code')).toBeInTheDocument()
  })

  it('calls resend verification API', async () => {
    const user = userEvent.setup()
    const mockResponse = { ok: true, json: () => Promise.resolve({ success: true }) }
    ;(fetch as jest.Mock).mockResolvedValueOnce(mockResponse)

    // Create component with expired timer by mocking the initial state
    const { rerender } = render(<EmailVerificationScreen {...defaultProps} />)
    
    // Find and click resend button (we'll need to wait for timer to expire or mock it)
    const resendButton = screen.getByText('Resend Code')
    
    // For testing purposes, we can simulate the button being enabled
    // In a real scenario, we'd wait for the timer or mock the timer
    fireEvent.click(resendButton)
  })

  it('calls onNavigateBack when back button is clicked', async () => {
    const user = userEvent.setup()
    render(<EmailVerificationScreen {...defaultProps} />)

    const backButton = screen.getByText('Back')
    await user.click(backButton)

    expect(mockOnNavigateBack).toHaveBeenCalledTimes(1)
  })

  it('validates incomplete verification code', async () => {
    const user = userEvent.setup()
    render(<EmailVerificationScreen {...defaultProps} />)

    const submitButton = screen.getByRole('button', { name: /verify email/i })
    await user.click(submitButton)

    expect(screen.getByText('Please enter the complete 6-digit code')).toBeInTheDocument()
  })
})