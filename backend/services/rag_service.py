"""
RAG (Retrieval-Augmented Generation) service with tenant-isolated FAISS indexes.

This service provides semantic search capabilities for product catalogs using
Azure OpenAI embeddings and FAISS vector indexes. Each tenant has a completely
separate FAISS index to ensure data isolation.
"""

import asyncio
import hashlib
import json
import logging
import os
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import faiss
import numpy as np
from pydantic import BaseModel

from models.product import Product, ProductMatch
from .azure_openai_service import AzureOpenAIService, AzureOpenAIError
from .cache_service import CacheService, CacheType
from .cache_mixin import CacheMixin, cached_method, cache_invalidate_on_update
from .metrics_service import metrics_service

logger = logging.getLogger(__name__)


class FAISSIndexMetadata(BaseModel):
    """Metadata for FAISS index persistence."""
    tenant_id: str
    index_size: int
    last_updated: str
    product_id_mapping: Dict[int, str]  # FAISS index -> product ID
    embedding_model: str
    embedding_dimension: int
    products_metadata: Dict[str, Dict[str, Any]]  # product_id -> metadata


class RAGServiceError(Exception):
    """Base exception for RAG service errors."""
    pass


class TenantIndexNotFoundError(RAGServiceError):
    """Raised when a tenant's FAISS index is not found."""
    pass


class IndexCorruptionError(RAGServiceError):
    """Raised when a FAISS index is corrupted or invalid."""
    pass


