# Design Document

## Overview

The Interactive E-commerce Catalog Chatbot is a multi-tenant, secure conversational AI system that enables customers to search and discover products through both text and voice interactions. The system leverages a sophisticated RAG (Retrieval-Augmented Generation) architecture with deterministic orchestration to provide contextual product recommendations displayed in an intuitive scrollable carousel interface.

### Key Design Principles

1. **Tenant Isolation**: Complete data separation at every system layer
2. **Deterministic Flow**: Predictable orchestration using LangGraph
3. **Real-time Streaming**: WebSocket-based communication for responsive UX
4. **Security First**: OWASP-compliant session management and authentication
5. **Scalable Architecture**: Modular design supporting concurrent multi-tenant operations

## Architecture

### High-Level System Architecture

```mermaid
graph TB
    subgraph "Frontend (Next.js)"
        UI[Chat Interface]
        AC[Audio Capture]
        WS[WebSocket Client]
        PC[Product Carousel]
    end
    
    subgraph "Backend (FastAPI)"
        AM[Auth Middleware]
        WE[WebSocket Endpoint]
        RE[REST Endpoints]
        LG[LangGraph Orchestrator]
    end
    
    subgraph "AI Services"
        OR[OpenRouter API]
        AAI[AssemblyAI API]
        AO[Azure OpenAI]
        STT[Speech-to-Text]
        LLM[Gemini 2.5 Flash Lite]
    end
    
    subgraph "Data Layer"
        SQ[SQLite DB]
        FI[FAISS Indexes]
        PC_DATA[Product Catalog]
    end
    
    UI --> WS
    AC --> RE
    WS --> AM
    RE --> AM
    AM --> WE
    AM --> LG
    LG --> OR
    LG --> AO
    LG --> FI
    LG --> SQ
    AAI --> STT
    OR --> LLM
    AO --> FI
    SQ --> PC_DATA
    
    WE --> PC
```

### LangGraph Orchestration Flow

```mermaid
graph TD
    START[Query Input] --> QU[Query Understanding]
    QU --> AMBIG{Ambiguous?}
    AMBIG -->|Yes| CLARIFY[Generate Clarifying Question]
    AMBIG -->|No| RETRIEVE[Retrieve from FAISS]
    CLARIFY --> WAIT[Wait for User Response]
    WAIT --> COMBINE[Combine with Original Query]
    COMBINE --> RETRIEVE
    RETRIEVE --> RANK[Rank Results]
    RANK --> ANSWER[Generate Answer with LLM]
    ANSWER --> STREAM[Stream Response + Carousel]
    STREAM --> END[Complete]
```

## Components and Interfaces

### Frontend Components (Next.js)

#### 1. Chat Interface Component
```typescript
interface ChatInterfaceProps {
  messages: Message[]
  onSendMessage: (message: string) => void
  onVoiceInput: (audioBlob: Blob) => void
  isLoading: boolean
}

interface Message {
  id: string
  content: string
  role: 'user' | 'assistant'
  timestamp: Date
  products?: Product[]
}
```

#### 2. Audio Capture Component
```typescript
interface AudioCaptureProps {
  onAudioCapture: (audioBlob: Blob) => void
  isRecording: boolean
  onStartRecording: () => void
  onStopRecording: () => void
}
```

#### 3. Product Carousel Component
```typescript
interface ProductCarouselProps {
  products: Product[]
  onProductSelect: (product: Product) => void
  className?: string
}

interface Product {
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
```

#### 4. WebSocket Client Service
```typescript
class ChatWebSocketClient {
  private ws: WebSocket | null = null
  private reconnectAttempts = 0
  private maxReconnectAttempts = 5
  
  connect(url: string): Promise<void>
  disconnect(): void
  sendMessage(message: ChatMessage): void
  onMessage(callback: (message: ChatResponse) => void): void
  onError(callback: (error: Error) => void): void
  private reconnect(): void
}
```

### Backend Components (FastAPI)

#### 1. Authentication Middleware
```python
class AuthMiddleware:
    async def __call__(self, request: Request, call_next):
        # Extract session cookie
        # Validate session in SQLite
        # Attach user_id, tenant_id to request.state.auth
        # Handle session renewal and cleanup
        pass

class SessionManager:
    def create_session(self, user_id: str, tenant_id: str, ip: str, user_agent: str) -> str
    def validate_session(self, session_id: str) -> Optional[AuthContext]
    def invalidate_session(self, session_id: str) -> bool
    def cleanup_expired_sessions(self) -> int
```

