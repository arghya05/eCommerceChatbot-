# RAG Pipeline Sequence Diagram

This document shows the complete flow from UI to FAISS using the RAG pipeline for product search.

## Sequence Diagram

```mermaid
sequenceDiagram
    participant UI as Frontend (Next.js)
    participant WS as WebSocket Handler
    participant LG as LangGraph Orchestrator
    participant OR as OpenRouter Service
    participant AAI as AssemblyAI Service
    participant RAG as RAG Service
    participant CACHE as Cache Service
    participant AZURE as Azure OpenAI Service
    participant FAISS as FAISS Index
    participant FS as File System

    Note over UI,FS: User Search Query Flow

    %% 1. User Input
    UI->>WS: WebSocket Message<br/>{"type": "chat_message", "query": "red dress"}
    
    %% 2. WebSocket Processing
    WS->>WS: Validate Session & Rate Limit
    WS->>LG: process_query(query, conversation_id, auth_context)
    
    Note over LG: LangGraph Pipeline Starts
    
    %% 3. Query Understanding Node
    LG->>LG: _query_understanding_node()
    LG->>OR: generate_response(query_analysis_prompt)
    OR-->>LG: {"intent": "looking for red dress", "is_ambiguous": false, "is_product_related": true}
    LG->>WS: GraphStep(step_type="thinking", message="Understanding your request...")
    WS->>UI: {"type": "chat_response", "step_type": "thinking", "message": "Understanding..."}
    
    %% 4. Conditional Routing (Skip Clarification)
    LG->>LG: _should_clarify() → "retrieve"
    
    %% 5. Retrieve Node
    LG->>LG: _retrieve_node()
    LG->>WS: GraphStep(step_type="searching", message="Searching for products...")
    WS->>UI: {"type": "chat_response", "step_type": "searching", "message": "Searching..."}
    
    %% 6. RAG Service Search
    LG->>RAG: search_products("red dress", "demo_tenant", top_k=20)
    
    %% 7. Get Tenant Index
    RAG->>RAG: get_tenant_index("demo_tenant")
    RAG->>FS: Check if demo_tenant.index exists
    FS-->>RAG: File exists
    RAG->>FS: Load demo_tenant.index
    FS-->>RAG: FAISS Index loaded
    RAG->>FS: Load demo_tenant.metadata.json
    FS-->>RAG: Metadata loaded
    
    %% 8. Generate Query Embedding
    RAG->>RAG: _generate_cached_single_embedding("red dress", "demo_tenant")
    RAG->>CACHE: cache_get(tenant_id, cache_key, EMBEDDING)
    CACHE-->>RAG: null (cache miss)
    RAG->>AZURE: generate_single_embedding("red dress")
    AZURE-->>RAG: [0.1, 0.2, 0.3, ..., 0.9] (1536-dim vector)
    RAG->>CACHE: cache_set(tenant_id, cache_key, embedding, ttl=3600)
    
    %% 9. FAISS Vector Search
    RAG->>RAG: Normalize query vector for cosine similarity
    RAG->>FAISS: index.search(query_vector, top_k=20)
    FAISS-->>RAG: (scores=[0.85, 0.78, 0.72, ...], indices=[42, 156, 89, ...])
    
    %% 10. Convert Results to ProductMatch
    RAG->>RAG: Convert FAISS results to ProductMatch objects
    RAG->>RAG: Get product metadata from index metadata
    RAG-->>LG: List[ProductMatch] (20 products with scores)
    
    %% 11. Rank Node
    LG->>LG: _rank_node()
    LG->>OR: generate_response(ranking_prompt + product_list)
    OR-->>LG: {"ranked_indices": [0, 3, 1, 7, 2, ...], "reasoning": "..."}
    LG->>LG: Apply ranking to get top 10 products
    
    %% 12. Answer Node
    LG->>LG: _answer_node()
    LG->>OR: generate_response(final_response_prompt + top_products)
    OR-->>LG: "I found some beautiful red dresses that would be perfect for you..."
    
    %% 13. Final Response
    LG->>WS: GraphStep(step_type="responding", message="Final response", products=top_10, is_final=true)
    WS->>UI: {"type": "chat_response", "step_type": "responding", "message": "I found...", "products": [...], "is_final": true}
    
    %% 14. UI Display
    UI->>UI: Display chat message + product carousel
    
    Note over UI,FS: Complete Pipeline Execution

    %% Alternative Flow: Cache Hit
    Note over RAG,CACHE: Alternative: Cache Hit Flow
    RAG->>CACHE: cache_get(tenant_id, "search_result:query_hash", SEARCH_RESULT)
    CACHE-->>RAG: Cached ProductMatch results
    RAG-->>LG: Return cached results (skip FAISS search)

    %% Alternative Flow: Clarification Needed
    Note over LG,UI: Alternative: Clarification Flow
    LG->>LG: _should_clarify() → "clarify" (if ambiguous)
    LG->>LG: _clarify_node()
    LG->>OR: generate_response(clarification_prompt)
    OR-->>LG: {"question": "What occasion?", "options": ["casual", "formal", "party"]}
    LG->>WS: GraphStep(step_type="clarifying", message="What occasion?", is_final=false)
    WS->>UI: Show clarification question with options
    UI->>WS: {"type": "clarification_response", "clarification": "formal wedding"}
    WS->>LG: Continue with user_clarification
    LG->>LG: Combine original query + clarification → "red dress formal wedding"
```

