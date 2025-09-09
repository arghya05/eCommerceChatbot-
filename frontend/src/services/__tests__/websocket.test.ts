import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { ChatWebSocketClient } from '../websocket'
import { ChatMessage, ChatResponse } from '@/types/chat'

// Mock WebSocket
class MockWebSocket {
  static CONNECTING = 0
  static OPEN = 1
  static CLOSING = 2
  static CLOSED = 3

  readyState = MockWebSocket.CONNECTING
  onopen: ((event: Event) => void) | null = null
  onclose: ((event: CloseEvent) => void) | null = null
  onmessage: ((event: MessageEvent) => void) | null = null
  onerror: ((event: Event) => void) | null = null

  constructor(public url: string) {
    // Simulate connection opening
    setTimeout(() => {
      this.readyState = MockWebSocket.OPEN
      this.onopen?.(new Event('open'))
    }, 10)
  }

  send(data: string) {
    if (this.readyState !== MockWebSocket.OPEN) {
      throw new Error('WebSocket is not open')
    }
  }

  close(code?: number, reason?: string) {
    this.readyState = MockWebSocket.CLOSED
    const closeEvent = new CloseEvent('close', { 
      code: code || 1000, 
      reason: reason || '',
      wasClean: true 
    })
    this.onclose?.(closeEvent)
  }

  // Helper method to simulate receiving messages
  simulateMessage(data: any) {
    if (this.readyState === MockWebSocket.OPEN) {
      const messageEvent = new MessageEvent('message', { 
        data: JSON.stringify(data) 
      })
      this.onmessage?.(messageEvent)
    }
  }

  // Helper method to simulate errors
  simulateError() {
    this.onerror?.(new Event('error'))
  }
}

// Mock global WebSocket
global.WebSocket = MockWebSocket as any

describe('ChatWebSocketClient', () => {
  let client: ChatWebSocketClient
  let mockWebSocket: MockWebSocket

  beforeEach(() => {
    client = new ChatWebSocketClient()
    vi.clearAllMocks()
  })

  afterEach(() => {
    client.disconnect()
  })

  describe('connect', () => {
    it('should connect successfully', async () => {
      const url = 'ws://localhost:8000/ws/chat'
      await client.connect(url)
      
      expect(client.isConnected()).toBe(true)
    })

    it('should handle connection errors', async () => {
      const url = 'ws://invalid-url'
      
      // Mock WebSocket to throw error on construction
      const originalWebSocket = global.WebSocket
      global.WebSocket = vi.fn().mockImplementation(() => {
        throw new Error('Connection failed')
      })

      await expect(client.connect(url)).rejects.toThrow('Connection failed')
      
      global.WebSocket = originalWebSocket
    })
  })

  describe('sendMessage', () => {
    it('should send message when connected', async () => {
      await client.connect('ws://localhost:8000/ws/chat')
      
      const message: ChatMessage = {
        query: 'test message',
        conversation_id: 'test-id'
      }

      expect(() => client.sendMessage(message)).not.toThrow()
    })

    it('should throw error when not connected', () => {
      const message: ChatMessage = {
        query: 'test message'
      }

      expect(() => client.sendMessage(message)).toThrow('WebSocket is not connected')
    })
  })

  describe('message handling', () => {
    it('should handle incoming messages', async () => {
      const messageCallback = vi.fn()
      client.onMessage(messageCallback)
      
      await client.connect('ws://localhost:8000/ws/chat')
      
      const mockResponse: ChatResponse = {
        message: 'Test response',
        products: [],
        conversation_id: 'test-id',
        step_type: 'responding'
      }

      // Simulate receiving a message
      const wsMessage = {
        type: 'chat_response',
        message: mockResponse.message,
        products: mockResponse.products,
        conversation_id: mockResponse.conversation_id,
        step_type: mockResponse.step_type
      }

      // Simulate message directly through the client's WebSocket instance
      const messageEvent = new MessageEvent('message', { 
        data: JSON.stringify(wsMessage) 
      })
      
      // Access the WebSocket instance through the client's private property
      const ws = (client as any).ws as MockWebSocket
      ws.onmessage?.(messageEvent)

      expect(messageCallback).toHaveBeenCalledWith(mockResponse)
    })

    it('should handle error messages', async () => {
      const errorCallback = vi.fn()
      client.onError(errorCallback)
      
      await client.connect('ws://localhost:8000/ws/chat')
      
      const errorMessage = {
        type: 'error',
        message: 'Test error'
      }

      const messageEvent = new MessageEvent('message', { 
        data: JSON.stringify(errorMessage) 
      })
      
      const ws = (client as any).ws as MockWebSocket
      ws.onmessage?.(messageEvent)

      expect(errorCallback).toHaveBeenCalledWith(expect.any(Error))
      expect(errorCallback.mock.calls[0][0].message).toBe('Test error')
    })
  })

  describe('connection management', () => {
    it('should track connection status', async () => {
      const connectionCallback = vi.fn()
      client.onConnectionChange(connectionCallback)
      
      await client.connect('ws://localhost:8000/ws/chat')
      
      expect(connectionCallback).toHaveBeenCalledWith(true)
      expect(client.isConnected()).toBe(true)
    })

    it('should handle disconnection', async () => {
      const connectionCallback = vi.fn()
      client.onConnectionChange(connectionCallback)
      
      await client.connect('ws://localhost:8000/ws/chat')
      client.disconnect()
      
      expect(connectionCallback).toHaveBeenCalledWith(false)
      expect(client.isConnected()).toBe(false)
    })
  })

  describe('callback management', () => {
    it('should remove message callbacks', async () => {
      const callback1 = vi.fn()
      const callback2 = vi.fn()
      
      client.onMessage(callback1)
      client.onMessage(callback2)
      client.removeMessageCallback(callback1)
      
      await client.connect('ws://localhost:8000/ws/chat')
      
      const mockResponse: ChatResponse = {
        message: 'Test',
        products: [],
        conversation_id: 'test',
        step_type: 'responding'
      }

      const wsMessage = { 
        type: 'chat_response',
        message: mockResponse.message,
        products: mockResponse.products,
        conversation_id: mockResponse.conversation_id,
        step_type: mockResponse.step_type
      }
      const messageEvent = new MessageEvent('message', { 
        data: JSON.stringify(wsMessage) 
      })
      
      const ws = (client as any).ws as MockWebSocket
      ws.onmessage?.(messageEvent)

      expect(callback1).not.toHaveBeenCalled()
      expect(callback2).toHaveBeenCalledWith(mockResponse)
    })
  })
})