class RAGService(CacheMixin):
    """
    RAG service with tenant-isolated FAISS indexes for semantic product search.
    
    Each tenant has a completely separate FAISS index stored on disk to ensure
    complete data isolation. The service handles embedding generation, index
    management, and semantic search operations.
    """
    
    def __init__(
        self,
        azure_openai_service: AzureOpenAIService,
        cache_service: CacheService,
        faiss_base_path: str = "./faiss",
        max_cached_indexes: int = 10
    ):
        """
        Initialize RAG service.
        
        Args:
            azure_openai_service: Service for generating embeddings
            cache_service: Cache service for caching embeddings and search results
            faiss_base_path: Base directory for storing FAISS indexes
            max_cached_indexes: Maximum number of indexes to keep in memory
        """
        super().__init__(cache_service)
        self.azure_openai_service = azure_openai_service
        self.faiss_base_path = Path(faiss_base_path)
        self.max_cached_indexes = max_cached_indexes
        
        # In-memory cache for loaded indexes
        self.faiss_indexes: Dict[str, faiss.Index] = {}
        self.index_metadata: Dict[str, FAISSIndexMetadata] = {}
        
        # Locks for thread-safe operations per tenant
        self.index_locks: Dict[str, asyncio.Lock] = {}
        
        # Ensure base directory exists
        self.faiss_base_path.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"RAG service initialized with base path: {self.faiss_base_path}")
    
    def _get_tenant_lock(self, tenant_id: str) -> asyncio.Lock:
        """Get or create a lock for tenant-specific operations."""
        if tenant_id not in self.index_locks:
            self.index_locks[tenant_id] = asyncio.Lock()
        return self.index_locks[tenant_id]
    
    def _get_index_path(self, tenant_id: str) -> Path:
        """Get the file path for a tenant's FAISS index."""
        return self.faiss_base_path / f"{tenant_id}.index"
    
    def _get_metadata_path(self, tenant_id: str) -> Path:
        """Get the file path for a tenant's index metadata."""
        return self.faiss_base_path / f"{tenant_id}.metadata.json"
    
    async def _load_index_metadata(self, tenant_id: str) -> Optional[FAISSIndexMetadata]:
        """Load metadata for a tenant's index."""
        metadata_path = self._get_metadata_path(tenant_id)
        
        if not metadata_path.exists():
            return None
        
        try:
            with open(metadata_path, 'r') as f:
                metadata_dict = json.load(f)
            return FAISSIndexMetadata(**metadata_dict)
        except Exception as e:
            logger.error(f"Failed to load metadata for tenant {tenant_id}: {e}")
            return None
    
    async def _save_index_metadata(self, metadata: FAISSIndexMetadata) -> None:
        """Save metadata for a tenant's index."""
        metadata_path = self._get_metadata_path(metadata.tenant_id)
        
        try:
            with open(metadata_path, 'w') as f:
                json.dump(metadata.model_dump(), f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save metadata for tenant {metadata.tenant_id}: {e}")
            raise RAGServiceError(f"Failed to save index metadata: {e}")
    
    async def _create_empty_index(self, dimension: int) -> faiss.Index:
        """Create a new empty FAISS index."""
        # Use IndexFlatIP for cosine similarity (inner product with normalized vectors)
        index = faiss.IndexFlatIP(dimension)
        return index
    
    async def _manage_index_cache(self) -> None:
        """Manage in-memory index cache size."""
        if len(self.faiss_indexes) <= self.max_cached_indexes:
            return
        
        # Remove oldest cached indexes (simple LRU-like behavior)
        # In a production system, you'd want proper LRU tracking
        tenant_ids = list(self.faiss_indexes.keys())
        for tenant_id in tenant_ids[:len(tenant_ids) - self.max_cached_indexes]:
            logger.debug(f"Evicting cached index for tenant {tenant_id}")
            del self.faiss_indexes[tenant_id]
            if tenant_id in self.index_metadata:
                del self.index_metadata[tenant_id]
    
    async def get_tenant_index(self, tenant_id: str) -> Tuple[faiss.Index, FAISSIndexMetadata]:
        """
        Get or load a tenant's FAISS index.
        
        Args:
            tenant_id: Tenant identifier
            
        Returns:
            Tuple of (FAISS index, metadata)
            
        Raises:
            TenantIndexNotFoundError: If tenant index doesn't exist
            IndexCorruptionError: If index is corrupted
        """
        async with self._get_tenant_lock(tenant_id):
            # Check if already cached
            if tenant_id in self.faiss_indexes:
                logger.debug(f"Using cached index for tenant {tenant_id}")
                return self.faiss_indexes[tenant_id], self.index_metadata[tenant_id]
            
            # Load from disk
            index_path = self._get_index_path(tenant_id)
            
            if not index_path.exists():
                raise TenantIndexNotFoundError(f"Index not found for tenant {tenant_id}")
            
            try:
                # Load metadata first
                metadata = await self._load_index_metadata(tenant_id)
                if not metadata:
                    raise IndexCorruptionError(f"Metadata not found for tenant {tenant_id}")
                
                # Load FAISS index
                logger.info(f"Loading FAISS index for tenant {tenant_id}")
                start_time = time.time()
                
                index = faiss.read_index(str(index_path))
                
                load_time = time.time() - start_time
                
                # Record FAISS index load metrics
                metrics_service.record_faiss_index_load(tenant_id, load_time)
                
                logger.info(f"Loaded index for tenant {tenant_id} in {load_time:.2f}s, size: {index.ntotal}")
                
                # Cache the loaded index
                self.faiss_indexes[tenant_id] = index
                self.index_metadata[tenant_id] = metadata
                
                # Manage cache size
                await self._manage_index_cache()
                
                return index, metadata
                
            except Exception as e:
                logger.error(f"Failed to load index for tenant {tenant_id}: {e}")
                raise IndexCorruptionError(f"Failed to load index: {e}")
    
    async def create_tenant_index(
        self,
        tenant_id: str,
        products: List[Product],
        force_rebuild: bool = False
    ) -> None:
        """
        Create or rebuild a tenant's FAISS index from products.
        
        Args:
            tenant_id: Tenant identifier
            products: List of products to index
            force_rebuild: Whether to rebuild even if index exists
            
        Raises:
            RAGServiceError: If index creation fails
        """
        async with self._get_tenant_lock(tenant_id):
            index_path = self._get_index_path(tenant_id)
            
            if index_path.exists() and not force_rebuild:
                logger.info(f"Index already exists for tenant {tenant_id}, skipping creation")
                return
            
            if not products:
                logger.warning(f"No products provided for tenant {tenant_id}, creating empty index")
                
                # Create empty index
                dimension = self.azure_openai_service.get_embedding_dimension()
                index = await self._create_empty_index(dimension)
                
                metadata = FAISSIndexMetadata(
                    tenant_id=tenant_id,
                    index_size=0,
                    last_updated=time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    product_id_mapping={},
                    embedding_model=self.azure_openai_service.model,
                    embedding_dimension=dimension,
                    products_metadata={}
                )
                
                # Save empty index
                faiss.write_index(index, str(index_path))
                await self._save_index_metadata(metadata)
                
                # Cache the index
                self.faiss_indexes[tenant_id] = index
                self.index_metadata[tenant_id] = metadata
                
                # Manage cache size
                await self._manage_index_cache()
                
                return
            
            logger.info(f"Creating FAISS index for tenant {tenant_id} with {len(products)} products")
            start_time = time.time()
            
            try:
                # Generate embeddings for all products
                product_texts = []
                for product in products:
                    # Combine name, description, and other searchable fields
                    text = f"{product.name} {product.description} {product.style} {' '.join(product.color)} {' '.join(product.size)}"
                    product_texts.append(text)
                
                logger.info(f"Generating embeddings for {len(product_texts)} products")
                embeddings = await self._generate_cached_embeddings(product_texts, tenant_id)
                
                if len(embeddings) != len(products):
                    raise RAGServiceError(f"Embedding count mismatch: {len(embeddings)} != {len(products)}")
                
                # Convert to numpy array and normalize for cosine similarity
                embeddings_array = np.array(embeddings, dtype=np.float32)
                faiss.normalize_L2(embeddings_array)  # Normalize for cosine similarity
                
                # Create FAISS index
                dimension = embeddings_array.shape[1]
                index = await self._create_empty_index(dimension)
                
                # Add embeddings to index
                index.add(embeddings_array)
                
                # Create metadata
                product_id_mapping = {i: products[i].id for i in range(len(products))}
                products_metadata = {
                    product.id: {
                        "name": product.name,
                        "description": product.description,
                        "style": product.style,
                        "color": product.color,
                        "size": product.size,
                        "price": product.price,
                        "image_url": product.image_url
                    }
                    for product in products
                }
                
                metadata = FAISSIndexMetadata(
                    tenant_id=tenant_id,
                    index_size=len(products),
                    last_updated=time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    product_id_mapping=product_id_mapping,
                    embedding_model=self.azure_openai_service.model,
                    embedding_dimension=dimension,
                    products_metadata=products_metadata
                )
                
                # Save to disk
                faiss.write_index(index, str(index_path))
                await self._save_index_metadata(metadata)
                
                # Cache the index
                self.faiss_indexes[tenant_id] = index
                self.index_metadata[tenant_id] = metadata
                
                # Manage cache size
                await self._manage_index_cache()
                
                creation_time = time.time() - start_time
                logger.info(
                    f"Created FAISS index for tenant {tenant_id} in {creation_time:.2f}s, "
                    f"size: {len(products)}, dimension: {dimension}"
                )
                
            except AzureOpenAIError as e:
                logger.error(f"Failed to generate embeddings for tenant {tenant_id}: {e}")
                raise RAGServiceError(f"Embedding generation failed: {e}")
            except Exception as e:
                logger.error(f"Failed to create index for tenant {tenant_id}: {e}")
                raise RAGServiceError(f"Index creation failed: {e}")
    
    @cached_method(CacheType.SEARCH_RESULT, ttl_seconds=600, user_specific=False)
    async def search_products(
        self,
        query: str,
        tenant_id: str,
        top_k: int = 10,
        min_score: float = 0.0
    ) -> List[ProductMatch]:
        """
        Search for products using semantic similarity.
        
        Args:
            query: Search query text
            tenant_id: Tenant identifier
            top_k: Maximum number of results to return
            min_score: Minimum similarity score threshold
            
        Returns:
            List of product matches sorted by relevance score
            
        Raises:
            TenantIndexNotFoundError: If tenant index doesn't exist
            RAGServiceError: If search fails
        """
        try:
            logger.debug(f"Searching products for tenant {tenant_id}, query: '{query}', top_k: {top_k}")
            start_time = time.time()
            
            # Get tenant index
            index, metadata = await self.get_tenant_index(tenant_id)
            
            if metadata.index_size == 0:
                logger.info(f"Empty index for tenant {tenant_id}, returning no results")
                return []
            
            # Generate query embedding (cached)
            query_embedding = await self._generate_cached_single_embedding(query, tenant_id)
            
            # Normalize for cosine similarity
            query_vector = np.array([query_embedding], dtype=np.float32)
            faiss.normalize_L2(query_vector)
            
            # Search the index
            scores, indices = index.search(query_vector, min(top_k, metadata.index_size))
            
            # Convert results to ProductMatch objects
            matches = []
            for i, (score, idx) in enumerate(zip(scores[0], indices[0])):
                if idx == -1:  # FAISS returns -1 for invalid indices
                    continue
                
                if score < min_score:
                    continue
                
                # Get product ID from mapping
                product_id = metadata.product_id_mapping.get(int(idx))
                if not product_id:
                    logger.warning(f"No product ID found for index {idx} in tenant {tenant_id}")
                    continue
                
                # Get product metadata
                product_metadata = metadata.products_metadata.get(product_id)
                if not product_metadata:
                    logger.warning(f"No metadata found for product {product_id} in tenant {tenant_id}")
                    continue
                
                # Create Product object
                product = Product(
                    id=product_id,
                    name=product_metadata["name"],
                    description=product_metadata["description"],
                    image_url=product_metadata["image_url"],
                    size=product_metadata["size"],
                    color=product_metadata["color"],
                    style=product_metadata["style"],
                    price=product_metadata.get("price"),
                    relevance_score=float(score)
                )
                
                # Create ProductMatch
                match = ProductMatch(
                    product=product,
                    score=float(score),
                    reasoning=f"Semantic similarity score: {score:.3f}"
                )
                
                matches.append(match)
            
            # Sort by score (descending)
            matches.sort(key=lambda x: x.score, reverse=True)
            
            search_time = time.time() - start_time
            
            # Record FAISS query metrics
            metrics_service.record_faiss_query(tenant_id, search_time, len(matches))
            
            logger.info(
                f"Found {len(matches)} products for tenant {tenant_id} in {search_time:.3f}s, "
                f"query: '{query}'"
            )
            
            return matches
            
        except TenantIndexNotFoundError:
            raise
        except AzureOpenAIError as e:
            logger.error(f"Failed to generate query embedding for tenant {tenant_id}: {e}")
            raise RAGServiceError(f"Query embedding generation failed: {e}")
        except Exception as e:
            logger.error(f"Search failed for tenant {tenant_id}: {e}")
            raise RAGServiceError(f"Product search failed: {e}")
    
    @cache_invalidate_on_update([CacheType.SEARCH_RESULT, CacheType.EMBEDDING, CacheType.PRODUCT_DATA], tenant_specific=True)
    async def upsert_products(
        self,
        products: List[Product],
        tenant_id: str
    ) -> None:
        """
        Add or update products in a tenant's index.
        
        This method rebuilds the entire index with the new product set.
        For production use, you might want to implement incremental updates.
        
        Args:
            products: List of products to upsert
            tenant_id: Tenant identifier
            
        Raises:
            RAGServiceError: If upsert fails
        """
        logger.info(f"Upserting {len(products)} products for tenant {tenant_id}")
        
        try:
            # For now, we rebuild the entire index
            # In production, you might want incremental updates
            await self.create_tenant_index(tenant_id, products, force_rebuild=True)
            
        except Exception as e:
            logger.error(f"Failed to upsert products for tenant {tenant_id}: {e}")
            raise RAGServiceError(f"Product upsert failed: {e}")
    
    async def delete_tenant_index(self, tenant_id: str) -> bool:
        """
        Delete a tenant's index and metadata.
        
        Args:
            tenant_id: Tenant identifier
            
        Returns:
            True if deleted, False if not found
        """
        async with self._get_tenant_lock(tenant_id):
            index_path = self._get_index_path(tenant_id)
            metadata_path = self._get_metadata_path(tenant_id)
            
            deleted = False
            
            # Remove from cache
            if tenant_id in self.faiss_indexes:
                del self.faiss_indexes[tenant_id]
                deleted = True
            
            if tenant_id in self.index_metadata:
                del self.index_metadata[tenant_id]
                deleted = True
            
            # Remove files
            if index_path.exists():
                index_path.unlink()
                deleted = True
            
            if metadata_path.exists():
                metadata_path.unlink()
                deleted = True
            
            if deleted:
                logger.info(f"Deleted index for tenant {tenant_id}")
            else:
                logger.info(f"No index found to delete for tenant {tenant_id}")
            
            return deleted
    
    async def get_tenant_stats(self, tenant_id: str) -> Dict[str, Any]:
        """
        Get statistics for a tenant's index.
        
        Args:
            tenant_id: Tenant identifier
            
        Returns:
            Dictionary with index statistics
        """
        try:
            index, metadata = await self.get_tenant_index(tenant_id)
            
            return {
                "tenant_id": tenant_id,
                "index_size": metadata.index_size,
                "embedding_dimension": metadata.embedding_dimension,
                "embedding_model": metadata.embedding_model,
                "last_updated": metadata.last_updated,
                "index_file_exists": self._get_index_path(tenant_id).exists(),
                "metadata_file_exists": self._get_metadata_path(tenant_id).exists(),
                "cached_in_memory": tenant_id in self.faiss_indexes
            }
            
        except TenantIndexNotFoundError:
            return {
                "tenant_id": tenant_id,
                "index_size": 0,
                "exists": False,
                "cached_in_memory": False
            }
    
    async def list_tenant_indexes(self) -> List[str]:
        """
        List all tenant IDs that have indexes.
        
        Returns:
            List of tenant IDs
        """
        tenant_ids = []
        
        for file_path in self.faiss_base_path.glob("*.index"):
            tenant_id = file_path.stem
            tenant_ids.append(tenant_id)
        
        return sorted(tenant_ids)
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on the RAG service.
        
        Returns:
            Health status information
        """
        try:
            # Check if base directory exists and is writable
            test_file = self.faiss_base_path / "health_check.tmp"
            test_file.write_text("test")
            test_file.unlink()
            
            # Check Azure OpenAI service
            azure_health = await self.azure_openai_service.health_check()
            
            # Get tenant count
            tenant_count = len(await self.list_tenant_indexes())
            
            return {
                "status": "healthy",
                "faiss_base_path": str(self.faiss_base_path),
                "tenant_count": tenant_count,
                "cached_indexes": len(self.faiss_indexes),
                "azure_openai_status": azure_health["status"],
                "timestamp": time.time()
            }
            
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": time.time()
            }
    
    async def cleanup_cache(self) -> int:
        """
        Clear all cached indexes from memory.
        
        Returns:
            Number of indexes cleared
        """
        count = len(self.faiss_indexes)
        self.faiss_indexes.clear()
        self.index_metadata.clear()
        
        logger.info(f"Cleared {count} cached indexes")
        return count
    
    async def _generate_cached_single_embedding(self, text: str, tenant_id: str) -> List[float]:
        """
        Generate a single embedding with caching.
        
        Args:
            text: Text to embed
            tenant_id: Tenant identifier for cache isolation
            
        Returns:
            Embedding vector
        """
        # Create cache key from text hash
        cache_key = f"single_embedding:{hashlib.md5(text.encode()).hexdigest()}"
        
        # Try to get from cache
        cached_embedding = await self.cache_get(tenant_id, cache_key, CacheType.EMBEDDING)
        if cached_embedding is not None:
            logger.debug(f"Cache hit for single embedding in tenant {tenant_id}")
            return cached_embedding
        
        # Generate embedding
        embedding = await self.azure_openai_service.generate_single_embedding(text)
        
        # Cache the result
        await self.cache_set(tenant_id, cache_key, embedding, CacheType.EMBEDDING, ttl_seconds=3600)
        logger.debug(f"Cached single embedding for tenant {tenant_id}")
        
        return embedding
    
    async def _generate_cached_embeddings(self, texts: List[str], tenant_id: str) -> List[List[float]]:
        """
        Generate embeddings for multiple texts with caching.
        
        Args:
            texts: List of texts to embed
            tenant_id: Tenant identifier for cache isolation
            
        Returns:
            List of embedding vectors
        """
        embeddings = []
        uncached_texts = []
        uncached_indices = []
        
        # Check cache for each text
        for i, text in enumerate(texts):
            cache_key = f"embedding:{hashlib.md5(text.encode()).hexdigest()}"
            cached_embedding = await self.cache_get(tenant_id, cache_key, CacheType.EMBEDDING)
            
            if cached_embedding is not None:
                embeddings.append(cached_embedding)
            else:
                embeddings.append(None)  # Placeholder
                uncached_texts.append(text)
                uncached_indices.append(i)
        
        # Generate embeddings for uncached texts
        if uncached_texts:
            logger.debug(f"Generating {len(uncached_texts)} uncached embeddings for tenant {tenant_id}")
            new_embeddings = await self.azure_openai_service.generate_embeddings(uncached_texts)
            
            # Cache and insert new embeddings
            for i, embedding in enumerate(new_embeddings):
                original_index = uncached_indices[i]
                text = uncached_texts[i]
                
                # Cache the embedding
                cache_key = f"embedding:{hashlib.md5(text.encode()).hexdigest()}"
                await self.cache_set(tenant_id, cache_key, embedding, CacheType.EMBEDDING, ttl_seconds=3600)
                
                # Insert into results
                embeddings[original_index] = embedding
        
        logger.debug(f"Retrieved {len(embeddings)} embeddings ({len(uncached_texts)} generated, {len(embeddings) - len(uncached_texts)} cached) for tenant {tenant_id}")
        return embeddings
    
    async def validate_tenant_isolation(self, tenant_a: str, tenant_b: str) -> Dict[str, Any]:
        """
        Validate that two tenants have completely isolated indexes.
        
        This is a testing/validation method to ensure tenant isolation.
        
        Args:
            tenant_a: First tenant ID
            tenant_b: Second tenant ID
            
        Returns:
            Validation results
        """
        results = {
            "tenant_a": tenant_a,
            "tenant_b": tenant_b,
            "isolated": True,
            "issues": []
        }
        
        try:
            # Check that indexes are stored separately
            index_a_path = self._get_index_path(tenant_a)
            index_b_path = self._get_index_path(tenant_b)
            
            if index_a_path == index_b_path:
                results["isolated"] = False
                results["issues"].append("Index paths are identical")
            
            # Check metadata separation
            if index_a_path.exists() and index_b_path.exists():
                metadata_a = await self._load_index_metadata(tenant_a)
                metadata_b = await self._load_index_metadata(tenant_b)
                
                if metadata_a and metadata_b:
                    # Check for overlapping product IDs
                    products_a = set(metadata_a.products_metadata.keys())
                    products_b = set(metadata_b.products_metadata.keys())
                    
                    overlap = products_a.intersection(products_b)
                    if overlap:
                        results["isolated"] = False
                        results["issues"].append(f"Overlapping product IDs: {list(overlap)}")
            
            # Check in-memory cache separation
            if tenant_a in self.faiss_indexes and tenant_b in self.faiss_indexes:
                index_a = self.faiss_indexes[tenant_a]
                index_b = self.faiss_indexes[tenant_b]
                
                if index_a is index_b:
                    results["isolated"] = False
                    results["issues"].append("Cached indexes reference the same object")
            
        except Exception as e:
            results["isolated"] = False
            results["issues"].append(f"Validation error: {e}")
        
        return results


# Global service instance - will be initialized properly when needed
# For now, create a placeholder that won't be used during testing
try:
    from services.azure_openai_service import azure_openai_service
    from services.cache_service import cache_service
    
    # Test Azure OpenAI service configuration
    try:
        # Check if we have valid credentials
        import os
        
        api_key = os.getenv("AZURE_OPENAI_API_KEY", "")
        endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "")
        
        if not api_key or api_key == "demo-key" or not endpoint or "demo" in endpoint:
            raise Exception("Invalid or demo Azure OpenAI credentials")
        
        logger.info("Using Azure OpenAI service for embeddings")
        # Try to use enhanced RAG service for better accuracy
        try:
            from services.enhanced_rag_service import EnhancedRAGService
            rag_service = EnhancedRAGService(azure_openai_service=azure_openai_service, cache_service=cache_service)
            logger.info("Enhanced RAG service initialized")
        except ImportError:
            rag_service = RAGService(azure_openai_service=azure_openai_service, cache_service=cache_service)
            logger.info("Standard RAG service initialized")
        
    except Exception as e:
        logger.warning(f"Azure OpenAI service not properly configured ({e}), falling back to mock embedding service")
        from services.mock_embedding_service import mock_embedding_service
        # Try enhanced service with mock embeddings
        try:
            from services.enhanced_rag_service import EnhancedRAGService
            rag_service = EnhancedRAGService(azure_openai_service=mock_embedding_service, cache_service=cache_service)
            logger.info("Enhanced RAG service initialized with mock embeddings")
        except ImportError:
            rag_service = RAGService(azure_openai_service=mock_embedding_service, cache_service=cache_service)
            logger.info("Standard RAG service initialized with mock embeddings")
        
except ImportError:
    # During testing, this might not be available
    try:
        from services.mock_embedding_service import mock_embedding_service
        from services.cache_service import cache_service
        logger.warning("Azure OpenAI service not available, using mock embedding service for demo")
        try:
            from services.enhanced_rag_service import EnhancedRAGService
            rag_service = EnhancedRAGService(azure_openai_service=mock_embedding_service, cache_service=cache_service)
            logger.info("Enhanced RAG service initialized with mock embeddings")
        except ImportError:
            rag_service = RAGService(azure_openai_service=mock_embedding_service, cache_service=cache_service)
            logger.info("Standard RAG service initialized with mock embeddings")
    except ImportError:
        rag_service = None