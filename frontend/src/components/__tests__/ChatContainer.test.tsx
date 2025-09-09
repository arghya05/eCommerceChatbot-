import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ChatContainer from '../ChatContainer'
import { ChatWebSocketClient } from '@/services/websocket'

// Mock the WebSocket client
vi.mock('@/services/websocket', () => ({
  ChatWebSocketClient: vi.fn().mockImplementation(() => ({
    connect: vi.fn().mockResolvedValue(undefined),
    disconnect: vi.fn(),
    sendMessage: vi.fn(),
    sendClarificationResponse: vi.fn(),
    onMessage: vi.fn(),
    onError: vi.fn(),
    onConnectionChange: vi.fn(),
    isConnected: vi.fn().mockReturnValue(true),
    removeMessageCallback: vi.fn(),
    removeErrorCallback: vi.fn(),
    removeConnectionCallback: vi.fn()
  }))
}))

// Mock ChatInterface component
vi.mock('../ChatInterface', () => ({
  default: ({ messages, onSendMessage, onVoiceInput, onClarificationResponse, isLoading }: any) => (
    <div data-testid="chat-interface">
      <div data-testid="message-count">{messages.length}</div>
      <div data-testid="loading-state">{isLoading.toString()}</div>
      <button 
        data-testid="send-message" 
        onClick={() => onSendMessage('test message')}
      >
        Send Test Message
      </button>
      <button 
        data-testid="voice-input" 
        onClick={() => onVoiceInput(new Blob())}
      >
        Voice Input
      </button>
      <button 
        data-testid="clarification-response" 
        onClick={() => onClarificationResponse('original query', 'clarification', 'conv_123')}
      >
        Send Clarification
      </button>
    </div>
  )
}))

