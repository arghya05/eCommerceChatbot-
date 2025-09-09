import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { describe, it, expect, vi } from 'vitest'
import ClarificationQuestion from '../ClarificationQuestion'
import { ClarificationQuestion as ClarificationQuestionType } from '@/types/chat'

describe('ClarificationQuestion', () => {
  const mockClarification: ClarificationQuestionType = {
    question: 'What type of occasion are you shopping for?',
    options: ['Wedding', 'Business meeting', 'Casual outing', 'Party'],
    originalQuery: 'I need something nice',
    conversationId: 'conv_123'
  }

  const mockOnResponse = vi.fn()

  beforeEach(() => {
    mockOnResponse.mockClear()
  })

  it('renders clarification question correctly', () => {
    render(
      <ClarificationQuestion
        clarification={mockClarification}
        onResponse={mockOnResponse}
      />
    )

    expect(screen.getByText(mockClarification.question)).toBeInTheDocument()
    expect(screen.getByText('Quick responses:')).toBeInTheDocument()
    
    // Check that all options are rendered
    mockClarification.options!.forEach(option => {
      expect(screen.getByText(option)).toBeInTheDocument()
    })
    
    expect(screen.getByPlaceholderText('Or type your own response...')).toBeInTheDocument()
  })

  it('handles option click correctly', async () => {
    render(
      <ClarificationQuestion
        clarification={mockClarification}
        onResponse={mockOnResponse}
      />
    )

    const weddingOption = screen.getByText('Wedding')
    fireEvent.click(weddingOption)

    expect(mockOnResponse).toHaveBeenCalledWith('Wedding')
    expect(weddingOption).toHaveClass('bg-blue-500', 'text-white')
  })

  it('handles custom response submission', async () => {
    render(
      <ClarificationQuestion
        clarification={mockClarification}
        onResponse={mockOnResponse}
      />
    )

    const input = screen.getByPlaceholderText('Or type your own response...')
    const submitButton = screen.getByText('Send')

    fireEvent.change(input, { target: { value: 'Birthday party' } })
    fireEvent.click(submitButton)

    expect(mockOnResponse).toHaveBeenCalledWith('Birthday party')
    
    await waitFor(() => {
      expect(input).toHaveValue('')
    })
  })

  it('handles custom response with Enter key', async () => {
    render(
      <ClarificationQuestion
        clarification={mockClarification}
        onResponse={mockOnResponse}
      />
    )

    const input = screen.getByPlaceholderText('Or type your own response...')
    
    fireEvent.change(input, { target: { value: 'Anniversary dinner' } })
    fireEvent.submit(input.closest('form')!)

    expect(mockOnResponse).toHaveBeenCalledWith('Anniversary dinner')
  })

  it('does not submit empty custom response', () => {
    render(
      <ClarificationQuestion
        clarification={mockClarification}
        onResponse={mockOnResponse}
      />
    )

    const submitButton = screen.getByText('Send')
    expect(submitButton).toBeDisabled()

    fireEvent.click(submitButton)
    expect(mockOnResponse).not.toHaveBeenCalled()
  })

  it('renders without options correctly', () => {
    const clarificationWithoutOptions: ClarificationQuestionType = {
      question: 'Can you provide more details?',
      originalQuery: 'I need help',
      conversationId: 'conv_456'
    }

    render(
      <ClarificationQuestion
        clarification={clarificationWithoutOptions}
        onResponse={mockOnResponse}
      />
    )

    expect(screen.getByText('Can you provide more details?')).toBeInTheDocument()
    expect(screen.queryByText('Quick responses:')).not.toBeInTheDocument()
    expect(screen.getByPlaceholderText('Or type your own response...')).toBeInTheDocument()
  })

  it('disables all inputs when disabled prop is true', () => {
    render(
      <ClarificationQuestion
        clarification={mockClarification}
        onResponse={mockOnResponse}
        disabled={true}
      />
    )

    // Check that option buttons are disabled
    mockClarification.options!.forEach(option => {
      const button = screen.getByText(option)
      expect(button).toBeDisabled()
    })

    // Check that input and submit button are disabled
    const input = screen.getByPlaceholderText('Or type your own response...')
    const submitButton = screen.getByText('Send')
    
    expect(input).toBeDisabled()
    expect(submitButton).toBeDisabled()
  })

  it('trims whitespace from custom response', () => {
    render(
      <ClarificationQuestion
        clarification={mockClarification}
        onResponse={mockOnResponse}
      />
    )

    const input = screen.getByPlaceholderText('Or type your own response...')
    const submitButton = screen.getByText('Send')

    fireEvent.change(input, { target: { value: '  formal event  ' } })
    fireEvent.click(submitButton)

    expect(mockOnResponse).toHaveBeenCalledWith('formal event')
  })
})