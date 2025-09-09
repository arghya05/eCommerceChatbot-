"""
LangGraph orchestration flow for the e-commerce chatbot.

This module implements a deterministic conversation flow using LangGraph:
Query Understanding → Clarify → Retrieve → Rank → Answer

The flow handles both text and voice input, manages conversation state,
and provides streaming responses with product recommendations.
"""

import asyncio
import json
import logging
import time
import uuid
from typing import Dict, List, Optional, Any, AsyncIterator, Literal
import re
from datetime import datetime

from langgraph.graph import StateGraph, END
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from pydantic import BaseModel, Field

from models.auth import AuthContext
from models.chat import ChatMessage, ChatResponse, ClarificationQuestion
from models.product import Product, ProductMatch
from services.openrouter_service import OpenRouterService, OpenRouterError
from services.rag_service import RAGService, RAGServiceError, TenantIndexNotFoundError
from services.metrics_service import metrics_service
from database import get_db_context

logger = logging.getLogger(__name__)


class GraphState(BaseModel):
    """State model for the LangGraph conversation flow."""
    # Input
    query: str = Field(..., description="User's original query")
    conversation_id: str = Field(..., description="Conversation ID")
    thread_id: str = Field(..., description="LangGraph thread ID")
    auth_context: AuthContext = Field(..., description="Authentication context")
    
    # Processing state
    understood_intent: Optional[str] = Field(None, description="Understood user intent")
    is_ambiguous: bool = Field(False, description="Whether query needs clarification")
    is_greeting: bool = Field(False, description="Whether query is a greeting/salutation")
    is_product_related: bool = Field(True, description="Whether query is about product/catalog shopping")
    clarification_question: Optional[str] = Field(None, description="Generated clarification question")
    clarification_options: Optional[List[str]] = Field(None, description="Clarification options")
    user_clarification: Optional[str] = Field(None, description="User's clarification response")
    combined_query: Optional[str] = Field(None, description="Original query + clarification")
    
    # RAG results
    product_matches: List[ProductMatch] = Field(default_factory=list, description="Retrieved product matches")
    ranked_products: List[Product] = Field(default_factory=list, description="Final ranked products")
    
    # Output
    final_response: Optional[str] = Field(None, description="Final chatbot response")
    step_type: Literal["thinking", "clarifying", "searching", "responding"] = Field("thinking", description="Current step type")
    
    # Metadata
    processing_start_time: float = Field(default_factory=time.time, description="Processing start timestamp")
    step_times: Dict[str, float] = Field(default_factory=dict, description="Step execution times")
    
    class Config:
        arbitrary_types_allowed = True


class GraphStep(BaseModel):
    """Represents a single step in the graph execution for streaming."""
    step_type: Literal["thinking", "clarifying", "searching", "responding"]
    message: str
    products: List[Product] = Field(default_factory=list)
    conversation_id: str
    is_final: bool = False
    metadata: Dict[str, Any] = Field(default_factory=dict)


