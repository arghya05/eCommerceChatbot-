'use client'

import { useState, useEffect, useRef } from 'react'
import ReactMarkdown from 'react-markdown'
import { Message } from '@/types/chat'
import AudioCapture from './AudioCapture'
import ProductCarousel from './ProductCarousel'
import ClarificationQuestion from './ClarificationQuestion'
import ChatHeader from './ChatHeader'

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
    <div className="flex flex-col h-[calc(100dvh-1rem)] sm:h-[calc(100dvh-2rem)] bg-white dark:bg-gray-800 rounded-lg shadow-lg">
      {/* Header */}
      <ChatHeader isConnected={isConnected} />

      {/* Error Banner */}
      {(error || externalError) && (
        <div className="p-3 bg-red-50 dark:bg-red-900/20 border-l-4 border-red-400 dark:border-red-500">
          <div className="flex">
            <div className="ml-3">
              <p className="text-sm text-red-700 dark:text-red-300">{error || externalError}</p>
            </div>
            <button
              onClick={() => setError(null)}
              className="ml-auto text-red-400 hover:text-red-600 dark:text-red-300 dark:hover:text-red-200"
            >
              ×
            </button>
          </div>
        </div>
      )}

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-3 sm:p-4 space-y-3 sm:space-y-4">
        {messages.length === 0 ? (
          <div className="text-center text-gray-500 dark:text-gray-400 mt-6 sm:mt-8">
            <p className="text-base sm:text-lg mb-2">👋 Welcome to your E-commerce Assistant!</p>
            <p>Ask me about products, or use voice input to search hands-free.</p>
          </div>
        ) : (
          messages.map((message) => (
            <div
              key={message.id}
              className={`flex flex-wrap ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`${
                  message.role === 'user'
                    ? 'max-w-[85%] sm:max-w-md lg:max-w-2xl'
                    : 'max-w-[98%] sm:max-w-3xl lg:max-w-5xl xl:max-w-6xl 2xl:max-w-7xl'
                } px-3 sm:px-4 py-2 sm:py-2.5 rounded-lg ${
                  message.role === 'user'
                    ? 'bg-blue-500 text-white'
                    : 'bg-gray-100 dark:bg-gray-700 text-gray-800 dark:text-gray-200'
                }`}
              >
                <div className="text-sm">
                  {message.role === 'user' ? (
                    <p>{message.content}</p>
                  ) : (
                    <div className="prose prose-sm sm:prose-base dark:prose-invert max-w-none">
                      <ReactMarkdown
                        components={{
                          p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
                          strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
                          em: ({ children }) => <em className="italic">{children}</em>,
                          ul: ({ children }) => <ul className="list-disc list-inside mb-2 ml-2">{children}</ul>,
                          ol: ({ children }) => <ol className="list-decimal list-inside mb-2 ml-2">{children}</ol>,
                          li: ({ children }) => <li className="mb-1">{children}</li>,
                          h1: ({ children }) => <h1 className="text-base sm:text-lg font-bold mb-2">{children}</h1>,
                          h2: ({ children }) => <h2 className="text-sm sm:text-base font-bold mb-2">{children}</h2>,
                          h3: ({ children }) => <h3 className="text-xs sm:text-sm font-bold mb-1">{children}</h3>,
                          code: ({ children }) => <code className="bg-gray-200 dark:bg-gray-600 px-1 py-0.5 rounded text-xs font-mono">{children}</code>,
                          blockquote: ({ children }) => <blockquote className="border-l-2 border-gray-300 pl-2 italic">{children}</blockquote>
                        }}
                      >
                        {message.content}
                      </ReactMarkdown>
                    </div>
                  )}
                </div>
                <p className={`text-[10px] sm:text-xs mt-1 ${
                  message.role === 'user' ? 'text-blue-100' : 'text-gray-500 dark:text-gray-400'
                }`}>
                  {formatTimestamp(message.timestamp)}
                </p>
                
                {/* Clarification question */}
                {message.clarificationQuestion && (
                  <div className="mt-3 -mx-3 sm:-mx-4 -mb-2">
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
              </div>
              
              {/* Product carousel - full width row under the bubble */}
              {message.products && message.products.length > 0 && (
                <div className="w-full basis-full mt-3 -mx-3 sm:-mx-4">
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
          ))
        )}
        
        {thinkingMessage && (
          <div className="flex justify-start">
            <div className="max-w-[75%] sm:max-w-md lg:max-w-2xl px-3 sm:px-4 py-2 rounded-lg bg-gray-100 dark:bg-gray-700 text-gray-500 dark:text-gray-400 animate-pulse">
              <p className="text-sm">{thinkingMessage}</p>
            </div>
          </div>
        )}
        
        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <div className="p-2 sm:p-4 border-t border-gray-200 dark:border-gray-700">
        <form onSubmit={handleSubmit} className="flex items-center gap-2 sm:gap-3">
          <input
            ref={inputRef}
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={isRecording ? "Recording..." : "Ask about products..."}
            disabled={isLoading || !isConnected || isRecording}
            className="flex-1 min-w-0 px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent disabled:bg-gray-100 dark:disabled:bg-gray-700 disabled:cursor-not-allowed text-gray-900 dark:text-gray-100 placeholder-gray-500 dark:placeholder-gray-400 bg-white dark:bg-gray-700"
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
            className="px-3 sm:px-4 py-2 bg-blue-500 text-white rounded-md hover:bg-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:bg-gray-300 disabled:cursor-not-allowed"
          >
            Send
          </button>
        </form>
      </div>
    </div>
  )
}