#### 2. WebSocket Handler
```python
class ChatWebSocketHandler:
    def __init__(self, session_manager: SessionManager, langgraph_orchestrator: LangGraphOrchestrator):
        self.session_manager = session_manager
        self.orchestrator = langgraph_orchestrator
        self.active_connections: Dict[str, WebSocket] = {}
    
    async def connect(self, websocket: WebSocket, session_id: str):
        # Validate session
        # Store connection mapping
        pass
    
    async def handle_message(self, websocket: WebSocket, message: ChatMessage):
        # Stream LangGraph execution steps
        # Send final response with products
        pass
```

#### 3. LangGraph Orchestrator
```python
class LangGraphOrchestrator:
    def __init__(self, 
                 stt_service: STTService,
                 llm_service: LLMService, 
                 rag_service: RAGService,
                 checkpointer: SqliteSaver):
        self.graph = self._build_graph()
        self.checkpointer = checkpointer
    
    def _build_graph(self) -> StateGraph:
        # Define nodes: query_understanding, clarify, retrieve, rank, answer
        # Define edges and conditional routing
        # Return compiled graph
        pass
    
    async def process_query(self, 
                          query: str, 
                          thread_id: str, 
                          auth_context: AuthContext) -> AsyncIterator[GraphStep]:
        # Execute graph with streaming
        pass
```

#### 4. RAG Service with Tenant Isolation
```python
class RAGService:
    def __init__(self, azure_openai_client: AzureOpenAIClient):
        self.embedding_client = azure_openai_client
        self.faiss_indexes: Dict[str, faiss.Index] = {}
        self.index_locks: Dict[str, asyncio.Lock] = {}
    
    async def get_tenant_index(self, tenant_id: str) -> faiss.Index:
        # Load tenant-specific FAISS index
        # Implement lazy loading with caching
        pass
    
    async def search_products(self, 
                            query: str, 
                            tenant_id: str, 
                            top_k: int = 10) -> List[ProductMatch]:
        # Generate query embedding
        # Search tenant-specific index
        # Return ranked results
        pass
    
    async def upsert_products(self, 
                            products: List[Product], 
                            tenant_id: str):
        # Generate embeddings for products
        # Update tenant-specific index
        # Persist to disk
        pass
```

#### 5. External Service Integrations
```python
class AssemblyAIService:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.transcriber = aai.Transcriber()
    
    async def speech_to_text(self, audio_data: bytes) -> str:
        # Call AssemblyAI for transcription
        pass

class OpenRouterService:
    def __init__(self, api_key: str, base_url: str):
        self.client = httpx.AsyncClient()
        self.api_key = api_key
        self.base_url = base_url
    
    async def generate_response(self, messages: List[Dict], stream: bool = True):
        # Call OpenRouter LLM with google/gemini-2.5-flash-lite
        pass

class AzureOpenAIService:
    def __init__(self, api_key: str, endpoint: str, model: str):
        self.client = AzureOpenAI(api_key=api_key, azure_endpoint=endpoint)
        self.model = model
    
    async def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        # Generate embeddings using Azure OpenAI
        pass
```

## Data Models

### Database Schema (SQLite)

```sql
-- Users table
CREATE TABLE users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    tenant_id TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_tenant_id (tenant_id)
);

-- Sessions table
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    ip TEXT,
    user_agent TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_user_tenant (user_id, tenant_id),
    INDEX idx_expires_at (expires_at)
);

-- Conversations table
CREATE TABLE conversations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    title TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_user_tenant_thread (user_id, tenant_id, thread_id)
);
```

### Pydantic Models

```python
class AuthContext(BaseModel):
    user_id: str
    tenant_id: str
    session_id: str

class ChatMessage(BaseModel):
    query: str
    conversation_id: Optional[str] = None
    audio_data: Optional[bytes] = None

class ChatResponse(BaseModel):
    message: str
    products: List[Product] = []
    conversation_id: str
    step_type: Literal["thinking", "clarifying", "searching", "responding"]

class Product(BaseModel):
    id: str
    name: str
    description: str
    image_url: str
    size: List[str]
    color: List[str]
    style: str
    relevance_score: Optional[float] = None

class ProductMatch(BaseModel):
    product: Product
    score: float
    reasoning: Optional[str] = None
```

### FAISS Index Structure

