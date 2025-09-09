# Requirements Document

## Introduction

This feature implements an interactive e-commerce catalog chatbot that supports both text and voice input, provides intelligent product recommendations using RAG (Retrieval-Augmented Generation), and displays results in a scrollable product carousel within the chat interface. The system uses LangGraph for deterministic orchestration with a pipeline of Query Understanding → Clarify → Retrieve → Rank → Answer, enhanced with Faiss vector database and Azure OpenAI embeddings for semantic search.

## Technical Stack Requirements

The system must be built using the following specific technologies and services:

**Frontend Stack:**
- Next.js with App Router
- TailwindCSS for styling
- WebSocket client for real-time communication
- Native browser audio recording APIs

**Backend Stack:**
- FastAPI framework
- WebSocket support for streaming responses
- LangGraph for orchestration flow

**AI/ML Services:**
- LLM Provider: OpenRouter → google/gemini-2.5-flash-lite
- Speech-to-Text: AssemblyAI API
- Embeddings: Azure OpenAI embeddings
- Vector Database: Faiss for similarity search

**Development Environment:**
- Python virtual environment must be created before installing any Python packages
- Node.js environment for Next.js frontend development

**Project Structure:**
```
project/
├── frontend/                   # Next.js frontend
│   ├── app/                    # App Router pages
│   ├── components/             # Chat, carousel, audio recorder
│   ├── utils/                  # WebSocket client
│   └── styles/                 # TailwindCSS
├── backend/                    # FastAPI backend
│   ├── main.py                 # FastAPI entrypoint
│   ├── routers/                # WebSocket + REST routes
│   ├── services/               # STT, LLM, embeddings, RAG logic
│   ├── models/                 # Pydantic schemas
│   ├── langgraph_flow.py       # Orchestration flow
│   └── catalog/                # Product JSON + FAISS index builder
├── data/
│   └── product_catalog.json    # ~100 dummy products
├── .env
└── README.md
```

## Requirements

### Requirement 1

**User Story:** As a customer, I want to interact with the chatbot using voice input, so that I can search for products hands-free while multitasking.

#### Acceptance Criteria

1. WHEN a user clicks the audio recording button THEN the system SHALL capture audio from the microphone
2. WHEN audio recording is active THEN the system SHALL provide visual feedback indicating recording status
3. WHEN the user stops recording THEN the system SHALL send the audio blob to the backend via POST /api/voice-to-text
4. WHEN the backend receives audio THEN it SHALL forward the audio to AssemblyAI for transcription
5. WHEN STT processing completes THEN the system SHALL return the transcript as JSON response
6. IF STT fails THEN the system SHALL return an appropriate error message to the user

### Requirement 2

**User Story:** As a customer, I want to chat with the bot using text input, so that I can search for products when voice input is not convenient.

#### Acceptance Criteria

1. WHEN a user types a message in the chat input THEN the system SHALL accept text queries
2. WHEN a user submits a text query THEN the system SHALL send it via WebSocket to /ws/chat endpoint
3. WHEN the backend receives a text query THEN it SHALL process it through the LangGraph orchestration pipeline
4. WHEN processing completes THEN the system SHALL stream the response back to the frontend in real-time

### Requirement 3

**User Story:** As a customer, I want the chatbot to ask clarifying questions when my query is ambiguous, so that I receive more relevant product recommendations.

#### Acceptance Criteria

1. WHEN the query understanding step detects ambiguous intent THEN the system SHALL generate a clarifying question
2. WHEN a clarifying question is generated THEN the system SHALL present it to the user in the chat interface
3. WHEN the user responds to a clarifying question THEN the system SHALL combine the original query with the clarification
4. WHEN sufficient context is gathered THEN the system SHALL proceed to product retrieval
5. IF multiple clarifications are needed THEN the system SHALL ask follow-up questions sequentially

### Requirement 4

