'use client'

import { useState, useEffect, useCallback, useRef } from 'react'
import { Message, ChatMessage, ChatResponse, ClarificationQuestion } from '@/types/chat'
import { ChatWebSocketClient } from '@/services/websocket'
import ChatInterface from './ChatInterface'

export default function ChatContainer() {
  const [messages, setMessages] = useState<Message[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [isConnected, setIsConnected] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [thinkingMessage, setThinkingMessage] = useState<string | null>(null)
  
  const wsClient = useRef<ChatWebSocketClient | null>(null)
  const pendingResponseTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const clearPendingTimer = useCallback(() => {
    if (pendingResponseTimer.current) {
      clearTimeout(pendingResponseTimer.current)
      pendingResponseTimer.current = null
    }
  }, [])

  const startLoadingWithTimeout = useCallback(() => {
    setIsLoading(true)
    clearPendingTimer()
    pendingResponseTimer.current = setTimeout(() => {
      setIsLoading(false)
    }, 15000)
  }, [clearPendingTimer])

  const handleWebSocketMessage = useCallback((response: ChatResponse) => {
    clearPendingTimer()
    
    const isFinalStep = response.is_final || response.step_type === 'clarifying'

    if (isFinalStep) {
      setIsLoading(false)
      setThinkingMessage(null)

      if (response.conversation_id) {
        setConversationId(response.conversation_id)
      }

      setMessages(prevMessages => {
        let clarificationQuestion: ClarificationQuestion | undefined
        if (response.step_type === 'clarifying') {
          const recentUserMessage = [...prevMessages].reverse().find(m => m.role === 'user')
          const originalQuery = recentUserMessage?.content || ''
          
          clarificationQuestion = {
            question: response.message,
            options: response.metadata?.options,
            originalQuery,
            conversationId: response.conversation_id
          }
        }
        
        const assistantMessage: Message = {
          id: `assistant-${Date.now()}`,
          content: response.message,
          role: 'assistant',
          timestamp: new Date(),
          products: response.products.length > 0 ? response.products : undefined,
          clarificationQuestion
        }
        
        return [...prevMessages, assistantMessage]
      })
      setError(null)
    } else {
      setThinkingMessage(response.message)
      setIsLoading(true)
    }
  }, [clearPendingTimer])

  const handleWebSocketError = useCallback((error: Error) => {
    console.error('WebSocket error:', error)
    setIsLoading(false)
    clearPendingTimer()
    setError(error.message || 'Connection error occurred')
  }, [clearPendingTimer])

  // Initialize WebSocket connection
  useEffect(() => {
    const initializeWebSocket = async () => {
      try {
        wsClient.current = new ChatWebSocketClient()
        
        // Set up event handlers
        wsClient.current.onMessage(handleWebSocketMessage)
        wsClient.current.onError(handleWebSocketError)
        wsClient.current.onConnectionChange(setIsConnected)
        
        // Connect to WebSocket
        const wsUrl = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000/ws/chat'
        await wsClient.current.connect(wsUrl)
        
      } catch (error) {
        console.error('Failed to initialize WebSocket:', error)
        setError('Failed to connect to chat service')
      }
    }

    initializeWebSocket()

    // Cleanup on unmount
    return () => {
      if (wsClient.current) {
        wsClient.current.disconnect()
      }
      clearPendingTimer()
    }
  }, [handleWebSocketMessage, handleWebSocketError, clearPendingTimer])

  // Clear loading state on disconnects to avoid stuck "thinking" UI
  useEffect(() => {
    if (!isConnected) {
      setIsLoading(false)
      clearPendingTimer()
    }
  }, [isConnected, clearPendingTimer])

  const handleSendMessage = useCallback(async (messageText: string) => {
    if (!wsClient.current || !wsClient.current.isConnected()) {
      setError('Not connected to chat service')
      return
    }

    try {
      // Add user message to UI immediately
      const userMessage: Message = {
        id: `user-${Date.now()}`,
        content: messageText,
        role: 'user',
        timestamp: new Date()
      }
      
      setMessages(prev => [...prev, userMessage])
      startLoadingWithTimeout()
      setThinkingMessage("Thinking...")
      setError(null)

      // Send message via WebSocket
      const chatMessage: ChatMessage = {
        query: messageText,
        conversation_id: conversationId || undefined
      }
      
      wsClient.current.sendMessage(chatMessage)
      
    } catch (error) {
      console.error('Failed to send message:', error)
      setIsLoading(false)
      setError('Failed to send message')
    }
  }, [conversationId, startLoadingWithTimeout])

  const handleVoiceInput = useCallback(async (audioBlob: Blob) => {
    if (!audioBlob || audioBlob.size === 0) {
      setError('No audio data received')
      return
    }

    try {
      startLoadingWithTimeout()
      setError(null)

      // Create FormData for audio upload
      const formData = new FormData()
      formData.append('file', audioBlob, 'recording.webm')

      // Upload audio to backend for STT processing
      const apiUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'
      const response = await fetch(`${apiUrl}/api/voice-to-text`, {
        method: 'POST',
        body: formData,
        credentials: 'include' // Include session cookies
      })

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({ error: 'Unknown error' }))
        throw new Error(errorData.error || `HTTP ${response.status}: ${response.statusText}`)
      }

      const result = await response.json()
      
      if (result.transcript && result.transcript.trim()) {
        // Process the transcript as a regular text message
        await handleSendMessage(result.transcript.trim())
      } else {
        setError('No speech detected in the audio. Please try again.')
        setIsLoading(false)
      }

    } catch (error) {
      console.error('Voice input failed:', error)
      setIsLoading(false)
      
      if (error instanceof Error) {
        if (error.message.includes('fetch')) {
          setError('Failed to connect to voice service. Please check your connection.')
        } else {
          setError(error.message || 'Voice processing failed. Please try again.')
        }
      } else {
        setError('An unexpected error occurred during voice processing.')
      }
    }
  }, [handleSendMessage, startLoadingWithTimeout])

  const handleClarificationResponse = useCallback(async (originalQuery: string, clarification: string, conversationId: string) => {
    if (!wsClient.current || !wsClient.current.isConnected()) {
      setError('Not connected to chat service')
      return
    }

    try {
      // Add user clarification message to UI
      const userMessage: Message = {
        id: `user-${Date.now()}`,
        content: clarification,
        role: 'user',
        timestamp: new Date()
      }
      
      setMessages(prev => [...prev, userMessage])
      startLoadingWithTimeout()
      setError(null)

      // Send clarification response via WebSocket
      wsClient.current.sendClarificationResponse({
        type: 'clarification_response',
        original_query: originalQuery,
        clarification: clarification,
        conversation_id: conversationId
      })
      
    } catch (error) {
      console.error('Failed to send clarification response:', error)
      setIsLoading(false)
      setError('Failed to send clarification response')
    }
  }, [startLoadingWithTimeout])

  return (
    <div className="h-screen flex flex-col">
      <ChatInterface
        messages={messages}
        onSendMessage={handleSendMessage}
        onVoiceInput={handleVoiceInput}
        onClarificationResponse={handleClarificationResponse}
        isLoading={isLoading}
        isConnected={isConnected}
        error={error}
        thinkingMessage={thinkingMessage}
      />
      
      {/* Connection status overlay */}
      {!isConnected && (
        <div className="fixed top-4 right-4 bg-red-500 text-white px-4 py-2 rounded-lg shadow-lg">
          <div className="flex items-center space-x-2">
            <div className="w-2 h-2 bg-white rounded-full animate-pulse" />
            <span className="text-sm">Reconnecting...</span>
          </div>
        </div>
      )}
      
      {/* Error toast */}
      {error && (
        <div className="fixed bottom-4 right-4 bg-red-500 text-white px-4 py-2 rounded-lg shadow-lg max-w-sm">
          <div className="flex items-start justify-between">
            <p className="text-sm">{error}</p>
            <button
              onClick={() => setError(null)}
              className="ml-2 text-white hover:text-gray-200"
            >
              ×
            </button>
          </div>
        </div>
      )}
    </div>
  )
}