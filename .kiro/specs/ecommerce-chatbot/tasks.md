# Implementation Plan

- [x] 1. Set up project structure and development environment
  - Create Python virtual environment and install core dependencies (FastAPI, SQLite, pytest)
  - Initialize Next.js frontend with TypeScript and TailwindCSS
  - Set up project directory structure as specified in requirements
  - Create .env template with required environment variables
  - _Requirements: 13.1, 13.2, 13.3, 13.4_

- [x] 2. Implement core data models and database schema
  - Create SQLite database schema for users, sessions, conversations tables
  - Implement Pydantic models for AuthContext, ChatMessage, ChatResponse, Product
  - Write database migration scripts and connection utilities
  - Create unit tests for data models and database operations
  - _Requirements: 16.1, 14.3_

- [x] 3. Build authentication and session management system
  - Implement SessionManager class with create, validate, invalidate, and cleanup methods
  - Create AuthMiddleware for FastAPI to handle session validation on every request
  - Implement secure cookie handling with OWASP-compliant attributes
  - Write unit tests for session management and authentication middleware
  - _Requirements: 14.1, 15.1, 15.2_

- [x] 4. Create FastAPI backend foundation with basic endpoints
  - Set up FastAPI application with middleware integration
  - Implement /auth/login and /auth/logout endpoints
  - Create basic health check endpoint for database connectivity
  - Write integration tests for authentication endpoints
  - _Requirements: 10.4, 14.2_

- [x] 5. Implement external service integrations
  - Create OpenRouterService class for LLM API calls
  - Create AssemblyAIService class for STT API calls
  - Implement AzureOpenAIService for embeddings generation
  - Add error handling with exponential backoff retry logic
  - Write unit tests with mocked external service responses
  - _Requirements: 1.4, 1.5, 2.3, 5.1, 10.1, 10.2_

- [x] 6. Build RAG service with tenant-isolated FAISS indexes
  - Implement RAGService class with tenant-specific index management
  - Create methods for loading, searching, and updating per-tenant FAISS indexes
  - Implement product embedding generation and index persistence
  - Write unit tests for FAISS operations and tenant isolation
  - _Requirements: 5.2, 5.3, 17.1, 17.2, 17.3_

- [x] 7. Create product catalog management system
  - Generate ~100 dummy products JSON file with required fields (id, name, description, image_url, size, color, style)
  - Implement catalog loading and FAISS index building functionality
  - Create product search and ranking algorithms
  - Write tests for product catalog operations and search accuracy
  - _Requirements: 6.1, 6.2, 6.3, 10.6_

- [x] 8. Implement LangGraph orchestration flow
  - Create LangGraphOrchestrator class with query understanding, clarify, retrieve, rank, answer nodes
  - Implement conditional routing for ambiguous queries and clarification flow
  - Set up SQLite checkpointer for conversation state persistence
  - Write unit tests for each graph node and flow execution
  - _Requirements: 8.1, 8.2, 12.1, 12.3, 16.3_

- [x] 9. Build WebSocket handler for real-time chat streaming
  - Implement ChatWebSocketHandler with connection management and message processing
  - Integrate session validation for WebSocket connections
  - Add streaming support for LangGraph execution steps
  - Write integration tests for WebSocket authentication and message flow
  - _Requirements: 7.1, 7.2, 7.3, 14.8, 15.4_

- [x] 10. Create voice-to-text API endpoint
  - Implement /api/voice-to-text POST endpoint for audio processing
  - Add audio file validation and AssemblyAI STT integration
  - Implement error handling for STT failures
  - Write integration tests with mock audio data
  - _Requirements: 1.3, 1.4, 1.6_

- [x] 11. Build Next.js frontend chat interface
  - Create ChatInterface component with message display and input handling
  - Implement WebSocket client service with reconnection logic
  - Add loading states and error handling for chat interactions
  - Write component tests using React Testing Library
  - _Requirements: 2.1, 2.2, 7.4, 9.1_

- [x] 12. Implement audio capture functionality
  - Create AudioCapture component using browser MediaRecorder API
  - Add visual feedback for recording status and audio level indicators
  - Implement audio blob creation and upload to backend
  - Write tests for audio capture with mocked MediaRecorder
  - _Requirements: 1.1, 1.2, 9.2_

- [x] 13. Build product carousel component
  - Create ProductCarousel component with horizontal scrolling
  - Implement responsive design for desktop, tablet, and mobile
  - Add product card interactions and selection handling
  - Write component tests for carousel functionality and responsiveness
  - _Requirements: 4.1, 4.2, 4.3, 4.4, 9.3, 9.4_

- [x] 14. Implement clarification question handling
  - Add clarification question display in chat interface
  - Implement user response handling and query combination logic
  - Integrate clarification flow with LangGraph orchestration
  - Write end-to-end tests for clarification scenarios
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5_

- [x] 15. Add comprehensive error handling and logging
  - Implement structured logging with request_id, user_id, tenant_id
  - Add error response formatting and user-friendly error messages
  - Create error recovery mechanisms for service failures
  - Write tests for error scenarios and logging output
  - _Requirements: 11.1, 11.2, 11.3, 11.4, 11.5_

- [x] 16. Implement caching system with tenant isolation
  - Add cache key prefixing with {tenant_id}:{user_id} for all cached data
  - Implement TTL-based cache expiration for responses and embeddings
  - Create cache invalidation mechanisms for product updates
  - Write tests for cache isolation and expiration behavior
  - _Requirements: 14.7, 17.4_

- [x] 17. Add rate limiting and security measures
  - Implement per-user and per-IP rate limiting for HTTP and WebSocket requests
  - Add CSRF protection for state-changing endpoints
  - Implement request validation and input sanitization
  - Write security tests for rate limiting and CSRF protection
  - _Requirements: 15.3, 15.2_

- [x] 18. Create observability and monitoring
  - Implement metrics collection for auth_success/failed, ws_active, faiss_query_latency
  - Add health check endpoints for service dependencies
  - Create performance monitoring for LangGraph execution times
  - Write tests for metrics collection and health check functionality
  - _Requirements: 16.5_

- [x] 19. Implement tenant isolation acceptance tests
  - Create automated tests to verify complete data separation between tenants
  - Test FAISS index isolation with seeded per-tenant data
  - Verify conversation history isolation across tenant boundaries
  - Add concurrent access tests to ensure tenant boundaries under load
  - _Requirements: 14.11, 17.5, 17.6, 17.7_

- [ ] 20. Build end-to-end integration tests
  - Create complete user journey tests for voice and text input flows
  - Test multi-turn conversation with context preservation
  - Implement performance tests for concurrent WebSocket connections
  - Add automated testing for the complete Query Understanding → Clarify → Retrieve → Rank → Answer pipeline
  - _Requirements: 12.1, 12.2, 12.4, 12.5_

- [ ] 21. Add production deployment configuration
  - Create Docker containers for frontend and backend services
  - Set up environment-specific configuration management
  - Implement database migration scripts for production deployment
  - Create deployment documentation and startup scripts
  - _Requirements: 13.5_

- [ ] 22. Perform final integration and acceptance testing
  - Run complete test suite including unit, integration, and end-to-end tests
  - Verify all OWASP security requirements are met
  - Test system performance under expected load conditions
  - Validate all requirements are satisfied through automated testing
  - _Requirements: 14.10, 15.1, 15.4_