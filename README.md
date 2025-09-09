# Interactive E-commerce Catalog Chatbot

An AI-powered chatbot that supports both text and voice input for product search and recommendations using RAG (Retrieval-Augmented Generation) with LangGraph orchestration.

## Tech Stack

- **Frontend**: Next.js with TypeScript, TailwindCSS
- **Backend**: FastAPI with WebSocket support
- **AI Services**: OpenRouter (LLM), AssemblyAI (STT), Azure OpenAI (Embeddings)
- **Vector Database**: FAISS
- **Orchestration**: LangGraph
- **Database**: SQLite

## Project Structure

```
project/
├── frontend/                   # Next.js frontend
│   ├── src/app/               # App Router pages
│   ├── components/            # Chat, carousel, audio recorder
│   ├── utils/                 # WebSocket client
│   └── styles/                # TailwindCSS
├── backend/                   # FastAPI backend
│   ├── main.py               # FastAPI entrypoint
│   ├── routers/              # WebSocket + REST routes
│   ├── services/             # STT, LLM, embeddings, RAG logic
│   ├── models/               # Pydantic schemas
│   ├── langgraph_flow.py     # Orchestration flow
│   └── catalog/              # Product JSON + FAISS index builder
├── data/
│   └── product_catalog.json  # ~100 dummy products
├── venv/                     # Python virtual environment
├── .env                      # Environment variables
└── README.md
```

## Setup Instructions

### Prerequisites

- Python 3.12+
- Node.js 18+
- npm or yarn

### Backend Setup

1. **Create and activate Python virtual environment** (already done):
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

2. **Install Python dependencies** (already done):
   ```bash
   pip install -r backend/requirements.txt
   ```

### Frontend Setup

1. **Navigate to frontend directory**:
   ```bash
   cd frontend
   ```

2. **Install Node.js dependencies**:
   ```bash
   npm install
   ```

### Environment Configuration

1. **Copy environment template**:
   ```bash
   cp .env.template .env
   ```

2. **Configure environment variables** in `.env`:
   - Add your OpenRouter API key (for LLM)
   - Add your AssemblyAI API key (for speech-to-text)
   - Add your Azure OpenAI credentials (for embeddings)
   - Update other settings as needed

> **Migration Note:** We recently migrated from OpenRouter STT to AssemblyAI for improved speech recognition. See [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md) for details.

### Running the Application

#### Quick Start (Recommended)

Use the provided shell scripts for easy management:

```bash
# Start both backend and frontend
./start-chatbot.sh

# Check application status
./status-chatbot.sh

# Stop both services
./stop-chatbot.sh
```

#### Manual Start (Alternative)

1. **Start the backend server**:
   ```bash
   source venv/bin/activate
   cd backend
   uvicorn main:app --reload --host 0.0.0.0 --port 8000
   ```

2. **Start the frontend development server**:
   ```bash
   cd frontend
   npm run dev
   ```

#### Access the Application

- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API Documentation: http://localhost:8000/docs

#### Logs

When using the start script, logs are saved to:
- Backend: `logs/backend.log`
- Frontend: `logs/frontend.log`

## Management Scripts

The project includes convenient shell scripts for managing the application:

### Application Management

- **`start-chatbot.sh`** - Starts both backend and frontend services
  - Automatically activates virtual environment
  - Installs frontend dependencies if missing
  - Creates log files and manages process IDs
  - Provides colored output and status updates

- **`stop-chatbot.sh`** - Stops both services gracefully
  - Uses saved process IDs for clean shutdown
  - Falls back to port-based process detection
  - Handles force termination if needed

- **`status-chatbot.sh`** - Shows current application status
  - Displays running processes and PIDs
  - Shows port usage and service URLs
  - Provides log file information
  - Tests backend health endpoint

### Embedding Cache Management

The project includes scripts to clear embedding cache and FAISS indexes when needed:

- **`reset.sh`** - Complete embedding reset (recommended)
  ```bash
  ./reset.sh
  ```
  - Clears all embedding cache entries
  - Removes all FAISS index files
  - Simple one-command solution

- **`clear_embeddings.sh`** - Flexible cache clearing with options
  ```bash
  # Clear everything (cache + FAISS indexes)
  ./clear_embeddings.sh

  # Clear only embedding cache
  ./clear_embeddings.sh cache

  # Clear only FAISS indexes
  ./clear_embeddings.sh faiss

  # Clear cache for specific tenant
  ./clear_embeddings.sh tenant demo_tenant

  # Show help and usage
  ./clear_embeddings.sh --help
  ```

### Search Accuracy Improvements

The project includes enhanced search capabilities for better category-specific results:

- **`rebuild_search_index.sh`** - Rebuild index with enhanced accuracy
  ```bash
  ./rebuild_search_index.sh
  ```
  - Clears existing embeddings and rebuilds with enhanced text processing
  - Improves category-specific searches (shoes, clothing, accessories)
  - Better filtering of irrelevant results
  - Enhanced product categorization

#### Enhanced Search Features

- **Category Detection**: Automatically detects when users search for specific categories
- **Smart Filtering**: Filters out products from unrelated categories
- **Improved Embeddings**: Enhanced text representation for better semantic matching
- **Relevance Boosting**: Boosts scores for category-matched products

#### When to Rebuild Search Index

- **Poor Search Results**: When searches return too many irrelevant items
- **Category Confusion**: When searching for "shoes" returns clothing or other items
- **New Product Data**: After adding products with better category information
- **Search Accuracy Issues**: When users report search results don't match their intent

#### When to Clear Embedding Cache

- **Model Changes**: After switching embedding models
- **Data Updates**: Following significant product catalog changes
- **Performance Issues**: When embeddings seem stale or incorrect
- **Development**: Testing with fresh embeddings

**Note**: After clearing embeddings or rebuilding the index, restart your application. New embeddings will be automatically generated on the first query, which may take longer than usual.

## Development Workflow

This project follows a spec-driven development approach. The implementation is organized into discrete tasks that build incrementally on each other.

### Next Steps

After completing the project setup, proceed with the implementation tasks in order:

1. Implement core data models and database schema
2. Build authentication and session management
3. Create FastAPI backend foundation
4. Implement external service integrations
5. Build RAG service with tenant isolation
6. Continue with remaining tasks...

## Key Features

- **Multi-modal Input**: Text and voice input support
- **Intelligent Search**: Semantic product search using embeddings
- **Real-time Chat**: WebSocket-based streaming responses
- **Product Carousel**: Scrollable product recommendations
- **Tenant Isolation**: Complete data separation between tenants
- **Security**: OWASP-compliant session management
- **Deterministic Flow**: LangGraph orchestration pipeline

## API Endpoints

- `GET /health` - Health check
- `POST /api/voice-to-text` - Speech-to-text conversion
- `WS /ws/chat` - WebSocket chat endpoint
- `POST /auth/login` - User authentication
- `POST /auth/logout` - User logout

## Testing

Run tests using pytest:

```bash
source venv/bin/activate
pytest backend/tests/
```

Frontend tests:

```bash
cd frontend
npm test
```