class LangGraphOrchestrator:
    """
    LangGraph orchestrator for deterministic conversation flow.
    
    Implements the pipeline: Query Understanding → Clarify → Retrieve → Rank → Answer
    with conditional routing for ambiguous queries and clarification handling.
    """
    
    def __init__(
        self,
        openrouter_service: OpenRouterService,
        rag_service: RAGService,
        checkpointer_db_path: str = "data/langgraph_checkpoints.db"
    ):
        """
        Initialize the LangGraph orchestrator.
        
        Args:
            openrouter_service: Service for LLM interactions
            rag_service: Service for product retrieval
            checkpointer_db_path: Path to SQLite database for checkpointing
        """
        self.openrouter_service = openrouter_service
        self.rag_service = rag_service
        
        # Store checkpointer path for future use (when checkpointer is available)
        self.checkpointer_db_path = checkpointer_db_path
        self.checkpointer = None  # Will be implemented when SQLite checkpointer is available
        
        # Build the graph
        self.graph = self._build_graph()
        
        logger.info("LangGraph orchestrator initialized")
    
    def _build_graph(self) -> StateGraph:
        """Build the LangGraph state graph with all nodes and edges."""
        # Create the graph
        workflow = StateGraph(GraphState)
        
        # Add nodes
        workflow.add_node("query_understanding", self._query_understanding_node)
        workflow.add_node("clarify", self._clarify_node)
        workflow.add_node("retrieve", self._retrieve_node)
        workflow.add_node("rank", self._rank_node)
        workflow.add_node("answer", self._answer_node)
        
        # Set entry point
        workflow.set_entry_point("query_understanding")
        
        # Add conditional edges
        workflow.add_conditional_edges(
            "query_understanding",
            self._should_clarify,
            {
                "clarify": "clarify",
                "retrieve": "retrieve",
                "answer": "answer"
            }
        )
        
        workflow.add_edge("clarify", "retrieve")
        workflow.add_edge("retrieve", "rank")
        workflow.add_edge("rank", "answer")
        workflow.add_edge("answer", END)
        
        # Compile the graph (checkpointer will be added when available)
        return workflow.compile()
    
    async def _query_understanding_node(self, state: GraphState) -> GraphState:
        """
        Node for understanding user query and determining if clarification is needed.
        
        Args:
            state: Current graph state
            
        Returns:
            Updated state with understood intent and ambiguity flag
        """
        logger.debug(f"Query understanding node - query: '{state.query}'")
        start_time = time.time()
        
        try:
            # Detect simple greetings early and short-circuit expensive LLM calls
            query_lower = state.query.lower().strip()
            greeting_patterns = [
                r"\bhello\b",
                r"\bhi\b",
                r"\bhey\b",
                r"\bgreetings\b",
                r"\bgood (morning|afternoon|evening)\b",
                r"\bnamaste\b"
            ]
            if any(re.search(pattern, query_lower) for pattern in greeting_patterns):
                state.is_greeting = True
                state.understood_intent = "greeting"
                state.is_ambiguous = False
                state.is_product_related = False  # Treat greetings as non-product small talk
                state.step_times["query_understanding"] = time.time() - start_time
                logger.info("Greeting detected in query; skipping query understanding LLM call")
                return state

            # Use LLM to understand the query and determine if it's ambiguous and product-related
            messages = [
                {
                    "role": "system",
                    "content": """You are an AI assistant helping customers find products in an e-commerce catalog.

Your task is to analyze the user's query and determine:
1. The user's intent (what they're looking for)
2. Whether the query is ambiguous and needs clarification
3. Whether the query is product-related (shopping/product/catalog) or general small-talk/conversational

Respond with a JSON object containing:
- "intent": A clear description of what the user wants
- "is_ambiguous": true/false whether clarification is needed
- "is_product_related": true/false whether this is about products/shopping
- "reasoning": Brief explanation of your decision

A query is ambiguous if:
- It's too vague (e.g., "I need something nice")
- Missing key details like occasion, style, or preferences
- Could refer to multiple product categories

A query is NOT ambiguous if:
- It clearly specifies what they want (e.g., "red dress for wedding")
- Contains enough context to search effectively
"""
                },
                {
                    "role": "user",
                    "content": f"Analyze this query: '{state.query}'"
                }
            ]
            
            # Get LLM response
            response_chunks = []
            async for chunk in self.openrouter_service.generate_response(
                messages=messages,
                stream=False,
                temperature=0.3
            ):
                response_chunks.append(chunk)
            
            response_text = "".join(response_chunks).strip()
            
            # Parse JSON response
            try:
                analysis = json.loads(response_text)
                state.understood_intent = analysis.get("intent", state.query)
                state.is_ambiguous = analysis.get("is_ambiguous", False)
                if "is_product_related" in analysis:
                    state.is_product_related = bool(analysis.get("is_product_related", True))
                
                logger.info(
                    f"Query understanding complete - intent: '{state.understood_intent}', "
                    f"ambiguous: {state.is_ambiguous}, product_related: {state.is_product_related}"
                )
                
            except json.JSONDecodeError:
                logger.warning(f"Failed to parse LLM response as JSON: {response_text}")
                # Fallback: assume not ambiguous and use original query
                state.understood_intent = state.query
                state.is_ambiguous = False
                state.is_product_related = True
            
            # Record timing
            state.step_times["query_understanding"] = time.time() - start_time
            
            return state
            
        except OpenRouterError as e:
            logger.error(f"OpenRouter error in query understanding: {e}")
            # Fallback: assume not ambiguous
            state.understood_intent = state.query
            state.is_ambiguous = False
            state.is_product_related = True
            state.step_times["query_understanding"] = time.time() - start_time
            return state
        
        except Exception as e:
            logger.error(f"Unexpected error in query understanding: {e}")
            # Fallback: assume not ambiguous
            state.understood_intent = state.query
            state.is_ambiguous = False
            state.is_product_related = True
            state.step_times["query_understanding"] = time.time() - start_time
            return state
    
    def _should_clarify(self, state: GraphState) -> str:
        """
        Conditional edge function to determine if clarification is needed.
        
        Args:
            state: Current graph state
            
        Returns:
            Next node name ("clarify" or "retrieve")
        """
        if state.is_greeting:
            logger.debug("Greeting detected, routing to answer")
            return "answer"
        # Non-product queries should bypass retrieval/ranking and go straight to answer
        if not state.is_product_related:
            logger.debug("Non-product query detected, routing to answer")
            return "answer"
        if state.is_ambiguous and not state.user_clarification:
            logger.debug("Query is ambiguous, routing to clarification")
            return "clarify"
        else:
            logger.debug("Query is clear, routing to retrieval")
            return "retrieve"
    
    async def _clarify_node(self, state: GraphState) -> GraphState:
        """
        Node for generating clarifying questions when query is ambiguous.
        
        Args:
            state: Current graph state
            
        Returns:
            Updated state with clarification question
        """
        logger.debug("Clarify node - generating clarification question")
        start_time = time.time()
        
        try:
            # Generate clarifying question using LLM
            messages = [
                {
                    "role": "system",
                    "content": """You are an AI assistant helping customers find products. The user's query is ambiguous and needs clarification.

Generate a helpful clarifying question that will help narrow down what they're looking for.

Respond with a JSON object containing:
- "question": A clear, helpful question to ask the user
- "options": An array of 3-4 suggested response options (optional)

Make the question specific and actionable. Focus on key details like:
- Occasion or use case
- Style preferences
- Size or fit requirements
- Color preferences
- Price range

Keep it conversational and friendly."""
                },
                {
                    "role": "user",
                    "content": f"The user said: '{state.query}'\nIntent understood as: '{state.understood_intent}'\n\nGenerate a clarifying question."
                }
            ]
            
            # Get LLM response
            response_chunks = []
            async for chunk in self.openrouter_service.generate_response(
                messages=messages,
                stream=False,
                temperature=0.5
            ):
                response_chunks.append(chunk)
            
            response_text = "".join(response_chunks).strip()
            
            # Parse JSON response
            try:
                clarification = json.loads(response_text)
                state.clarification_question = clarification.get("question", "Could you provide more details about what you're looking for?")
                state.clarification_options = clarification.get("options")
                
                logger.info(f"Generated clarification question: '{state.clarification_question}'")
                
            except json.JSONDecodeError:
                logger.warning(f"Failed to parse clarification response as JSON: {response_text}")
                # Fallback question
                state.clarification_question = "Could you provide more details about what you're looking for?"
                state.clarification_options = None
            
            # Record timing
            state.step_times["clarify"] = time.time() - start_time
            
            return state
            
        except OpenRouterError as e:
            logger.error(f"OpenRouter error in clarification: {e}")
            # Fallback question
            state.clarification_question = "Could you provide more details about what you're looking for?"
            state.clarification_options = None
            state.step_times["clarify"] = time.time() - start_time
            return state
        
        except Exception as e:
            logger.error(f"Unexpected error in clarification: {e}")
            # Fallback question
            state.clarification_question = "Could you provide more details about what you're looking for?"
            state.clarification_options = None
            state.step_times["clarify"] = time.time() - start_time
            return state
    
    async def _retrieve_node(self, state: GraphState) -> GraphState:
        """
        Node for retrieving products from the RAG service.
        
        Args:
            state: Current graph state
            
        Returns:
            Updated state with retrieved product matches
        """
        logger.debug("Retrieve node - searching for products")
        start_time = time.time()
        
        try:
            # Determine the search query
            if state.user_clarification:
                # Combine original query with clarification
                search_query = f"{state.query} {state.user_clarification}"
                state.combined_query = search_query
            else:
                search_query = state.query
            
            logger.info(f"Searching products with query: '{search_query}'")
            
            # Search for products using enhanced RAG service if available
            if hasattr(self.rag_service, 'search_products_with_category_filter'):
                product_matches = await self.rag_service.search_products_with_category_filter(
                    query=search_query,
                    tenant_id=state.auth_context.tenant_id,
                    top_k=15,  # Target 15 final results
                    min_score=0.0  # No threshold for initial retrieval with mock embeddings
                )
            else:
                # Fallback to standard search
                product_matches = await self.rag_service.search_products(
                    query=search_query,
                    tenant_id=state.auth_context.tenant_id,
                    top_k=15,  # Target 15 final results
                    min_score=0.0  # No threshold for initial retrieval with mock embeddings
                )
            
            state.product_matches = product_matches
            
            logger.info(f"Retrieved {len(product_matches)} product matches")
            
            # Record timing
            state.step_times["retrieve"] = time.time() - start_time
            
            return state
            
        except TenantIndexNotFoundError:
            logger.warning(f"No index found for tenant {state.auth_context.tenant_id}")
            state.product_matches = []
            state.step_times["retrieve"] = time.time() - start_time
            return state
        
        except RAGServiceError as e:
            logger.error(f"RAG service error in retrieval: {e}")
            state.product_matches = []
            state.step_times["retrieve"] = time.time() - start_time
            return state
        
        except Exception as e:
            logger.error(f"Unexpected error in retrieval: {e}")
            state.product_matches = []
            state.step_times["retrieve"] = time.time() - start_time
            return state
    
    async def _rank_node(self, state: GraphState) -> GraphState:
        """
        Node for ranking and filtering retrieved products.
        
        Args:
            state: Current graph state
            
        Returns:
            Updated state with ranked products
        """
        logger.debug("Rank node - ranking retrieved products")
        start_time = time.time()
        
        try:
            if not state.product_matches:
                logger.info("No products to rank")
                state.ranked_products = []
                state.step_times["rank"] = time.time() - start_time
                return state
            
            # Use enhanced LLM ranking with category awareness
            search_query = state.combined_query or state.query
            
            # Detect query category for better ranking
            query_lower = search_query.lower()
            detected_category = None
            category_keywords = {
                'shoes': ['shoe', 'shoes', 'boot', 'boots', 'sneaker', 'sneakers', 'sandal', 'sandals',
                         'slipper', 'slippers', 'pump', 'pumps', 'heel', 'heels', 'loafer', 'loafers',
                         'footwear', 'running', 'walking', 'athletic', 'casual', 'formal'],
                'clothing': ['dress', 'dresses', 'shirt', 'shirts', 'pant', 'pants', 'top', 'tops',
                           'blouse', 'blouses', 'sweater', 'sweaters', 'jacket', 'jackets'],
                'accessories': ['bag', 'bags', 'watch', 'watches', 'jewelry', 'belt', 'belts',
                              'purse', 'purses', 'wallet', 'wallets', 'necklace', 'bracelet']
            }
            
            for category, keywords in category_keywords.items():
                if any(keyword in query_lower for keyword in keywords):
                    detected_category = category
                    break
            
            # Prepare enhanced product information for LLM
            products_info = []
            for i, match in enumerate(state.product_matches[:15]):  # Limit to top 15 for LLM processing
                product = match.product
                
                # Extract category from product name/description
                product_text = f"{product.name} {product.description}".lower()
                product_category = None
                for category, keywords in category_keywords.items():
                    if any(keyword in product_text for keyword in keywords):
                        product_category = category
                        break
                
                products_info.append({
                    "index": i,
                    "name": product.name,
                    "description": product.description[:200] + "..." if len(product.description) > 200 else product.description,
                    "style": product.style,
                    "colors": product.color,
                    "sizes": product.size,
                    "score": match.score,
                    "category": product_category or "general"
                })
            
            # Enhanced ranking prompt with strict category filtering
            category_instruction = ""
            if detected_category:
                category_instruction = f"\n\nCRITICAL: The user is specifically searching for {detected_category}. You MUST exclude ALL products that are not in the {detected_category} category. Only return products that are genuinely {detected_category} items."
            
            messages = [
                {
                    "role": "system",
                    "content": f"""You are an AI assistant helping rank products for an e-commerce search with strict category filtering.

Given a user query and a list of products with similarity scores, rank the products by relevance to the user's needs.

STRICT FILTERING RULES:
1. If the user searches for a specific category (shoes, clothing, accessories), you MUST ONLY include products from that exact category
2. EXCLUDE any product that doesn't match the requested category, regardless of similarity score
3. If no products match the category, return an empty ranked_indices array

Ranking Criteria (for products that pass category filtering):
1. SEMANTIC RELEVANCE: How well does the product match the query semantically?
2. VECTOR SIMILARITY: The similarity score from vector search  
3. PRODUCT ATTRIBUTES: Style, color, size availability that match user needs

Respond with a JSON object containing:
- "ranked_indices": Array of product indices in order of relevance (most relevant first, ONLY products matching the category)
- "reasoning": Brief explanation of ranking decisions and filtering applied
- "category_filtered": Boolean indicating if category filtering was applied
- "excluded_count": Number of products excluded due to category mismatch

Return at most 10 products that match the category.{category_instruction}"""
                },
                {
                    "role": "user",
                    "content": f"User query: '{search_query}'\nRequired category: {detected_category or 'any'}\n\nProducts to rank:\n{json.dumps(products_info, indent=2)}"
                }
            ]
            
            # Get LLM ranking
            response_chunks = []
            async for chunk in self.openrouter_service.generate_response(
                messages=messages,
                stream=False,
                temperature=0.3
            ):
                response_chunks.append(chunk)
            
            response_text = "".join(response_chunks).strip()
            
            # Parse ranking response
            try:
                ranking = json.loads(response_text)
                ranked_indices = ranking.get("ranked_indices", list(range(min(10, len(state.product_matches)))))
                
                # Apply ranking with category validation
                ranked_products = []
                for idx in ranked_indices[:15]:  # Top 15 products
                    if 0 <= idx < len(state.product_matches):
                        product = state.product_matches[idx].product
                        
                        # Double-check category match if category was detected
                        if detected_category:
                            product_text = f"{product.name} {product.description}".lower()
                            category_keywords_for_product = category_keywords.get(detected_category, [])
                            
                            # Only include if product matches the detected category
                            if any(keyword in product_text for keyword in category_keywords_for_product):
                                ranked_products.append(product)
                            else:
                                logger.debug(f"Excluding product '{product.name}' - doesn't match category '{detected_category}'")
                        else:
                            ranked_products.append(product)
                
                state.ranked_products = ranked_products
                
                logger.info(f"Ranked {len(ranked_products)} products")
                
            except json.JSONDecodeError:
                logger.warning(f"Failed to parse ranking response as JSON: {response_text}")
                # Fallback: use original order with score-based ranking and category filtering
                filtered_matches = []
                for match in state.product_matches[:10]:
                    if detected_category:
                        product_text = f"{match.product.name} {match.product.description}".lower()
                        category_keywords_for_product = category_keywords.get(detected_category, [])
                        if any(keyword in product_text for keyword in category_keywords_for_product):
                            filtered_matches.append(match)
                    else:
                        filtered_matches.append(match)
                
                state.ranked_products = [
                    match.product for match in sorted(
                        filtered_matches,
                        key=lambda x: x.score,
                        reverse=True
                    )
                ]
            
            # Record timing
            state.step_times["rank"] = time.time() - start_time
            
            return state
            
        except OpenRouterError as e:
            logger.error(f"OpenRouter error in ranking: {e}")
            # Fallback: use score-based ranking with category filtering
            filtered_matches = []
            for match in state.product_matches[:10]:
                if detected_category:
                    product_text = f"{match.product.name} {match.product.description}".lower()
                    category_keywords_for_product = category_keywords.get(detected_category, [])
                    if any(keyword in product_text for keyword in category_keywords_for_product):
                        filtered_matches.append(match)
                else:
                    filtered_matches.append(match)
            
            state.ranked_products = [
                match.product for match in sorted(
                    filtered_matches,
                    key=lambda x: x.score,
                    reverse=True
                )
            ]
            state.step_times["rank"] = time.time() - start_time
            return state
        
        except Exception as e:
            logger.error(f"Unexpected error in ranking: {e}")
            # Fallback: use score-based ranking with category filtering
            filtered_matches = []
            for match in state.product_matches[:10]:
                if detected_category:
                    product_text = f"{match.product.name} {match.product.description}".lower()
                    category_keywords_for_product = category_keywords.get(detected_category, [])
                    if any(keyword in product_text for keyword in category_keywords_for_product):
                        filtered_matches.append(match)
                else:
                    filtered_matches.append(match)
            
            state.ranked_products = [
                match.product for match in sorted(
                    filtered_matches,
                    key=lambda x: x.score,
                    reverse=True
                )
            ]
            state.step_times["rank"] = time.time() - start_time
            return state
    
    async def _answer_node(self, state: GraphState) -> GraphState:
        """
        Node for generating the final answer with product recommendations.
        
        Args:
            state: Current graph state
            
        Returns:
            Updated state with final response
        """
        logger.debug("Answer node - generating final response")
        start_time = time.time()
        
        try:
            # General small-talk or non-product queries → use LLM for a conversational response
            if state.is_greeting or not state.is_product_related:
                messages = [
                    {
                        "role": "system",
                        "content": """You are a friendly e-commerce assistant. If the user's message is not about shopping
or products, respond helpfully and briefly (1-2 sentences), and invite them to ask about
products when relevant. Keep tone warm and professional."""
                    },
                    {
                        "role": "user",
                        "content": state.query
                    }
                ]
                response_chunks = []
                async for chunk in self.openrouter_service.generate_response(
                    messages=messages,
                    stream=False,
                    temperature=0.7
                ):
                    response_chunks.append(chunk)
                state.final_response = "".join(response_chunks).strip()
                state.step_times["answer"] = time.time() - start_time
                logger.info("Responded with general conversational message (greeting/non-product)")
                return state

            search_query = state.combined_query or state.query
            
            if not state.ranked_products:
                # No products found
                messages = [
                    {
                        "role": "system",
                        "content": """You are a helpful e-commerce assistant. The user searched for products but no relevant items were found.

Provide a friendly, helpful response that:
- Acknowledges their search
- Explains that no matching products were found
- Suggests they try different search terms or browse categories
- Maintains a positive, helpful tone"""
                    },
                    {
                        "role": "user",
                        "content": f"User searched for: '{search_query}' but no products were found."
                    }
                ]
            else:
                # Products found - generate response with recommendations
                # Use the same products that will be sent to the carousel
                display_products = state.ranked_products[:10]  # Match carousel limit
                products_summary = []
                for product in display_products[:5]:  # Summarize top 5 for text
                    products_summary.append({
                        "name": product.name,
                        "description": product.description,
                        "style": product.style,
                        "colors": product.color,
                        "sizes": product.size
                    })
                
                messages = [
                    {
                        "role": "system",
                        "content": """You are a helpful e-commerce assistant. You've found relevant products for the user's search.

Provide a friendly, engaging response that:
- Acknowledges their search request
- Highlights the best matching products
- Mentions key features that make them relevant
- Encourages them to explore the recommendations
- Maintains an enthusiastic but professional tone

Keep the response concise but informative. Don't repeat all product details since they'll see them in the product carousel."""
                    },
                    {
                        "role": "user",
                        "content": f"User searched for: '{search_query}'\n\nFound products:\n{json.dumps(products_summary, indent=2)}\n\nGenerate a helpful response about these recommendations."
                    }
                ]
            
            # Generate final response
            response_chunks = []
            async for chunk in self.openrouter_service.generate_response(
                messages=messages,
                stream=False,
                temperature=0.7
            ):
                response_chunks.append(chunk)
            
            state.final_response = "".join(response_chunks).strip()
            
            logger.info(f"Generated final response with {len(state.ranked_products)} products")
            
            # Record timing
            state.step_times["answer"] = time.time() - start_time
            
            return state
            
        except OpenRouterError as e:
            logger.error(f"OpenRouter error in answer generation: {e}")
            # Fallback response
            if state.ranked_products:
                state.final_response = f"I found {len(state.ranked_products)} products that match your search for '{search_query}'. Check out the recommendations below!"
            else:
                state.final_response = f"I couldn't find any products matching '{search_query}'. Try different search terms or browse our categories."
            
            state.step_times["answer"] = time.time() - start_time
            return state
        
        except Exception as e:
            logger.error(f"Unexpected error in answer generation: {e}")
            # Fallback response
            if state.ranked_products:
                state.final_response = f"I found {len(state.ranked_products)} products that match your search. Check them out below!"
            else:
                state.final_response = "I couldn't find any matching products. Please try a different search."
            
            state.step_times["answer"] = time.time() - start_time
            return state
    
    async def process_query(
        self,
        query: str,
        conversation_id: str,
        auth_context: AuthContext,
        user_clarification: Optional[str] = None
    ) -> AsyncIterator[GraphStep]:
        """
        Process a user query through the LangGraph orchestration flow.
        
        Args:
            query: User's query text
            conversation_id: Conversation ID for context
            auth_context: Authentication context
            user_clarification: Optional clarification from user
            
        Yields:
            GraphStep objects representing each step in the processing
        """
        thread_id = f"thread_{conversation_id}_{int(time.time())}"
        execution_start_time = time.time()
        step_count = 0
        success = True
        
        logger.info(f"Processing query for conversation {conversation_id}, thread {thread_id}")
        
        # Create initial state
        initial_state = GraphState(
            query=query,
            conversation_id=conversation_id,
            thread_id=thread_id,
            auth_context=auth_context,
            user_clarification=user_clarification
        )
        
        def safe_get_attr(obj, attr, default=None):
            """Safely get attribute from object or dict."""
            if isinstance(obj, dict):
                return obj.get(attr, default)
            else:
                return getattr(obj, attr, default)
        
        try:
            # Configure thread for checkpointing (when available)
            config = {"configurable": {"thread_id": thread_id}} if self.checkpointer else {}
            
            # Stream the graph execution
            async for event in self.graph.astream(initial_state, config=config):
                node_name = list(event.keys())[0]
                node_state = event[node_name]
                step_start_time = time.time()
                step_count += 1
                
                logger.debug(f"Graph step: {node_name}")
                
                # Determine step type and create appropriate response
                if node_name == "query_understanding":
                    step_time = time.time() - step_start_time
                    metrics_service.record_langgraph_step(node_name, step_time)
                    
                    yield GraphStep(
                        step_type="thinking",
                        message="Understanding your request...",
                        conversation_id=conversation_id,
                        metadata={"node": node_name, "intent": safe_get_attr(node_state, "understood_intent")}
                    )
                
                elif node_name == "clarify":
                    step_time = time.time() - step_start_time
                    metrics_service.record_langgraph_step(node_name, step_time)
                    
                    if safe_get_attr(node_state, "clarification_question"):
                        yield GraphStep(
                            step_type="clarifying",
                            message=safe_get_attr(node_state, "clarification_question"),
                            conversation_id=conversation_id,
                            metadata={
                                "node": node_name,
                                "options": safe_get_attr(node_state, "clarification_options")
                            }
                        )
                        # For clarification, we stop here and wait for user response
                        return
                
                elif node_name == "retrieve":
                    step_time = time.time() - step_start_time
                    metrics_service.record_langgraph_step(node_name, step_time)
                    
                    yield GraphStep(
                        step_type="searching",
                        message=f"Searching our catalog for the best matches...",
                        conversation_id=conversation_id,
                        metadata={
                            "node": node_name,
                            "matches_found": len(safe_get_attr(node_state, "product_matches", []))
                        }
                    )
                
                elif node_name == "rank":
                    step_time = time.time() - step_start_time
                    metrics_service.record_langgraph_step(node_name, step_time)
                    
                    yield GraphStep(
                        step_type="searching",
                        message="Ranking products by relevance...",
                        conversation_id=conversation_id,
                        metadata={
                            "node": node_name,
                            "products_ranked": len(safe_get_attr(node_state, "ranked_products", []))
                        }
                    )
                
                elif node_name == "answer":
                    step_time = time.time() - step_start_time
                    metrics_service.record_langgraph_step(node_name, step_time)
                    
                    # Final response with products
                    yield GraphStep(
                        step_type="responding",
                        message=safe_get_attr(node_state, "final_response") or "Here are my recommendations:",
                        products=safe_get_attr(node_state, "ranked_products", []),
                        conversation_id=conversation_id,
                        is_final=True,
                        metadata={
                            "node": node_name,
                            "total_time": time.time() - safe_get_attr(node_state, "processing_start_time", time.time()),
                            "step_times": safe_get_attr(node_state, "step_times", {})
                        }
                    )
            
        except Exception as e:
            success = False
            logger.error(f"Error in graph execution: {e}")
            yield GraphStep(
                step_type="responding",
                message="I encountered an error while processing your request. Please try again.",
                conversation_id=conversation_id,
                is_final=True,
                metadata={"error": str(e)}
            )
        finally:
            # Record overall execution metrics
            total_execution_time = time.time() - execution_start_time
            metrics_service.record_langgraph_execution(total_execution_time, step_count, success)
    
    async def continue_conversation(
        self,
        conversation_id: str,
        thread_id: str,
        user_clarification: str,
        auth_context: AuthContext
    ) -> AsyncIterator[GraphStep]:
        """
        Continue a conversation with user clarification.
        
        Args:
            conversation_id: Conversation ID
            thread_id: LangGraph thread ID
            user_clarification: User's clarification response
            auth_context: Authentication context
            
        Yields:
            GraphStep objects for the continued processing
        """
        logger.info(f"Continuing conversation {conversation_id} with clarification: '{user_clarification}'")
        
        try:
            # Configure thread for checkpointing (when available)
            config = {"configurable": {"thread_id": thread_id}} if self.checkpointer else {}
            
            # Get current state from checkpoint (simplified for now)
            current_state = None
            if self.checkpointer:
                current_state = await self.graph.aget_state(config)
            
            if not current_state or not current_state.values:
                logger.error(f"No state found for thread {thread_id}")
                yield GraphStep(
                    step_type="responding",
                    message="I'm sorry, I lost track of our conversation. Please start over with your request.",
                    conversation_id=conversation_id,
                    is_final=True,
                    metadata={"error": "No conversation state found"}
                )
                return
            
            # Update state with user clarification
            updated_state = current_state.values.copy()
            updated_state["user_clarification"] = user_clarification
            updated_state["is_ambiguous"] = False  # No longer ambiguous
            
            # Continue from retrieve node
            async for event in self.graph.astream(updated_state, config=config):
                node_name = list(event.keys())[0]
                node_state = event[node_name]
                
                logger.debug(f"Graph continuation step: {node_name}")
                
                if node_name == "retrieve":
                    yield GraphStep(
                        step_type="searching",
                        message="Searching with your additional details...",
                        conversation_id=conversation_id,
                        metadata={
                            "node": node_name,
                            "matches_found": len(safe_get_attr(node_state, "product_matches", []))
                        }
                    )
                
                elif node_name == "rank":
                    yield GraphStep(
                        step_type="searching",
                        message="Finding the best matches for you...",
                        conversation_id=conversation_id,
                        metadata={
                            "node": node_name,
                            "products_ranked": len(safe_get_attr(node_state, "ranked_products", []))
                        }
                    )
                
                elif node_name == "answer":
                    yield GraphStep(
                        step_type="responding",
                        message=safe_get_attr(node_state, "final_response") or "Here are my recommendations:",
                        products=safe_get_attr(node_state, "ranked_products", []),
                        conversation_id=conversation_id,
                        is_final=True,
                        metadata={
                            "node": node_name,
                            "total_time": time.time() - safe_get_attr(node_state, "processing_start_time", time.time()),
                            "step_times": safe_get_attr(node_state, "step_times", {})
                        }
                    )
            
        except Exception as e:
            logger.error(f"Error in conversation continuation: {e}")
            yield GraphStep(
                step_type="responding",
                message="I encountered an error while processing your clarification. Please try starting over.",
                conversation_id=conversation_id,
                is_final=True,
                metadata={"error": str(e)}
            )
    
    async def get_conversation_state(self, thread_id: str) -> Optional[Dict[str, Any]]:
        """
        Get the current state of a conversation thread.
        
        Args:
            thread_id: LangGraph thread ID
            
        Returns:
            Current state dictionary or None if not found
        """
        try:
            if not self.checkpointer:
                return None
                
            config = {"configurable": {"thread_id": thread_id}}
            state = await self.graph.aget_state(config)
            
            if state and state.values:
                return state.values
            
            return None
            
        except Exception as e:
            logger.error(f"Error getting conversation state for thread {thread_id}: {e}")
            return None
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on the orchestrator.
        
        Returns:
            Health status information
        """
        try:
            # Check OpenRouter service
            openrouter_health = await self.openrouter_service.health_check()
            
            # Check RAG service
            rag_health = await self.rag_service.health_check()
            
            # Check checkpointer (try to create a test state)
            test_thread_id = f"health_check_{int(time.time())}"
            config = {"configurable": {"thread_id": test_thread_id}}
            
            # This will test the checkpointer connectivity (when available)
            checkpointer_healthy = True
            if self.checkpointer:
                try:
                    await self.graph.aget_state(config)
                except Exception as e:
                    logger.warning(f"Checkpointer health check failed: {e}")
                    checkpointer_healthy = False
            else:
                checkpointer_healthy = False  # Not implemented yet
            
            overall_status = "healthy"
            if (openrouter_health["status"] != "healthy" or 
                rag_health["status"] != "healthy" or 
                not checkpointer_healthy):
                overall_status = "degraded"
            
            return {
                "status": overall_status,
                "openrouter": openrouter_health,
                "rag_service": rag_health,
                "checkpointer": "healthy" if checkpointer_healthy else "unhealthy",
                "timestamp": time.time()
            }
            
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": time.time()
            }