**User Story:** As a customer, I want to see product recommendations in a scrollable carousel format, so that I can easily browse through multiple options without cluttering the chat interface.

#### Acceptance Criteria

1. WHEN product results are returned THEN the system SHALL display them in a horizontal scrollable carousel
2. WHEN displaying products THEN each product card SHALL show name, description, image, available sizes, colors, and style
3. WHEN there are more than 5 products THEN the carousel SHALL be scrollable horizontally
4. WHEN a user hovers over a product card THEN the system SHALL provide visual feedback
5. WHEN a user clicks on a product THEN the system SHALL display detailed product information

### Requirement 5

**User Story:** As a customer, I want the chatbot to provide intelligent product recommendations based on semantic understanding of my queries, so that I find relevant products even when using natural language.

#### Acceptance Criteria

1. WHEN a product query is processed THEN the system SHALL use Azure OpenAI embeddings to convert the query to vector representation
2. WHEN query embedding is complete THEN the system SHALL search the Faiss vector index for semantically similar products
3. WHEN similar products are found THEN the system SHALL rank them by relevance score
4. WHEN ranking is complete THEN the system SHALL pass top-N results to the LLM for answer generation
5. WHEN the LLM generates a response THEN it SHALL include contextual information about why products were recommended

### Requirement 6

**User Story:** As a system administrator, I want the product catalog to be easily maintainable and searchable, so that new products can be added and existing ones updated efficiently.

#### Acceptance Criteria

1. WHEN the system starts THEN it SHALL load product data from /data/product_catalog.json. Later stage we would change this to some table from database.
2. WHEN product data is loaded THEN the system SHALL generate embeddings using Azure OpenAI for all product descriptions
3. WHEN embeddings are generated THEN the system SHALL build and persist a Faiss vector index
4. WHEN new products are added to the catalog THEN the system SHALL automatically update the vector index
5. IF the catalog file is updated THEN the system SHALL rebuild the index on next startup

### Requirement 7

**User Story:** As a customer, I want real-time responses from the chatbot, so that the conversation feels natural and responsive.

#### Acceptance Criteria

1. WHEN a query is submitted THEN the system SHALL establish a WebSocket connection for streaming responses
2. WHEN the LangGraph pipeline processes a query THEN intermediate steps SHALL be streamed to the frontend
3. WHEN streaming responses THEN the system SHALL maintain connection stability and handle reconnections
4. WHEN the final response is complete THEN the system SHALL close the streaming session gracefully
5. IF the WebSocket connection fails THEN the system SHALL attempt automatic reconnection

### Requirement 8

**User Story:** As a developer, I want the system to use a deterministic orchestration flow, so that the chatbot behavior is predictable and debuggable.

#### Acceptance Criteria

1. WHEN a query enters the system THEN it SHALL follow the exact pipeline: Query Understanding → Clarify → Retrieve → Rank → Answer
2. WHEN each pipeline step completes THEN the system SHALL log the step execution and results
3. WHEN an error occurs in any step THEN the system SHALL handle it gracefully and provide meaningful error messages
4. WHEN the pipeline executes THEN each step SHALL have clear input/output contracts
5. IF a step fails THEN the system SHALL not proceed to subsequent steps and SHALL return an appropriate error response

### Requirement 9

**User Story:** As a customer, I want the chatbot interface to be responsive and work well on both desktop and mobile devices, so that I can shop from any device.

#### Acceptance Criteria

1. WHEN the chat interface loads THEN it SHALL be responsive across desktop, tablet, and mobile screen sizes
2. WHEN using mobile devices THEN the audio recording button SHALL be easily accessible and functional
3. WHEN the product carousel displays THEN it SHALL adapt to different screen sizes appropriately
4. WHEN typing on mobile THEN the chat input SHALL not be obscured by the virtual keyboard
5. WHEN scrolling through products THEN the carousel SHALL support both touch and mouse interactions

### Requirement 10