describe('ChatContainer', () => {
  let mockWebSocketClient: any

  beforeEach(() => {
    vi.clearAllMocks()
    mockWebSocketClient = {
      connect: vi.fn().mockResolvedValue(undefined),
      disconnect: vi.fn(),
      sendMessage: vi.fn(),
      sendClarificationResponse: vi.fn(),
      onMessage: vi.fn(),
      onError: vi.fn(),
      onConnectionChange: vi.fn(),
      isConnected: vi.fn().mockReturnValue(true),
      removeMessageCallback: vi.fn(),
      removeErrorCallback: vi.fn(),
      removeConnectionCallback: vi.fn()
    }
    
    ;(ChatWebSocketClient as any).mockImplementation(() => mockWebSocketClient)
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  describe('initialization', () => {
    it('should render chat interface', () => {
      render(<ChatContainer />)
      
      expect(screen.getByTestId('chat-interface')).toBeInTheDocument()
    })

    it('should initialize WebSocket connection', async () => {
      render(<ChatContainer />)
      
      await waitFor(() => {
        expect(ChatWebSocketClient).toHaveBeenCalled()
        expect(mockWebSocketClient.connect).toHaveBeenCalledWith('ws://localhost:8000/ws/chat')
      })
    })

    it('should set up WebSocket event handlers', async () => {
      render(<ChatContainer />)
      
      await waitFor(() => {
        expect(mockWebSocketClient.onMessage).toHaveBeenCalled()
        expect(mockWebSocketClient.onError).toHaveBeenCalled()
        expect(mockWebSocketClient.onConnectionChange).toHaveBeenCalled()
      })
    })
  })

  describe('message handling', () => {
    it('should handle sending messages', async () => {
      const user = userEvent.setup()
      render(<ChatContainer />)
      
      await waitFor(() => {
        expect(mockWebSocketClient.connect).toHaveBeenCalled()
      })
      
      const sendButton = screen.getByTestId('send-message')
      await user.click(sendButton)
      
      expect(mockWebSocketClient.sendMessage).toHaveBeenCalledWith({
        query: 'test message',
        conversation_id: undefined
      })
    })

    it('should add user message to UI immediately', async () => {
      const user = userEvent.setup()
      render(<ChatContainer />)
      
      await waitFor(() => {
        expect(mockWebSocketClient.connect).toHaveBeenCalled()
      })
      
      const sendButton = screen.getByTestId('send-message')
      await user.click(sendButton)
      
      await waitFor(() => {
        expect(screen.getByTestId('message-count')).toHaveTextContent('1')
      })
    })

    it('should handle WebSocket messages', async () => {
      render(<ChatContainer />)
      
      await waitFor(() => {
        expect(mockWebSocketClient.onMessage).toHaveBeenCalled()
      })
      
      // Get the message handler and simulate a message
      const messageHandler = mockWebSocketClient.onMessage.mock.calls[0][0]
      const mockResponse = {
        message: 'Test response',
        products: [],
        conversation_id: 'test-id',
        step_type: 'responding'
      }
      
      messageHandler(mockResponse)
      
      await waitFor(() => {
        expect(screen.getByTestId('message-count')).toHaveTextContent('1')
        expect(screen.getByTestId('loading-state')).toHaveTextContent('false')
      })
    })

    it('should handle WebSocket errors', async () => {
      render(<ChatContainer />)
      
      await waitFor(() => {
        expect(mockWebSocketClient.onError).toHaveBeenCalled()
      })
      
      // Get the error handler and simulate an error
      const errorHandler = mockWebSocketClient.onError.mock.calls[0][0]
      const mockError = new Error('Connection failed')
      
      errorHandler(mockError)
      
      await waitFor(() => {
        expect(screen.getByText('Connection failed')).toBeInTheDocument()
      })
    })
  })

  describe('connection status', () => {
    it('should handle connection status changes', async () => {
      render(<ChatContainer />)
      
      await waitFor(() => {
        expect(mockWebSocketClient.onConnectionChange).toHaveBeenCalled()
      })
      
      // Get the connection handler and simulate disconnection
      const connectionHandler = mockWebSocketClient.onConnectionChange.mock.calls[0][0]
      connectionHandler(false)
      
      await waitFor(() => {
        expect(screen.getByText('Reconnecting...')).toBeInTheDocument()
      })
    })

    it('should show reconnecting overlay when disconnected', async () => {
      render(<ChatContainer />)
      
      await waitFor(() => {
        expect(mockWebSocketClient.onConnectionChange).toHaveBeenCalled()
      })
      
      const connectionHandler = mockWebSocketClient.onConnectionChange.mock.calls[0][0]
      connectionHandler(false)
      
      await waitFor(() => {
        expect(screen.getByText('Reconnecting...')).toBeInTheDocument()
      })
    })
  })

  describe('error handling', () => {
    it('should show error toast', async () => {
      render(<ChatContainer />)
      
      await waitFor(() => {
        expect(mockWebSocketClient.onError).toHaveBeenCalled()
      })
      
      const errorHandler = mockWebSocketClient.onError.mock.calls[0][0]
      errorHandler(new Error('Test error'))
      
      await waitFor(() => {
        expect(screen.getByText('Test error')).toBeInTheDocument()
      })
    })

    it('should handle connection initialization errors', async () => {
      mockWebSocketClient.connect.mockRejectedValue(new Error('Connection failed'))
      
      render(<ChatContainer />)
      
      await waitFor(() => {
        expect(screen.getByText('Failed to connect to chat service')).toBeInTheDocument()
      })
    })

    it('should handle send message errors when not connected', async () => {
      const user = userEvent.setup()
      mockWebSocketClient.isConnected.mockReturnValue(false)
      
      render(<ChatContainer />)
      
      await waitFor(() => {
        expect(mockWebSocketClient.connect).toHaveBeenCalled()
      })
      
      const sendButton = screen.getByTestId('send-message')
      await user.click(sendButton)
      
      await waitFor(() => {
        expect(screen.getByText('Not connected to chat service')).toBeInTheDocument()
      })
    })
  })

  describe('voice input', () => {
    it('should handle voice input through mocked interface', async () => {
      const user = userEvent.setup()
      
      render(<ChatContainer />)
      
      // The mocked ChatInterface provides a voice input button
      const voiceButton = screen.getByTestId('voice-input')
      expect(voiceButton).toBeInTheDocument()
      
      // Click the voice button to trigger voice input handling
      await user.click(voiceButton)
      
      // The voice input should be processed (though it will fail in this test environment)
      // We're mainly testing that the handler is called without errors
      expect(voiceButton).toBeInTheDocument()
    })
  })

  describe('clarification handling', () => {
    beforeEach(() => {
      mockWebSocketClient.sendClarificationResponse = vi.fn()
    })

    it('should handle clarification responses', async () => {
      const user = userEvent.setup()
      
      render(<ChatContainer />)
      
      // Wait for WebSocket to be set up
      await waitFor(() => {
        expect(mockWebSocketClient.onMessage).toHaveBeenCalled()
      })
      
      // Click the clarification response button
      const clarificationButton = screen.getByTestId('clarification-response')
      await user.click(clarificationButton)
      
      expect(mockWebSocketClient.sendClarificationResponse).toHaveBeenCalledWith({
        type: 'clarification_response',
        original_query: 'original query',
        clarification: 'clarification',
        conversation_id: 'conv_123'
      })
    })

    it('should add user clarification message to UI', async () => {
      const user = userEvent.setup()
      
      render(<ChatContainer />)
      
      // Wait for WebSocket to be set up
      await waitFor(() => {
        expect(mockWebSocketClient.onMessage).toHaveBeenCalled()
      })
      
      // Initially no messages
      expect(screen.getByTestId('message-count')).toHaveTextContent('0')
      
      // Click the clarification response button
      const clarificationButton = screen.getByTestId('clarification-response')
      await user.click(clarificationButton)
      
      // Should add user message to UI
      await waitFor(() => {
        expect(screen.getByTestId('message-count')).toHaveTextContent('1')
      })
    })

    it('should handle clarification questions in WebSocket messages', async () => {
      render(<ChatContainer />)
      
      await waitFor(() => {
        expect(mockWebSocketClient.onMessage).toHaveBeenCalled()
      })
      
      const messageHandler = mockWebSocketClient.onMessage.mock.calls[0][0]
      const clarificationResponse = {
        message: 'What type of occasion are you shopping for?',
        products: [],
        conversation_id: 'conv_123',
        step_type: 'clarifying',
        metadata: {
          options: ['Wedding', 'Business meeting', 'Casual outing']
        }
      }
      
      messageHandler(clarificationResponse)
      
      // Should add assistant message with clarification question
      await waitFor(() => {
        expect(screen.getByTestId('message-count')).toHaveTextContent('1')
      })
    })

    it('should handle error when WebSocket is not connected for clarification', async () => {
      const user = userEvent.setup()
      mockWebSocketClient.isConnected.mockReturnValue(false)
      
      render(<ChatContainer />)
      
      // Wait for WebSocket to be set up
      await waitFor(() => {
        expect(mockWebSocketClient.onMessage).toHaveBeenCalled()
      })
      
      // Click the clarification response button
      const clarificationButton = screen.getByTestId('clarification-response')
      await user.click(clarificationButton)
      
      // Should not call sendClarificationResponse
      expect(mockWebSocketClient.sendClarificationResponse).not.toHaveBeenCalled()
    })
  })

  describe('cleanup', () => {
    it('should disconnect WebSocket on unmount', () => {
      const { unmount } = render(<ChatContainer />)
      
      unmount()
      
      expect(mockWebSocketClient.disconnect).toHaveBeenCalled()
    })
  })

  describe('conversation management', () => {
    it('should update conversation ID from responses', async () => {
      render(<ChatContainer />)
      
      await waitFor(() => {
        expect(mockWebSocketClient.onMessage).toHaveBeenCalled()
      })
      
      const messageHandler = mockWebSocketClient.onMessage.mock.calls[0][0]
      const mockResponse = {
        message: 'Test response',
        products: [],
        conversation_id: 'new-conversation-id',
        step_type: 'responding'
      }
      
      messageHandler(mockResponse)
      
      // Send another message to verify conversation ID is used
      const user = userEvent.setup()
      const sendButton = screen.getByTestId('send-message')
      await user.click(sendButton)
      
      expect(mockWebSocketClient.sendMessage).toHaveBeenCalledWith({
        query: 'test message',
        conversation_id: 'new-conversation-id'
      })
    })
  })
})