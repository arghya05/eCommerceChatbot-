"""
Product catalog management service.

This service handles loading product catalogs, building FAISS indexes,
and providing search and ranking functionality.
"""

import json
import logging
import time
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from pydantic import BaseModel, ValidationError

from models.product import Product, ProductMatch, ProductCatalog
from services.rag_service import RAGService, RAGServiceError, TenantIndexNotFoundError
from .product_generator import ProductGenerator

logger = logging.getLogger(__name__)


class CatalogLoadError(Exception):
    """Raised when catalog loading fails."""
    pass


class CatalogValidationError(Exception):
    """Raised when catalog validation fails."""
    pass


class SearchRankingConfig(BaseModel):
    """Configuration for search ranking algorithms."""
    semantic_weight: float = 0.7
    exact_match_boost: float = 0.3
    style_match_boost: float = 0.2
    color_match_boost: float = 0.15
    price_relevance_weight: float = 0.1
    min_score_threshold: float = 0.1


class CatalogService:
    """
    Service for managing product catalogs and search functionality.
    
    This service provides:
    - Loading catalogs from JSON files
    - Building and managing FAISS indexes
    - Advanced search and ranking algorithms
    - Catalog validation and management
    """
    
    def __init__(
        self,
        rag_service: RAGService,
        catalog_base_path: str = "./data",
        ranking_config: Optional[SearchRankingConfig] = None
    ):
        """
        Initialize catalog service.
        
        Args:
            rag_service: RAG service for vector operations
            catalog_base_path: Base directory for catalog files
            ranking_config: Configuration for search ranking
        """
        self.rag_service = rag_service
        self.catalog_base_path = Path(catalog_base_path)
        self.ranking_config = ranking_config or SearchRankingConfig()
        
        # Ensure catalog directory exists
        self.catalog_base_path.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"Catalog service initialized with base path: {self.catalog_base_path}")
    
    def _get_catalog_path(self, tenant_id: str) -> Path:
        """Get the file path for a tenant's catalog."""
        return self.catalog_base_path / f"{tenant_id}_catalog.json"
    
    def _validate_product(self, product_data: Dict[str, Any]) -> Product:
        """
        Validate and create a Product object from raw data.
        
        Args:
            product_data: Raw product data dictionary
            
        Returns:
            Validated Product object
            
        Raises:
            CatalogValidationError: If validation fails
        """
        try:
            return Product(**product_data)
        except ValidationError as e:
            raise CatalogValidationError(f"Product validation failed: {e}")
    
    def load_catalog_from_file(self, file_path: str, tenant_id: str) -> ProductCatalog:
        """
        Load product catalog from JSON file.
        
        Args:
            file_path: Path to catalog JSON file
            tenant_id: Tenant identifier
            
        Returns:
            ProductCatalog object
            
        Raises:
            CatalogLoadError: If loading fails
            CatalogValidationError: If validation fails
        """
        file_path = Path(file_path)
        
        if not file_path.exists():
            raise CatalogLoadError(f"Catalog file not found: {file_path}")
        
        try:
            logger.info(f"Loading catalog from {file_path} for tenant {tenant_id}")
            
            with open(file_path, 'r', encoding='utf-8') as f:
                catalog_data = json.load(f)
            
            # Validate catalog structure
            if "products" not in catalog_data:
                raise CatalogValidationError("Catalog file missing 'products' field")
            
            # Validate and create Product objects
            products = []
            for i, product_data in enumerate(catalog_data["products"]):
                try:
                    product = self._validate_product(product_data)
                    products.append(product)
                except CatalogValidationError as e:
                    logger.warning(f"Skipping invalid product at index {i}: {e}")
                    continue
            
            if not products:
                raise CatalogValidationError("No valid products found in catalog")
            
            # Get last updated timestamp
            last_updated = None
            if "metadata" in catalog_data and "generated_at" in catalog_data["metadata"]:
                last_updated = catalog_data["metadata"]["generated_at"]
            
            catalog = ProductCatalog(
                products=products,
                tenant_id=tenant_id,
                last_updated=last_updated
            )
            
            logger.info(f"Successfully loaded {len(products)} products for tenant {tenant_id}")
            return catalog
            
        except json.JSONDecodeError as e:
            raise CatalogLoadError(f"Invalid JSON in catalog file: {e}")
        except Exception as e:
            logger.error(f"Failed to load catalog from {file_path}: {e}")
            raise CatalogLoadError(f"Catalog loading failed: {e}")
    
    def load_tenant_catalog(self, tenant_id: str) -> ProductCatalog:
        """
        Load catalog for a specific tenant.
        
        Args:
            tenant_id: Tenant identifier
            
        Returns:
            ProductCatalog object
            
        Raises:
            CatalogLoadError: If loading fails
        """
        catalog_path = self._get_catalog_path(tenant_id)
        return self.load_catalog_from_file(str(catalog_path), tenant_id)
    
    async def build_tenant_index(
        self,
        tenant_id: str,
        catalog_file_path: Optional[str] = None,
        force_rebuild: bool = False
    ) -> int:
        """
        Build FAISS index for a tenant's catalog.
        
        Args:
            tenant_id: Tenant identifier
            catalog_file_path: Path to catalog file (uses default if None)
            force_rebuild: Whether to rebuild existing index
            
        Returns:
            Number of products indexed
            
        Raises:
            CatalogLoadError: If catalog loading fails
            RAGServiceError: If index building fails
        """
        try:
            # Load catalog
            if catalog_file_path:
                catalog = self.load_catalog_from_file(catalog_file_path, tenant_id)
            else:
                catalog = self.load_tenant_catalog(tenant_id)
            
            logger.info(f"Building FAISS index for tenant {tenant_id} with {len(catalog.products)} products")
            
            # Build index using RAG service
            await self.rag_service.create_tenant_index(
                tenant_id=tenant_id,
                products=catalog.products,
                force_rebuild=force_rebuild
            )
            
            logger.info(f"Successfully built index for tenant {tenant_id}")
            return len(catalog.products)
            
        except Exception as e:
            logger.error(f"Failed to build index for tenant {tenant_id}: {e}")
            raise
    
    def _calculate_exact_match_score(self, query: str, product: Product) -> float:
        """Calculate exact match score for query terms."""
        query_lower = query.lower()
        query_terms = set(query_lower.split())
        
        # Check matches in different fields
        name_terms = set(product.name.lower().split())
        desc_terms = set(product.description.lower().split())
        style_terms = set(product.style.lower().split())
        color_terms = set(color.lower() for color in product.color)
        
        # Calculate match ratios
        name_matches = len(query_terms.intersection(name_terms)) / len(query_terms) if query_terms else 0
        desc_matches = len(query_terms.intersection(desc_terms)) / len(query_terms) if query_terms else 0
        style_matches = len(query_terms.intersection(style_terms)) / len(query_terms) if query_terms else 0
        color_matches = len(query_terms.intersection(color_terms)) / len(query_terms) if query_terms else 0
        
        # Weighted combination
        exact_score = (
            name_matches * 0.4 +
            desc_matches * 0.3 +
            style_matches * 0.2 +
            color_matches * 0.1
        )
        
        return exact_score
    
    def _calculate_attribute_boost(self, query: str, product: Product) -> float:
        """Calculate boost score based on attribute matches."""
        query_lower = query.lower()
        boost = 0.0
        
        # Style match boost
        if product.style.lower() in query_lower:
            boost += self.ranking_config.style_match_boost
        
        # Color match boost
        for color in product.color:
            if color.lower() in query_lower:
                boost += self.ranking_config.color_match_boost
                break
        
        return boost
    
    def _calculate_price_relevance(self, products: List[ProductMatch]) -> List[ProductMatch]:
        """Apply price-based relevance adjustments."""
        if not products:
            return products
        
        # Get price statistics
        prices = [p.product.price for p in products if p.product.price is not None]
        if not prices:
            return products
        
        avg_price = sum(prices) / len(prices)
        
        # Adjust scores based on price positioning
        for match in products:
            if match.product.price is not None:
                # Slight boost for products near average price (popular price range)
                price_diff_ratio = abs(match.product.price - avg_price) / avg_price
                price_adjustment = max(0, (1 - price_diff_ratio) * self.ranking_config.price_relevance_weight)
                match.score += price_adjustment
        
        return products
    
    def _rerank_results(self, query: str, matches: List[ProductMatch]) -> List[ProductMatch]:
        """
        Apply advanced ranking algorithms to search results.
        
        Args:
            query: Original search query
            matches: Initial search results from vector similarity
            
        Returns:
            Re-ranked search results
        """
        if not matches:
            return matches
        
        logger.debug(f"Re-ranking {len(matches)} results for query: '{query}'")
        
        # Apply exact match and attribute boosts
        for match in matches:
            # Calculate exact match score
            exact_score = self._calculate_exact_match_score(query, match.product)
            
            # Calculate attribute boost
            attribute_boost = self._calculate_attribute_boost(query, match.product)
            
            # Combine scores
            original_score = match.score
            boosted_score = (
                original_score * self.ranking_config.semantic_weight +
                exact_score * self.ranking_config.exact_match_boost +
                attribute_boost
            )
            
            match.score = boosted_score
            
            # Update reasoning
            if exact_score > 0 or attribute_boost > 0:
                reasoning_parts = [f"Semantic similarity: {original_score:.3f}"]
                if exact_score > 0:
                    reasoning_parts.append(f"exact match boost: {exact_score:.3f}")
                if attribute_boost > 0:
                    reasoning_parts.append(f"attribute boost: {attribute_boost:.3f}")
                match.reasoning = ", ".join(reasoning_parts)
        
        # Apply price relevance adjustments
        matches = self._calculate_price_relevance(matches)
        
        # Filter by minimum score threshold
        filtered_matches = [
            match for match in matches 
            if match.score >= self.ranking_config.min_score_threshold
        ]
        
        # Sort by final score
        filtered_matches.sort(key=lambda x: x.score, reverse=True)
        
        logger.debug(f"Re-ranking complete: {len(filtered_matches)} results after filtering")
        return filtered_matches
    
    async def search_products(
        self,
        query: str,
        tenant_id: str,
        top_k: int = 10,
        use_advanced_ranking: bool = True
    ) -> List[ProductMatch]:
        """
        Search for products with advanced ranking.
        
        Args:
            query: Search query
            tenant_id: Tenant identifier
            top_k: Maximum number of results
            use_advanced_ranking: Whether to apply advanced ranking algorithms
            
        Returns:
            List of ranked product matches
            
        Raises:
            TenantIndexNotFoundError: If tenant index doesn't exist
            RAGServiceError: If search fails
        """
        try:
            logger.info(f"Searching products for tenant {tenant_id}, query: '{query}', top_k: {top_k}")
            start_time = time.time()
            
            # Get initial results from RAG service
            # Request more results for re-ranking if advanced ranking is enabled
            initial_k = min(top_k * 2, 50) if use_advanced_ranking else top_k
            
            matches = await self.rag_service.search_products(
                query=query,
                tenant_id=tenant_id,
                top_k=initial_k,
                min_score=0.0  # We'll filter later
            )
            
            if use_advanced_ranking:
                # Apply advanced ranking algorithms
                matches = self._rerank_results(query, matches)
            
            # Limit to requested number of results
            final_matches = matches[:top_k]
            
            search_time = time.time() - start_time
            logger.info(
                f"Search completed for tenant {tenant_id} in {search_time:.3f}s, "
                f"returned {len(final_matches)} results"
            )
            
            return final_matches
            
        except Exception as e:
            logger.error(f"Product search failed for tenant {tenant_id}: {e}")
            raise
    
    async def get_product_recommendations(
        self,
        product_id: str,
        tenant_id: str,
        top_k: int = 5
    ) -> List[ProductMatch]:
        """
        Get product recommendations based on a specific product.
        
        Args:
            product_id: ID of the reference product
            tenant_id: Tenant identifier
            top_k: Number of recommendations
            
        Returns:
            List of recommended products
            
        Raises:
            CatalogLoadError: If product not found
            RAGServiceError: If search fails
        """
        try:
            # Load catalog to get product details
            catalog = self.load_tenant_catalog(tenant_id)
            
            # Find the reference product
            reference_product = None
            for product in catalog.products:
                if product.id == product_id:
                    reference_product = product
                    break
            
            if not reference_product:
                raise CatalogLoadError(f"Product {product_id} not found in catalog")
            
            # Create search query from product attributes
            query_parts = [
                reference_product.name,
                reference_product.style,
                " ".join(reference_product.color[:2])  # Limit colors
            ]
            query = " ".join(query_parts)
            
            logger.info(f"Getting recommendations for product {product_id} using query: '{query}'")
            
            # Search for similar products
            matches = await self.search_products(
                query=query,
                tenant_id=tenant_id,
                top_k=top_k + 1,  # +1 to account for the reference product
                use_advanced_ranking=True
            )
            
            # Filter out the reference product itself
            recommendations = [
                match for match in matches 
                if match.product.id != product_id
            ][:top_k]
            
            # Update reasoning for recommendations
            for match in recommendations:
                match.reasoning = f"Similar to {reference_product.name} - {match.reasoning}"
            
            logger.info(f"Found {len(recommendations)} recommendations for product {product_id}")
            return recommendations
            
        except Exception as e:
            logger.error(f"Failed to get recommendations for product {product_id}: {e}")
            raise
    
    async def validate_catalog_integrity(self, tenant_id: str) -> Dict[str, Any]:
        """
        Validate catalog and index integrity for a tenant.
        
        Args:
            tenant_id: Tenant identifier
            
        Returns:
            Validation results
        """
        results = {
            "tenant_id": tenant_id,
            "catalog_valid": False,
            "index_valid": False,
            "issues": [],
            "stats": {}
        }
        
        try:
            # Check catalog file
            catalog_path = self._get_catalog_path(tenant_id)
            if not catalog_path.exists():
                results["issues"].append(f"Catalog file not found: {catalog_path}")
                return results
            
            # Load and validate catalog
            catalog = self.load_tenant_catalog(tenant_id)
            results["catalog_valid"] = True
            results["stats"]["product_count"] = len(catalog.products)
            results["stats"]["categories"] = list(set(p.style for p in catalog.products))
            
            # Check index
            try:
                index_stats = await self.rag_service.get_tenant_stats(tenant_id)
                if index_stats.get("exists", False):
                    results["index_valid"] = True
                    results["stats"]["index_size"] = index_stats.get("index_size", 0)
                    
                    # Check if catalog and index are in sync
                    if index_stats.get("index_size", 0) != len(catalog.products):
                        results["issues"].append(
                            f"Catalog/index size mismatch: catalog={len(catalog.products)}, "
                            f"index={index_stats.get('index_size', 0)}"
                        )
                else:
                    results["issues"].append("FAISS index not found")
                    
            except TenantIndexNotFoundError:
                results["issues"].append("FAISS index not found")
            
            # Test search functionality if both catalog and index are valid
            if results["catalog_valid"] and results["index_valid"]:
                try:
                    test_results = await self.search_products(
                        query="test search",
                        tenant_id=tenant_id,
                        top_k=1
                    )
                    results["stats"]["search_functional"] = True
                except Exception as e:
                    results["issues"].append(f"Search test failed: {e}")
                    results["stats"]["search_functional"] = False
            
        except Exception as e:
            results["issues"].append(f"Validation error: {e}")
        
        return results
    
    async def rebuild_tenant_catalog(
        self,
        tenant_id: str,
        num_products: int = 100,
        force: bool = False
    ) -> Dict[str, Any]:
        """
        Generate and rebuild a tenant's catalog and index.
        
        Args:
            tenant_id: Tenant identifier
            num_products: Number of products to generate
            force: Whether to overwrite existing catalog
            
        Returns:
            Rebuild results
        """
        catalog_path = self._get_catalog_path(tenant_id)
        
        if catalog_path.exists() and not force:
            raise CatalogLoadError(f"Catalog already exists for tenant {tenant_id}. Use force=True to overwrite.")
        
        try:
            logger.info(f"Rebuilding catalog for tenant {tenant_id} with {num_products} products")
            start_time = time.time()
            
            # Generate new catalog
            generator = ProductGenerator()
            products = generator.generate_catalog(num_products, tenant_id)
            
            # Save catalog to file
            generator.save_catalog_to_file(products, str(catalog_path), tenant_id)
            
            # Build FAISS index
            indexed_count = await self.build_tenant_index(tenant_id, force_rebuild=True)
            
            rebuild_time = time.time() - start_time
            
            results = {
                "tenant_id": tenant_id,
                "products_generated": len(products),
                "products_indexed": indexed_count,
                "catalog_file": str(catalog_path),
                "rebuild_time_seconds": round(rebuild_time, 2),
                "success": True
            }
            
            logger.info(f"Successfully rebuilt catalog for tenant {tenant_id} in {rebuild_time:.2f}s")
            return results
            
        except Exception as e:
            logger.error(f"Failed to rebuild catalog for tenant {tenant_id}: {e}")
            raise CatalogLoadError(f"Catalog rebuild failed: {e}")
    
    async def get_catalog_stats(self, tenant_id: str) -> Dict[str, Any]:
        """
        Get comprehensive statistics for a tenant's catalog.
        
        Args:
            tenant_id: Tenant identifier
            
        Returns:
            Catalog statistics
        """
        try:
            catalog = self.load_tenant_catalog(tenant_id)
            index_stats = await self.rag_service.get_tenant_stats(tenant_id)
            
            # Calculate catalog statistics
            styles = {}
            colors = {}
            price_stats = {"min": None, "max": None, "avg": None}
            
            prices = []
            for product in catalog.products:
                # Count styles
                styles[product.style] = styles.get(product.style, 0) + 1
                
                # Count colors
                for color in product.color:
                    colors[color] = colors.get(color, 0) + 1
                
                # Collect prices
                if product.price is not None:
                    prices.append(product.price)
            
            if prices:
                price_stats = {
                    "min": min(prices),
                    "max": max(prices),
                    "avg": round(sum(prices) / len(prices), 2)
                }
            
            return {
                "tenant_id": tenant_id,
                "total_products": len(catalog.products),
                "styles": styles,
                "colors": dict(sorted(colors.items(), key=lambda x: x[1], reverse=True)[:10]),
                "price_stats": price_stats,
                "last_updated": catalog.last_updated,
                "index_stats": index_stats
            }
            
        except Exception as e:
            logger.error(f"Failed to get catalog stats for tenant {tenant_id}: {e}")
            raise