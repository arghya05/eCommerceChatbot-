'use client'

import { useState, useEffect, useRef } from 'react'
import ReactMarkdown from 'react-markdown'
import { Message } from '@/types/chat'
import AudioCapture from './AudioCapture'
import ProductCarousel from './ProductCarousel'
import ClarificationQuestion from './ClarificationQuestion'

interface ChatInterfaceProps {
  messages: Message[]
  onSendMessage: (message: string) => void
  onVoiceInput?: (audioBlob: Blob) => void
  onClarificationResponse?: (originalQuery: string, clarification: string, conversationId: string) => void
  isLoading: boolean
  isConnected?: boolean
  error?: string | null
  thinkingMessage: string | null
}

export default function ChatInterface({ 
  messages, 
  onSendMessage, 
  onVoiceInput = () => {}, 
  onClarificationResponse = () => {},
  isLoading,
  isConnected = false,
  error: externalError = null,
  thinkingMessage
}: ChatInterfaceProps) {
  const [inputValue, setInputValue] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [isRecording, setIsRecording] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (inputValue.trim() && !isLoading && isConnected) {
      onSendMessage(inputValue.trim())
      setInputValue('')
      setError(null)
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit(e)
    }
  }

  const handleStartRecording = () => {
    setIsRecording(true)
    setError(null)
  }

  const handleStopRecording = () => {
    setIsRecording(false)
  }

  const handleAudioCapture = (audioBlob: Blob) => {
    if (audioBlob.size > 0) {
      onVoiceInput(audioBlob)
    } else {
      setError('No audio data captured. Please try again.')
    }
  }

  const handleClarificationResponse = (response: string, originalQuery: string, conversationId: string) => {
    onClarificationResponse(originalQuery, response, conversationId)
  }

  const formatTimestamp = (timestamp: Date) => {
    return timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  }

  return (
    <div className="flex flex-col h-full max-w-4xl mx-auto bg-white rounded-lg shadow-lg">
      {/* Header */}
      <div className="flex items-center justify-between p-4 border-b border-gray-200">
        <h1 className="text-xl font-semibold text-gray-800">E-commerce Assistant</h1>
        <div className="flex items-center space-x-2">
          <div className={`w-2 h-2 rounded-full ${isConnected ? 'bg-green-500' : 'bg-red-500'}`} role="status" />
          <span className="text-sm text-gray-600">
            {isConnected ? 'Connected' : 'Disconnected'}
          </span>
        </div>
      </div>

      {/* Error Banner */}
      {(error || externalError) && (
        <div className="p-3 bg-red-50 border-l-4 border-red-400">
          <div className="flex">
            <div className="ml-3">
              <p className="text-sm text-red-700">{error || externalError}</p>
            </div>
            <button
              onClick={() => setError(null)}
              className="ml-auto text-red-400 hover:text-red-600"
            >
              ×
            </button>
          </div>
        </div>
      )}

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {messages.length === 0 ? (
          <div className="text-center text-gray-500 mt-8">
            <p className="text-lg mb-2">👋 Welcome to your E-commerce Assistant!</p>
            <p>Ask me about products, or use voice input to search hands-free.</p>
          </div>
        ) : (
          messages.map((message) => (
            <div
              key={message.id}
              className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`max-w-xs lg:max-w-md px-4 py-2 rounded-lg ${
                  message.role === 'user'
                    ? 'bg-blue-500 text-white'
                    : 'bg-gray-100 text-gray-800'
                }`}
              >
                <div className="text-sm">
                  {message.role === 'user' ? (
                    <p>{message.content}</p>
                  ) : (
                    <ReactMarkdown
                      components={{
                        p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
                        strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
                        em: ({ children }) => <em className="italic">{children}</em>,
                        ul: ({ children }) => <ul className="list-disc list-inside mb-2 ml-2">{children}</ul>,
                        ol: ({ children }) => <ol className="list-decimal list-inside mb-2 ml-2">{children}</ol>,
                        li: ({ children }) => <li className="mb-1">{children}</li>,
                        h1: ({ children }) => <h1 className="text-lg font-bold mb-2">{children}</h1>,
                        h2: ({ children }) => <h2 className="text-base font-bold mb-2">{children}</h2>,
                        h3: ({ children }) => <h3 className="text-sm font-bold mb-1">{children}</h3>,
                        code: ({ children }) => <code className="bg-gray-200 px-1 py-0.5 rounded text-xs font-mono">{children}</code>,
                        blockquote: ({ children }) => <blockquote className="border-l-2 border-gray-300 pl-2 italic">{children}</blockquote>
                      }}
                    >
                      {message.content}
                    </ReactMarkdown>
                  )}
                </div>
                <p className={`text-xs mt-1 ${
                  message.role === 'user' ? 'text-blue-100' : 'text-gray-500'
                }`}>
                  {formatTimestamp(message.timestamp)}
                </p>
                
                {/* Clarification question */}
                {message.clarificationQuestion && (
                  <div className="mt-3 -mx-4 -mb-2">
                    <ClarificationQuestion
                      clarification={message.clarificationQuestion}
                      onResponse={(response) => 
                        handleClarificationResponse(
                          response, 
                          message.clarificationQuestion!.originalQuery, 
                          message.clarificationQuestion!.conversationId
                        )
                      }
                      disabled={isLoading}
                    />
                  </div>
                )}
                
                {/* Product carousel */}
                {message.products && message.products.length > 0 && (
                  <div className="mt-3 -mx-4">
                    <ProductCarousel 
                      products={message.products}
                      onProductSelect={(product) => {
                        console.log('Product selected:', product)
                        // TODO: Handle product selection (could open modal, navigate, etc.)
                      }}
                    />
                  </div>
                )}
              </div>
            </div>
          ))
        )}
        
        {thinkingMessage && (
          <div className="flex justify-start">
            <div className="max-w-xs lg:max-w-md px-4 py-2 rounded-lg bg-gray-100 text-gray-500 animate-pulse">
              <p className="text-sm">{thinkingMessage}</p>
            </div>
          </div>
        )}
        
        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <div className="p-4 border-t border-gray-200">
        <form onSubmit={handleSubmit} className="flex space-x-2">
          <input
            ref={inputRef}
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={isRecording ? "Recording..." : "Ask about products..."}
            disabled={isLoading || !isConnected || isRecording}
            className="flex-1 px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent disabled:bg-gray-100 disabled:cursor-not-allowed text-gray-900 placeholder-gray-500"
          />
          
          {/* Audio capture component */}
          <AudioCapture
            onAudioCapture={handleAudioCapture}
            isRecording={isRecording}
            onStartRecording={handleStartRecording}
            onStopRecording={handleStopRecording}
            disabled={isLoading || !isConnected}
          />
          
          <button
            type="submit"
            disabled={!inputValue.trim() || isLoading || !isConnected}
            className="px-4 py-2 bg-blue-500 text-white rounded-md hover:bg-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:bg-gray-300 disabled:cursor-not-allowed"
          >
            Send
          </button>
        </form>
      </div>
    </div>
  )
}