**User Story:** As a developer, I want the system to use specific API endpoints and models as defined in the technical requirements, so that the implementation meets the exact specifications.

#### Acceptance Criteria

1. WHEN implementing STT functionality THEN the system SHALL use AssemblyAI API for speech-to-text transcription
2. WHEN implementing LLM responses THEN the system SHALL use OpenRouter with google/gemini-2.5-flash-lite model
3. WHEN generating embeddings THEN the system SHALL use Azure OpenAI embeddings service
4. WHEN setting up API endpoints THEN the system SHALL implement /ws/chat for WebSocket communication and /api/voice-to-text for STT
5. WHEN configuring environment variables THEN the system SHALL support OPENROUTER_API_KEY, OPENROUTER_BASE_URL, ASSEMBLYAI_KEY, AZURE_OPENAI_API_KEY, AZURE_OPENAI_ENDPOINT, and AZURE_OPENAI_EMBEDDING_MODEL
6. WHEN building the product catalog THEN the system SHALL support approximately 100 dummy products with fields: id, name, description, image_url, size, color, style

### Requirement 11

**User Story:** As a system administrator, I want proper error handling and logging throughout the system, so that issues can be quickly identified and resolved. Make sure the logging shows both error and files with line number, so that it is easy to find issues.

#### Acceptance Criteria

1. WHEN any API call fails THEN the system SHALL log the error with appropriate detail level including file name and line number
2. WHEN STT processing fails THEN the system SHALL provide a user-friendly error message
3. WHEN the vector database is unavailable THEN the system SHALL gracefully degrade functionality
4. WHEN LLM API calls fail THEN the system SHALL retry with exponential backoff
5. WHEN critical errors occur THEN the system SHALL maintain chat functionality where possible

### Requirement 12

**User Story:** As a customer, I want the system to follow a specific conversation flow that handles both voice and text input seamlessly, so that I get consistent and reliable responses regardless of input method.

#### Acceptance Criteria

1. WHEN a user provides voice input THEN the system SHALL follow: Audio Input → STT via AssemblyAI → Query Understanding → Clarify (if needed) → Retrieve → Rank → Answer → Product Carousel Display
2. WHEN a user provides text input THEN the system SHALL follow: Text Input → Query Understanding → Clarify (if needed) → Retrieve → Rank → Answer → Product Carousel Display
3. WHEN the system processes any query THEN it SHALL use the LangGraph orchestration to ensure deterministic flow execution
4. WHEN retrieving products THEN the system SHALL query the Faiss vector index using Azure OpenAI embeddings for semantic similarity
5. WHEN generating the final answer THEN the system SHALL use OpenRouter's google/gemini-2.5-flash-lite model to create contextual responses with product recommendations

### Requirement 13

**User Story:** As a developer, I want proper environment setup instructions and dependency management, so that the project can be set up consistently across different development environments.

#### Acceptance Criteria

1. WHEN setting up the project THEN a Python virtual environment SHALL be created before installing any Python packages
2. WHEN installing backend dependencies THEN the system SHALL use the virtual environment to avoid conflicts with system packages
3. WHEN setting up the frontend THEN Node.js and npm/yarn SHALL be properly configured
4. WHEN configuring the project THEN environment variables SHALL be properly documented and validated
5. WHEN running the application THEN both frontend and backend SHALL start successfully in their respective environments

### Requirement 14

**User Story:** As a system administrator, I want proper session management and multitenancy support, so that user data is isolated and secure across different tenants and sessions.

#### Acceptance Criteria