```python
# Per-tenant index storage
# ./faiss/{tenant_id}.index - FAISS index file
# ./faiss/{tenant_id}.metadata.json - Product metadata mapping

class FAISSIndexMetadata(BaseModel):
    tenant_id: str
    index_size: int
    last_updated: datetime
    product_id_mapping: Dict[int, str]  # FAISS index -> product ID
    embedding_model: str
    embedding_dimension: int
```

## Error Handling

### Error Classification and Response Strategy

#### 1. Authentication Errors
- **Invalid Session**: Return 401, redirect to login
- **Expired Session**: Attempt refresh, fallback to re-authentication
- **Cross-tenant Access**: Log security event, return 403

#### 2. External Service Errors
- **OpenRouter API Failures**: Exponential backoff retry (max 3 attempts)
- **AssemblyAI API Failures**: Exponential backoff retry (max 3 attempts)
- **Azure OpenAI Timeouts**: Fallback to cached embeddings if available
- **Network Connectivity**: Queue requests for retry when connection restored

#### 3. Data Layer Errors
- **SQLite Lock Contention**: Retry with jitter
- **FAISS Index Corruption**: Rebuild from product catalog
- **Missing Tenant Index**: Create new index on-demand

#### 4. WebSocket Errors
- **Connection Drops**: Automatic reconnection with exponential backoff
- **Message Delivery Failures**: Store in dead letter queue for retry
- **Rate Limiting**: Implement per-user message throttling

### Error Response Format

```python
class ErrorResponse(BaseModel):
    error_code: str
    message: str
    details: Optional[Dict[str, Any]] = None
    retry_after: Optional[int] = None
    request_id: str

# Example error responses
ERRORS = {
    "AUTH_INVALID_SESSION": ErrorResponse(
        error_code="AUTH_INVALID_SESSION",
        message="Session is invalid or expired",
        retry_after=None
    ),
    "STT_SERVICE_UNAVAILABLE": ErrorResponse(
        error_code="STT_SERVICE_UNAVAILABLE", 
        message="Speech-to-text service is temporarily unavailable",
        retry_after=30
    ),
    "TENANT_INDEX_NOT_FOUND": ErrorResponse(
        error_code="TENANT_INDEX_NOT_FOUND",
        message="Product index for tenant not found, rebuilding...",
        retry_after=60
    )
}
```

## Testing Strategy

### Unit Testing

#### Frontend Tests
- **Component Testing**: React Testing Library for UI components
- **WebSocket Client**: Mock WebSocket connections and message handling
- **Audio Capture**: Mock MediaRecorder API and blob handling
- **State Management**: Test conversation state and product display logic

#### Backend Tests
- **Authentication Middleware**: Session validation and security headers
- **LangGraph Orchestrator**: Mock external services, test flow execution
- **RAG Service**: Test embedding generation and FAISS operations
- **Tenant Isolation**: Verify data separation across all operations

### Integration Testing

#### API Integration Tests
```python
class TestChatAPI:
    async def test_websocket_authentication(self):
        # Test WebSocket connection with valid/invalid sessions
        pass
    
    async def test_voice_to_text_flow(self):
        # Test complete STT pipeline with mock audio
        pass
    
    async def test_tenant_isolation(self):
        # Verify users from different tenants see different data
        pass

class TestRAGIntegration:
    async def test_product_search_accuracy(self):
        # Test semantic search with known queries and expected results
        pass
    
    async def test_index_rebuilding(self):
        # Test FAISS index reconstruction from product catalog
        pass
```

### End-to-End Testing

#### User Journey Tests
1. **Voice Search Flow**: Record audio → STT → product search → carousel display
2. **Text Clarification Flow**: Ambiguous query → clarifying question → refined search
3. **Multi-turn Conversation**: Context preservation across multiple exchanges
4. **Tenant Switching**: Verify complete data isolation when switching tenants

#### Performance Tests
- **Concurrent Users**: 100+ simultaneous WebSocket connections
- **FAISS Query Latency**: <100ms for semantic search operations
- **Memory Usage**: Monitor embedding cache and index loading
- **WebSocket Throughput**: Message delivery under high load

### Security Testing

#### Authentication & Authorization
- **Session Hijacking**: Verify cookie security attributes
- **CSRF Protection**: Test state-changing operations
- **Rate Limiting**: Verify per-user/IP throttling

#### Data Isolation
- **Tenant Boundary Testing**: Automated tests to verify no cross-tenant data leaks
- **SQL Injection**: Parameterized query validation
- **Input Sanitization**: XSS prevention in chat messages

This comprehensive design provides a robust foundation for implementing the interactive e-commerce chatbot with enterprise-grade security, scalability, and user experience features.