## Key Components Explained

### 1. **Frontend (Next.js)**
- Sends WebSocket messages with user queries
- Receives streaming responses and displays them
- Shows product carousel with search results

### 2. **WebSocket Handler**
- Manages real-time connections
- Validates sessions and rate limits
- Streams LangGraph execution steps to UI

### 3. **LangGraph Orchestrator**
- Implements deterministic conversation flow
- Routes through: Understanding → Clarify → Retrieve → Rank → Answer
- Streams progress updates to WebSocket

### 4. **RAG Service**
- Manages tenant-isolated FAISS indexes
- Handles embedding generation and caching
- Performs semantic vector search

### 5. **Cache Service**
- Caches embeddings (1 hour TTL)
- Caches search results (10 minutes TTL)
- Tenant-isolated cache keys

### 6. **FAISS Index**
- Stores product embeddings as vectors
- Performs fast similarity search
- Separate index per tenant

## Data Flow Details

### Query Processing Steps:
1. **Input Validation**: WebSocket validates message format and rate limits
2. **Query Understanding**: LLM analyzes intent and ambiguity
3. **Conditional Routing**: Decides if clarification needed
4. **Product Retrieval**: Semantic search using embeddings
5. **Result Ranking**: LLM ranks products by relevance
6. **Response Generation**: LLM creates final user-friendly response

### Caching Strategy:
- **Embeddings**: Cached for 1 hour per tenant
- **Search Results**: Cached for 10 minutes per query
- **FAISS Indexes**: Loaded in memory with LRU eviction

### Tenant Isolation:
- Separate FAISS index files per tenant
- Cache keys prefixed with tenant ID
- No cross-tenant data leakage

## Performance Optimizations

1. **Embedding Caching**: Avoids regenerating embeddings for same text
2. **Index Caching**: Keeps frequently used indexes in memory
3. **Search Result Caching**: Caches complete search results
4. **Streaming Responses**: Shows progress to users immediately
5. **Batch Processing**: Generates multiple embeddings efficiently

## Error Handling

- **Index Not Found**: Graceful fallback with empty results
- **Azure OpenAI Errors**: Falls back to mock embedding service
- **FAISS Errors**: Logs errors and returns empty results
- **WebSocket Disconnects**: Stops processing gracefully

This architecture ensures fast, scalable, and tenant-isolated product search with real-time user feedback.