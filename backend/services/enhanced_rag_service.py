"""
Enhanced RAG service with improved search accuracy and category filtering.

This enhanced version includes:
1. Better text preprocessing for embeddings
2. Category-aware search filtering
3. Improved ranking with category matching
4. Semantic query expansion
"""

import re
from typing import Dict, List, Optional, Set
from models.product import Product, ProductMatch
from .rag_service import RAGService


class EnhancedRAGService(RAGService):
    """Enhanced RAG service with improved search accuracy."""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # Category mappings for better classification
        self.category_keywords = {
            'shoes': {
                'primary': ['shoe', 'shoes', 'boot', 'boots', 'sneaker', 'sneakers', 
                          'sandal', 'sandals', 'loafer', 'loafers', 'heel', 'heels',
                          'pump', 'pumps', 'oxford', 'oxfords', 'moccasin', 'moccasins',
                          'bootie', 'booties', 'slipper', 'slippers', 'footwear',
                          'running shoe', 'walking shoe', 'athletic shoe', 'dress shoe',
                          'work boot', 'hiking boot', 'ankle boot', 'knee boot'],
                'secondary': ['running', 'walking', 'athletic', 'casual', 'formal', 
                            'dress', 'work', 'hiking', 'sport', 'comfort', 'leather',
                            'canvas', 'mesh', 'waterproof', 'slip-on', 'lace-up']
            },
            'clothing': {
                'primary': ['dress', 'dresses', 'shirt', 'shirts', 'pant', 'pants',
                          'jean', 'jeans', 'top', 'tops', 'blouse', 'blouses',
                          'sweater', 'sweaters', 'jacket', 'jackets', 'coat', 'coats'],
                'secondary': ['apparel', 'clothing', 'wear', 'garment', 'outfit']
            },
            'accessories': {
                'primary': ['bag', 'bags', 'purse', 'purses', 'wallet', 'wallets',
                          'belt', 'belts', 'watch', 'watches', 'jewelry', 'necklace'],
                'secondary': ['accessory', 'accessories']
            }
        }
        
        # Department mappings
        self.department_categories = {
            'shoes': ['shoes', 'footwear'],
            'clothing': ['mens', 'womens', 'unisex', 'clothing', 'apparel'],
            'tools': ['tools & home improvement', 'automotive'],
            'beauty': ['beauty', 'beauty & personal care', 'health & household'],
            'sports': ['sports & outdoors'],
            'home': ['home & kitchen', 'patio, lawn & garden']
        }
    
    def _extract_product_category(self, product: Product) -> str:
        """Extract the most likely category for a product."""
        text = f"{product.name} {product.description}".lower()
        
        # Check for explicit category keywords with more lenient matching
        for category, keywords in self.category_keywords.items():
            primary_matches = sum(1 for kw in keywords['primary'] if kw in text)
            secondary_matches = sum(1 for kw in keywords['secondary'] if kw in text)
            
            # More lenient matching - single primary keyword is enough for shoes
            if category == 'shoes' and primary_matches >= 1:
                return category
            # For other categories, keep stricter matching
            elif primary_matches >= 2 or (primary_matches >= 1 and secondary_matches >= 1):
                return category
        
        # Check department mapping
        department = getattr(product, 'department', '').lower()
        for category, dept_keywords in self.department_categories.items():
            if any(dept in department for dept in dept_keywords):
                return category
        
        return 'general'
    
    def _create_enhanced_product_text(self, product: Product) -> str:
        """Create enhanced text representation for better embeddings."""
        # Extract category
        category = self._extract_product_category(product)
        
        # Build enhanced text with category emphasis
        text_parts = []
        
        # Add category as a strong signal
        if category != 'general':
            text_parts.append(f"CATEGORY:{category}")
        
        # Add product name (most important)
        text_parts.append(f"NAME:{product.name}")
        
        # Add description with keyword extraction
        description = product.description
        if description:
            # Extract key descriptive words
            key_words = self._extract_key_descriptors(description)
            text_parts.append(f"DESCRIPTION:{description}")
            if key_words:
                text_parts.append(f"KEYWORDS:{' '.join(key_words)}")
        
        # Add structured attributes
        if product.style:
            text_parts.append(f"STYLE:{product.style}")
        
        if product.color:
            text_parts.append(f"COLORS:{' '.join(product.color)}")
        
        if product.size:
            # Clean up size information
            clean_sizes = [s for s in product.size if not any(x in s.lower() for x in ['inches', 'pounds', 'ounces'])]
            if clean_sizes:
                text_parts.append(f"SIZES:{' '.join(clean_sizes)}")
        
        # Add department if available
        department = getattr(product, 'department', '')
        if department:
            text_parts.append(f"DEPARTMENT:{department}")
        
        return ' '.join(text_parts)
    
    def _extract_key_descriptors(self, text: str) -> List[str]:
        """Extract key descriptive words from product description."""
        # Common descriptive words for products
        descriptors = set()
        
        # Material words
        materials = ['cotton', 'leather', 'suede', 'canvas', 'mesh', 'polyester', 
                    'wool', 'silk', 'denim', 'knit', 'fleece', 'rubber']
        
        # Style words
        styles = ['casual', 'formal', 'athletic', 'vintage', 'modern', 'classic',
                 'elegant', 'comfortable', 'breathable', 'waterproof', 'lightweight']
        
        # Occasion words
        occasions = ['work', 'office', 'party', 'wedding', 'running', 'hiking',
                    'everyday', 'special', 'outdoor', 'indoor']
        
        text_lower = text.lower()
        
        # Find material mentions
        for material in materials:
            if material in text_lower:
                descriptors.add(material)
        
        # Find style mentions
        for style in styles:
            if style in text_lower:
                descriptors.add(style)
        
        # Find occasion mentions
        for occasion in occasions:
            if occasion in text_lower:
                descriptors.add(occasion)
        
        return list(descriptors)
    
    def _detect_query_category(self, query: str) -> Optional[str]:
        """Detect the intended category from user query."""
        query_lower = query.lower()
        
        for category, keywords in self.category_keywords.items():
            # Check for primary keywords (strong signal)
            for keyword in keywords['primary']:
                if keyword in query_lower:
                    return category
        
        return None
    
    async def create_tenant_index(
        self,
        tenant_id: str,
        products: List[Product],
        force_rebuild: bool = False
    ) -> None:
        """Create tenant index with enhanced product text."""
        # Override the parent method to use enhanced text creation
        async with self._get_tenant_lock(tenant_id):
            index_path = self._get_index_path(tenant_id)
            
            if index_path.exists() and not force_rebuild:
                logger.info(f"Index already exists for tenant {tenant_id}, skipping creation")
                return
            
            if not products:
                # Call parent method for empty index
                await super().create_tenant_index(tenant_id, products, force_rebuild)
                return
            
            import time
            logger.info(f"Creating enhanced FAISS index for tenant {tenant_id} with {len(products)} products")
            start_time = time.time()
            
            try:
                # Generate enhanced embeddings for all products
                product_texts = []
                for product in products:
                    # Use enhanced text creation
                    enhanced_text = self._create_enhanced_product_text(product)
                    product_texts.append(enhanced_text)
                
                logger.info(f"Generating embeddings for {len(product_texts)} products with enhanced text")
                embeddings = await self._generate_cached_embeddings(product_texts, tenant_id)
                
                if len(embeddings) != len(products):
                    raise RAGServiceError(f"Embedding count mismatch: {len(embeddings)} != {len(products)}")
                
                # Continue with standard index creation
                import numpy as np
                import faiss
                
                # Convert to numpy array and normalize for cosine similarity
                embeddings_array = np.array(embeddings, dtype=np.float32)
                faiss.normalize_L2(embeddings_array)
                
                # Create FAISS index
                dimension = embeddings_array.shape[1]
                index = await self._create_empty_index(dimension)
                
                # Add embeddings to index
                index.add(embeddings_array)
                
                # Create enhanced metadata with categories
                product_id_mapping = {i: products[i].id for i in range(len(products))}
                products_metadata = {}
                
                for product in products:
                    category = self._extract_product_category(product)
                    products_metadata[product.id] = {
                        "name": product.name,
                        "description": product.description,
                        "style": product.style,
                        "color": product.color,
                        "size": product.size,
                        "price": product.price,
                        "image_url": product.image_url,
                        "category": category,  # Add extracted category
                        "department": getattr(product, 'department', ''),
                        "enhanced_text": self._create_enhanced_product_text(product)
                    }
                
                from .rag_service import FAISSIndexMetadata
                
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
                    f"Created enhanced FAISS index for tenant {tenant_id} in {creation_time:.2f}s, "
                    f"size: {len(products)}, dimension: {dimension}"
                )
                
            except Exception as e:
                logger.error(f"Failed to create enhanced index for tenant {tenant_id}: {e}")
                # Try fallback to standard index creation
                logger.info("Falling back to standard index creation...")
                try:
                    await super().create_tenant_index(tenant_id, products, force_rebuild)
                    logger.info("Standard index creation succeeded as fallback")
                    return
                except Exception as fallback_error:
                    logger.error(f"Fallback index creation also failed: {fallback_error}")
                    raise RAGServiceError(f"Enhanced index creation failed: {e}, fallback also failed: {fallback_error}")
    
    async def search_products_with_category_filter(
        self,
        query: str,
        tenant_id: str,
        top_k: int = 10,
        min_score: float = 0.0,
        category_filter: Optional[str] = None
    ) -> List[ProductMatch]:
        """
        Enhanced search with automatic category detection and filtering.
        
        Args:
            query: Search query text
            tenant_id: Tenant identifier
            top_k: Maximum number of results to return
            min_score: Minimum similarity score threshold
            category_filter: Optional category to filter by
            
        Returns:
            List of product matches with category-aware ranking
        """
        try:
            # Detect category from query if not provided
            if not category_filter:
                category_filter = self._detect_query_category(query)
            
            # Get more results initially for filtering
            initial_top_k = min(top_k * 10, 300)  # Get 10x more for filtering
            
            # Perform standard search
            matches = await self.search_products(
                query=query,
                tenant_id=tenant_id,
                top_k=initial_top_k,
                min_score=min_score
            )
            
            if not matches:
                return matches
            
            # Apply category filtering if detected
            if category_filter:
                logger.info(f"Applying category filter: {category_filter}")
                filtered_matches = []
                
                for match in matches:
                    # Get product metadata to check category
                    index, metadata = await self.get_tenant_index(tenant_id)
                    product_metadata = metadata.products_metadata.get(match.product.id)
                    
                    if product_metadata:
                        product_category = product_metadata.get('category', 'general')
                        
                        # More lenient inclusion criteria
                        include_product = False
                        
                        # Direct category match
                        if product_category == category_filter:
                            include_product = True
                            # Boost score for category matches
                            match.score = min(match.score * 1.2, 1.0)
                            match.reasoning = f"Category match ({category_filter}): {match.reasoning}"
                        
                        # High similarity regardless of category
                        elif match.score > 0.5:
                            include_product = True
                            match.reasoning = f"High similarity: {match.reasoning}"
                        
                        # Category keyword in product name/description
                        elif category_filter:
                            product_text = f"{match.product.name} {match.product.description}".lower()
                            filter_keywords = self.category_keywords.get(category_filter, {}).get('primary', [])
                            if any(keyword in product_text for keyword in filter_keywords):
                                include_product = True
                                match.score = min(match.score * 1.1, 1.0)
                                match.reasoning = f"Keyword match ({category_filter}): {match.reasoning}"
                        
                        if include_product:
                            filtered_matches.append(match)
                
                # Sort by boosted scores
                filtered_matches.sort(key=lambda x: x.score, reverse=True)
                matches = filtered_matches[:top_k]
                
                logger.info(f"Category filtering reduced results from {len(matches)} to {len(filtered_matches)}")
            
            return matches[:top_k]
            
        except Exception as e:
            logger.error(f"Enhanced search failed for tenant {tenant_id}: {e}")
            # Fallback to standard search
            return await self.search_products(query, tenant_id, top_k, min_score)


# Import required modules at the top
import logging
import time
from .rag_service import RAGServiceError

logger = logging.getLogger(__name__)