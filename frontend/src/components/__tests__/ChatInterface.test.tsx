import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ChatInterface from '../ChatInterface'
import { Message } from '@/types/chat'

describe('ChatInterface', () => {
  const mockOnSendMessage = vi.fn()
  const mockOnVoiceInput = vi.fn()
  const mockOnClarificationResponse = vi.fn()

  const defaultProps = {
    messages: [],
    onSendMessage: mockOnSendMessage,
    onVoiceInput: mockOnVoiceInput,
    onClarificationResponse: mockOnClarificationResponse,
    isLoading: false,
    isConnected: true,
    error: null
  }

  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('rendering', () => {
    it('should render the chat interface', () => {
      render(<ChatInterface {...defaultProps} />)
      
      expect(screen.getByText('E-commerce Assistant')).toBeInTheDocument()
      expect(screen.getByPlaceholderText('Ask about products...')).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /send/i })).toBeInTheDocument()
    })

    it('should show welcome message when no messages', () => {
      render(<ChatInterface {...defaultProps} />)
      
      expect(screen.getByText(/Welcome to your E-commerce Assistant/)).toBeInTheDocument()
      expect(screen.getByText(/Ask me about products/)).toBeInTheDocument()
    })

    it('should display connection status', () => {
      render(<ChatInterface {...defaultProps} isConnected={false} />)
      
      expect(screen.getByText('Disconnected')).toBeInTheDocument()
      expect(screen.getByRole('status')).toHaveClass('bg-red-500')
    })
  })

  describe('message display', () => {
    const mockMessages: Message[] = [
      {
        id: '1',
        content: 'Hello',
        role: 'user',
        timestamp: new Date('2024-01-01T10:00:00Z')
      },
      {
        id: '2',
        content: 'Hi there! How can I help you?',
        role: 'assistant',
        timestamp: new Date('2024-01-01T10:00:01Z')
      }
    ]

    it('should display messages correctly', () => {
      render(<ChatInterface {...defaultProps} messages={mockMessages} />)
      
      expect(screen.getByText('Hello')).toBeInTheDocument()
      expect(screen.getByText('Hi there! How can I help you?')).toBeInTheDocument()
    })

    it('should show timestamps', () => {
      render(<ChatInterface {...defaultProps} messages={mockMessages} />)
      
      // The timestamps will be formatted based on the current locale
      // Just check that timestamp elements exist
      const timestamps = screen.getAllByText(/\d{1,2}:\d{2}\s?(AM|PM)/i)
      expect(timestamps).toHaveLength(2)
    })

    it('should display products when present', () => {
      const messagesWithProducts: Message[] = [
        {
          id: '1',
          content: 'Here are some products:',
          role: 'assistant',
          timestamp: new Date(),
          products: [
            {
              id: '1',
              name: 'Test Product',
              description: 'A test product',
              image_url: 'test.jpg',
              size: ['M'],
              color: ['blue'],
              style: 'casual'
            }
          ]
        }
      ]

      render(<ChatInterface {...defaultProps} messages={messagesWithProducts} />)
      
      expect(screen.getByText('Recommended Products (1)')).toBeInTheDocument()
      expect(screen.getByText('Test Product')).toBeInTheDocument()
    })

    it('should display clarification questions when present', () => {
      const messagesWithClarification: Message[] = [
        {
          id: '1',
          content: 'I need to ask you a clarifying question.',
          role: 'assistant',
          timestamp: new Date(),
          clarificationQuestion: {
            question: 'What type of occasion are you shopping for?',
            options: ['Wedding', 'Business meeting', 'Casual outing'],
            originalQuery: 'I need something nice',
            conversationId: 'conv_123'
          }
        }
      ]

      render(<ChatInterface {...defaultProps} messages={messagesWithClarification} />)
      
      expect(screen.getByText('I need to ask you a clarifying question.')).toBeInTheDocument()
      expect(screen.getByText('What type of occasion are you shopping for?')).toBeInTheDocument()
      expect(screen.getByText('Quick responses:')).toBeInTheDocument()
      expect(screen.getByText('Wedding')).toBeInTheDocument()
      expect(screen.getByText('Business meeting')).toBeInTheDocument()
      expect(screen.getByText('Casual outing')).toBeInTheDocument()
    })
  })

  describe('message input', () => {
    it('should handle text input', async () => {
      const user = userEvent.setup()
      render(<ChatInterface {...defaultProps} />)
      
      const input = screen.getByPlaceholderText('Ask about products...')
      await user.type(input, 'test message')
      
      expect(input).toHaveValue('test message')
    })

    it('should send message on form submit', async () => {
      const user = userEvent.setup()
      render(<ChatInterface {...defaultProps} />)
      
      const input = screen.getByPlaceholderText('Ask about products...')
      const sendButton = screen.getByRole('button', { name: /send/i })
      
      await user.type(input, 'test message')
      await user.click(sendButton)
      
      expect(mockOnSendMessage).toHaveBeenCalledWith('test message')
      expect(input).toHaveValue('')
    })

    it('should send message on Enter key', async () => {
      const user = userEvent.setup()
      render(<ChatInterface {...defaultProps} />)
      
      const input = screen.getByPlaceholderText('Ask about products...')
      
      await user.type(input, 'test message')
      await user.keyboard('{Enter}')
      
      expect(mockOnSendMessage).toHaveBeenCalledWith('test message')
    })

    it('should not send empty messages', async () => {
      const user = userEvent.setup()
      render(<ChatInterface {...defaultProps} />)
      
      const sendButton = screen.getByRole('button', { name: /send/i })
      await user.click(sendButton)
      
      expect(mockOnSendMessage).not.toHaveBeenCalled()
    })

    it('should trim whitespace from messages', async () => {
      const user = userEvent.setup()
      render(<ChatInterface {...defaultProps} />)
      
      const input = screen.getByPlaceholderText('Ask about products...')
      const sendButton = screen.getByRole('button', { name: /send/i })
      
      await user.type(input, '  test message  ')
      await user.click(sendButton)
      
      expect(mockOnSendMessage).toHaveBeenCalledWith('test message')
    })
  })

  describe('loading states', () => {
    it('should show loading indicator when loading', () => {
      render(<ChatInterface {...defaultProps} isLoading={true} />)
      
      expect(screen.getByText('Assistant is thinking...')).toBeInTheDocument()
      expect(screen.getAllByRole('status')).toHaveLength(4) // 3 dots + connection status
    })

    it('should disable input when loading', () => {
      render(<ChatInterface {...defaultProps} isLoading={true} />)
      
      const input = screen.getByPlaceholderText('Ask about products...')
      const sendButton = screen.getByRole('button', { name: /send/i })
      
      expect(input).toBeDisabled()
      expect(sendButton).toBeDisabled()
    })

    it('should disable input when disconnected', () => {
      render(<ChatInterface {...defaultProps} isConnected={false} />)
      
      const input = screen.getByPlaceholderText('Ask about products...')
      const sendButton = screen.getByRole('button', { name: /send/i })
      
      expect(input).toBeDisabled()
      expect(sendButton).toBeDisabled()
    })
  })

  describe('voice input', () => {
    it('should have voice input button', () => {
      render(<ChatInterface {...defaultProps} />)
      
      // In test environment, MediaRecorder is not supported, so button shows as disabled
      const voiceButton = screen.getByRole('button', { name: /audio recording/i })
      expect(voiceButton).toBeInTheDocument()
      expect(voiceButton).toHaveTextContent('🎤')
    })

    it('should show unsupported message when MediaRecorder is not available', () => {
      render(<ChatInterface {...defaultProps} />)
      
      const voiceButton = screen.getByRole('button', { name: /audio recording not supported/i })
      expect(voiceButton).toBeDisabled()
      expect(voiceButton).toHaveAttribute('title', 'Audio recording not supported in this browser')
    })
  })

  describe('clarification handling', () => {
    const messagesWithClarification: Message[] = [
      {
        id: '1',
        content: 'What type of occasion are you shopping for?',
        role: 'assistant',
        timestamp: new Date(),
        clarificationQuestion: {
          question: 'What type of occasion are you shopping for?',
          options: ['Wedding', 'Business meeting', 'Casual outing'],
          originalQuery: 'I need something nice',
          conversationId: 'conv_123'
        }
      }
    ]

    it('should handle clarification option selection', async () => {
      const user = userEvent.setup()
      render(<ChatInterface {...defaultProps} messages={messagesWithClarification} />)
      
      const weddingOption = screen.getByText('Wedding')
      await user.click(weddingOption)
      
      expect(mockOnClarificationResponse).toHaveBeenCalledWith(
        'I need something nice',
        'Wedding',
        'conv_123'
      )
    })

    it('should handle custom clarification response', async () => {
      const user = userEvent.setup()
      render(<ChatInterface {...defaultProps} messages={messagesWithClarification} />)
      
      const input = screen.getByPlaceholderText('Or type your own response...')
      const sendButtons = screen.getAllByText('Send')
      const clarificationSendButton = sendButtons.find(button => 
        button.closest('form')?.querySelector('input[placeholder="Or type your own response..."]')
      )
      
      await user.type(input, 'Birthday party')
      await user.click(clarificationSendButton!)
      
      expect(mockOnClarificationResponse).toHaveBeenCalledWith(
        'I need something nice',
        'Birthday party',
        'conv_123'
      )
    })

    it('should disable clarification inputs when loading', () => {
      render(<ChatInterface {...defaultProps} messages={messagesWithClarification} isLoading={true} />)
      
      const weddingOption = screen.getByText('Wedding')
      const input = screen.getByPlaceholderText('Or type your own response...')
      const sendButtons = screen.getAllByText('Send')
      const clarificationSendButton = sendButtons.find(button => 
        button.closest('form')?.querySelector('input[placeholder="Or type your own response..."]')
      )
      
      expect(weddingOption).toBeDisabled()
      expect(input).toBeDisabled()
      expect(clarificationSendButton).toBeDisabled()
    })
  })

  describe('accessibility', () => {
    it('should have proper ARIA labels', () => {
      render(<ChatInterface {...defaultProps} />)
      
      expect(screen.getByRole('textbox')).toHaveAttribute('placeholder', 'Ask about products...')
      expect(screen.getByRole('button', { name: /send/i })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /audio recording/i })).toBeInTheDocument()
    })

    it('should support keyboard navigation', async () => {
      const user = userEvent.setup()
      render(<ChatInterface {...defaultProps} />)
      
      const input = screen.getByPlaceholderText('Ask about products...')
      
      // First, type something to enable the send button
      await user.type(input, 'test')
      
      // Tab navigation skips disabled elements, so it goes directly to send button
      await user.tab()
      expect(screen.getByRole('button', { name: /send/i })).toHaveFocus()
      
      // Verify the audio button exists but is disabled (not focusable)
      const audioButton = screen.getByRole('button', { name: /audio recording/i })
      expect(audioButton).toBeDisabled()
    })
  })
})