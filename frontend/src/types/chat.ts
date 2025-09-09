export interface Message {
  id: string
  content: string
  role: 'user' | 'assistant'
  timestamp: Date
  products?: Product[]
  clarificationQuestion?: ClarificationQuestion
}

export interface ClarificationQuestion {
  question: string
  options?: string[]
  originalQuery: string
  conversationId: string
}

export interface Product {
  id: string
  name: string
  description: string
  image_url: string
  size: string[]
  color: string[]
  style: string
  price?: number
  relevance_score?: number
}

export interface ChatMessage {
  query: string
  conversation_id?: string
  audio_data?: ArrayBuffer
}

export interface ClarificationResponse {
  type: 'clarification_response'
  original_query: string
  clarification: string
  conversation_id: string
}

export interface ChatResponse {
  message: string
  products: Product[]
  conversation_id: string
  step_type: 'thinking' | 'clarifying' | 'searching' | 'responding'
  is_final?: boolean
  metadata?: {
    [key: string]: any
    options?: string[]
  }
}

export interface WebSocketMessage {
  type: 'chat_response' | 'error' | 'connection_established'
  message?: string
  products?: Product[]
  conversation_id?: string
  step_type?: 'thinking' | 'clarifying' | 'searching' | 'responding'
  is_final?: boolean
  metadata?: { [key: string]: any }
  error_code?: string
  timestamp?: string
}