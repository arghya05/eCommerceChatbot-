import { ChatMessage, ChatResponse, WebSocketMessage, ClarificationResponse } from '@/types/chat'

// Debug logging utility
const debugLog = (category: string, message: string, data?: any) => {
  if (process.env.NODE_ENV === 'development') {
    console.group(`🔌 WebSocket ${category}`)
    console.log(message)
    if (data) console.log('Data:', data)
    console.log('Timestamp:', new Date().toISOString())
    console.groupEnd()
  }
}

export class ChatWebSocketClient {
  private ws: WebSocket | null = null
  private reconnectAttempts = 0
  private maxReconnectAttempts = 5
  private reconnectDelay = 1000
  private url: string = ''
  private messageCallbacks: ((message: ChatResponse) => void)[] = []
  private errorCallbacks: ((error: Error) => void)[] = []
  private connectionCallbacks: ((connected: boolean) => void)[] = []
  private reconnectTimer: NodeJS.Timeout | null = null

  async connect(url: string): Promise<void> {
    this.url = url
    
    return new Promise((resolve, reject) => {
      try {
        this.ws = new WebSocket(url)
        const connectStartedAt = Date.now()
        
        this.ws.onopen = () => {
          debugLog('Connection', 'WebSocket connected successfully', { url, attempts: this.reconnectAttempts })
          this.reconnectAttempts = 0
          this.connectionCallbacks.forEach(callback => callback(true))
          resolve()
        }
        
        this.ws.onmessage = (event) => {
          try {
            const wsMessage = JSON.parse(event.data)
            debugLog('Message Received', `Type: ${wsMessage.type}`, wsMessage)
            
            if (wsMessage.type === 'chat_response') {
              console.log('WS chat_response', wsMessage.step_type, wsMessage.message?.slice(0, 80))
              // Convert backend format to frontend ChatResponse format
              const chatResponse: ChatResponse = {
                message: wsMessage.message,
                products: wsMessage.products || [],
                conversation_id: wsMessage.conversation_id,
                step_type: wsMessage.step_type,
                is_final: wsMessage.is_final,
                metadata: wsMessage.metadata
              }
              this.messageCallbacks.forEach(callback => callback(chatResponse))
            } else if (wsMessage.type === 'error') {
              const error = new Error(wsMessage.message || 'Unknown error')
              this.errorCallbacks.forEach(callback => callback(error))
            } else if (wsMessage.type === 'connection_established') {
              console.log('WebSocket connection established:', wsMessage.message)
            }
          } catch (error) {
            console.error('Error parsing WebSocket message:', error)
            this.errorCallbacks.forEach(callback => 
              callback(new Error('Failed to parse server message'))
            )
          }
        }
        
        this.ws.onerror = (error) => {
          const ageMs = Date.now() - connectStartedAt
          // Suppress noisy transient errors during initial connect/reload
          if (ageMs < 2500) {
            debugLog('Transient Error', 'Suppressed initial WebSocket error', { url, ageMs })
            return
          }
          console.warn('WebSocket error:', { url, error })
          const wsError = new Error('WebSocket connection error')
          this.errorCallbacks.forEach(callback => callback(wsError))
          // Do not reject here; allow onclose to handle reconnection
        }
        
        this.ws.onclose = (event) => {
          console.log('WebSocket closed:', event.code, event.reason, 'url:', url)
          this.connectionCallbacks.forEach(callback => callback(false))
          
          if (!event.wasClean && this.reconnectAttempts < this.maxReconnectAttempts) {
            this.reconnect()
          }
        }
      } catch (error) {
        reject(error)
      }
    })
  }

  disconnect(): void {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer)
      this.reconnectTimer = null
    }
    
    if (this.ws) {
      this.ws.close(1000, 'Client disconnect')
      this.ws = null
    }
    
    this.reconnectAttempts = 0
  }

  sendMessage(message: ChatMessage): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({
        type: 'chat_message',
        ...message
      }))
    } else {
      throw new Error('WebSocket is not connected')
    }
  }

  sendClarificationResponse(response: ClarificationResponse): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(response))
    } else {
      throw new Error('WebSocket is not connected')
    }
  }

  onMessage(callback: (message: ChatResponse) => void): void {
    this.messageCallbacks.push(callback)
  }

  onError(callback: (error: Error) => void): void {
    this.errorCallbacks.push(callback)
  }

  onConnectionChange(callback: (connected: boolean) => void): void {
    this.connectionCallbacks.push(callback)
  }

  removeMessageCallback(callback: (message: ChatResponse) => void): void {
    const index = this.messageCallbacks.indexOf(callback)
    if (index > -1) {
      this.messageCallbacks.splice(index, 1)
    }
  }

  removeErrorCallback(callback: (error: Error) => void): void {
    const index = this.errorCallbacks.indexOf(callback)
    if (index > -1) {
      this.errorCallbacks.splice(index, 1)
    }
  }

  removeConnectionCallback(callback: (connected: boolean) => void): void {
    const index = this.connectionCallbacks.indexOf(callback)
    if (index > -1) {
      this.connectionCallbacks.splice(index, 1)
    }
  }

  isConnected(): boolean {
    return this.ws?.readyState === WebSocket.OPEN
  }

  private reconnect(): void {
    this.reconnectAttempts++
    const delay = this.reconnectDelay * Math.pow(2, this.reconnectAttempts - 1)
    
    console.log(`Attempting to reconnect (${this.reconnectAttempts}/${this.maxReconnectAttempts}) in ${delay}ms`)
    
    this.reconnectTimer = setTimeout(async () => {
      try {
        await this.connect(this.url)
      } catch (error) {
        console.error('Reconnection failed:', error)
        if (this.reconnectAttempts < this.maxReconnectAttempts) {
          this.reconnect()
        } else {
          this.errorCallbacks.forEach(callback => 
            callback(new Error('Max reconnection attempts reached'))
          )
        }
      }
    }, delay)
  }
}