1. WHEN a user logs in THEN the system SHALL create a server-side session in SQLite with proper cookie attributes (HttpOnly, Secure, SameSite=Lax|Strict, Path=/, __Host- prefix)
2. WHEN handling HTTP/WebSocket requests THEN the system SHALL bind each request to an authenticated user and tenant using middleware
3. WHEN storing conversation data THEN the system SHALL use SQLite tables: users, sessions, conversations with proper foreign key relationships
4. WHEN performing RAG retrieval THEN the system SHALL use one FAISS index per tenant stored separately on disk to ensure complete tenant isolation and prevent cross-tenant data leaks
5. WHEN querying FAISS indexes THEN the system SHALL open only the specific tenant's index for both query and upsert operations, never searching across tenant boundaries
6. IF a global index approach is considered THEN the system SHALL NOT implement it due to cross-tenant leakage risks; tenant separation at the index level is mandatory
7. WHEN caching responses THEN all cache keys SHALL be prefixed with {tenant_id}:{user_id} to ensure proper isolation
8. WHEN establishing WebSocket connections THEN authentication SHALL be performed via session cookies, not query parameters
9. WHEN logging system events THEN logs SHALL include request_id, user_id, tenant_id but never session IDs or raw cookies
10. WHEN running acceptance tests THEN the system SHALL verify cookie flags, WebSocket authentication, user isolation, conversation threading, and concurrent access safety
11. WHEN testing tenant isolation THEN user A and user B from different tenants SHALL never see each other's conversation history or RAG results, verified by seeded per-tenant FAISS indexes

### Requirement 15

**User Story:** As a security-conscious administrator, I want comprehensive security measures implemented throughout the system, so that user data and sessions are protected against common web vulnerabilities.

#### Acceptance Criteria

1. WHEN implementing session management THEN the system SHALL follow OWASP Session Management guidelines for cookie security
2. WHEN handling state-changing HTTP routes THEN the system SHALL implement CSRF protection even with SameSite cookies
3. WHEN rate limiting THEN the system SHALL apply limits per {user_id, IP} for both HTTP and WebSocket message frequency
4. WHEN unauthorized WebSocket access is attempted THEN the system SHALL close connections with code 401
5. WHEN session timeouts occur THEN the system SHALL implement both idle and absolute timeouts with proper cleanup

### Requirement 16

**User Story:** As a developer, I want proper data model and persistence layer design, so that the system can handle multiple tenants and users efficiently.

#### Acceptance Criteria

1. WHEN designing the database schema THEN the system SHALL implement tables: users(id, email, tenant_id, created_at), sessions(id, user_id, tenant_id, ip, user_agent, created_at, last_seen, expires_at), conversations(id, user_id, tenant_id, thread_id, title, created_at)
2. WHEN storing FAISS indexes THEN they SHALL be persisted per tenant on disk (./faiss/{tenant_id}.index)
3. WHEN using LangGraph THEN the system SHALL create one thread_id per conversation with SQLite checkpointer for state persistence
4. WHEN handling concurrent access THEN FAISS reads SHALL be thread-safe and writes SHALL use mutual exclusion
5. WHEN implementing observability THEN the system SHALL emit metrics for auth_success/failed, ws_active, faiss_query_latency, faiss_index_load_ms, graph_run_ms

### Requirement 17

**User Story:** As a security administrator, I want absolute tenant isolation at every system layer, so that no tenant can access another tenant's data under any circumstances.

#### Acceptance Criteria

1. WHEN storing FAISS vector indexes THEN each tenant SHALL have a completely separate index file (./faiss/{tenant_id}.index) with no shared data structures
2. WHEN performing vector searches THEN the system SHALL load and query only the requesting tenant's FAISS index, never searching across tenant boundaries
3. WHEN a tenant performs RAG retrieval THEN the system SHALL NOT use global indexes or post-filtering approaches that could leak cross-tenant data
4. WHEN caching embeddings or search results THEN all cache keys SHALL include tenant_id prefix to prevent cross-tenant cache hits
5. WHEN storing conversation history THEN all database queries SHALL include tenant_id in WHERE clauses to ensure data isolation
6. WHEN handling concurrent requests THEN tenant isolation SHALL be maintained even under high load with proper locking mechanisms
7. WHEN implementing FAISS operations THEN writes SHALL be serialized per tenant to prevent index corruption while maintaining tenant boundaries