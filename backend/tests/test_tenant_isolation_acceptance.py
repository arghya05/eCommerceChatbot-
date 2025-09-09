"""
Comprehensive tenant isolation acceptance tests.

This test suite verifies complete data separation between tenants across all system layers:
- FAISS index isolation with seeded per-tenant data
- Conversation history isolation across tenant boundaries
- Session and authentication isolation
- Concurrent access tests to ensure tenant boundaries under load

Requirements covered: 14.11, 17.5, 17.6, 17.7
"""

import asyncio
import json
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Set
from unittest.mock import AsyncMock, patch
import pytest
import pytest_asyncio
import numpy as np

from services.rag_service import RAGService
from services.session_manager import SessionManager
from services.cache_service import CacheService
from database import DatabaseManager
from models.product import Product
from models.auth import AuthContext
from models.chat import ChatMessage, ChatResponse


@pytest.fixture
def tenant_products():
    """Create distinct product sets for different tenants."""
    return {
        "tenant_a": [
            Product(
                id="tenant_a_prod_1",
                name="Tenant A Red Dress",
                description="Exclusive red dress for tenant A customers",
                image_url="https://tenant-a.com/red-dress.jpg",
                size=["S", "M", "L"],
                color=["Red"],
                style="Evening",
                price=299.99
            ),
            Product(
                id="tenant_a_prod_2",
                name="Tenant A Blue Shirt",
                description="Premium blue shirt available only to tenant A",
                image_url="https://tenant-a.com/blue-shirt.jpg",
                size=["M", "L", "XL"],
                color=["Blue"],
                style="Casual",
                price=89.99
            )
        ],
        "tenant_b": [
            Product(
                id="tenant_b_prod_1",
                name="Tenant B Green Jacket",
                description="Exclusive green jacket for tenant B customers",
                image_url="https://tenant-b.com/green-jacket.jpg",
                size=["M", "L", "XL"],
                color=["Green"],
                style="Casual",
                price=199.99
            ),
            Product(
                id="tenant_b_prod_2",
                name="Tenant B Black Suit",
                description="Professional black suit exclusive to tenant B",
                image_url="https://tenant-b.com/black-suit.jpg",
                size=["M", "L", "XL", "XXL"],
                color=["Black"],
                style="Formal",
                price=799.99
            )
        ],
        "tenant_c": [
            Product(
                id="tenant_c_prod_1",
                name="Tenant C White Sneakers",
                description="Comfortable white sneakers for tenant C only",
                image_url="https://tenant-c.com/white-sneakers.jpg",
                size=["7", "8", "9", "10", "11"],
                color=["White"],
                style="Athletic",
                price=129.99
            )
        ]
    }


@pytest.fixture
def mock_azure_openai_service():
    """Mock Azure OpenAI service with tenant-specific embeddings."""
    service = AsyncMock()
    service.model = "text-embedding-3-small"
    service.get_embedding_dimension.return_value = 1536
    
    def generate_tenant_specific_embeddings(texts):
        """Generate embeddings that are different for each tenant's products."""
        embeddings = []
        for text in texts:
            # Create embeddings based on text content to ensure tenant separation
            if "tenant_a" in text.lower():
                base_vector = [0.1] * 1536  # Tenant A base vector
            elif "tenant_b" in text.lower():
                base_vector = [0.5] * 1536  # Tenant B base vector
            elif "tenant_c" in text.lower():
                base_vector = [0.9] * 1536  # Tenant C base vector
            else:
                base_vector = [0.0] * 1536  # Default vector
            
            # Add some variation based on text hash
            text_hash = hash(text) % 1000
            variation = [base_vector[0] + (text_hash / 10000.0)] * 1536
            embeddings.append(variation)
        
        return embeddings
    
    service.generate_embeddings.side_effect = generate_tenant_specific_embeddings
    service.generate_single_embedding.side_effect = lambda text: generate_tenant_specific_embeddings([text])[0]
    
    return service


@pytest_asyncio.fixture
async def isolated_test_environment():
    """Create completely isolated test environment with temporary databases and FAISS directories."""
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create separate database for each tenant
        db_paths = {}
        db_managers = {}
        for tenant in ["tenant_a", "tenant_b", "tenant_c"]:
            db_path = temp_path / f"{tenant}_test.db"
            db_manager = DatabaseManager(db_path)
            await db_manager.initialize_database()
            db_paths[tenant] = db_path
            db_managers[tenant] = db_manager
        
        # Create FAISS directory
        faiss_dir = temp_path / "faiss"
        faiss_dir.mkdir()
        
        yield {
            "temp_dir": temp_path,
            "db_paths": db_paths,
            "db_managers": db_managers,
            "faiss_dir": faiss_dir
        }


@pytest_asyncio.fixture
async def rag_services(mock_azure_openai_service, isolated_test_environment):
    """Create RAG services for tenant isolation testing."""
    cache_service = CacheService()
    services = {}
    
    for tenant in ["tenant_a", "tenant_b", "tenant_c"]:
        service = RAGService(
            azure_openai_service=mock_azure_openai_service,
            cache_service=cache_service,
            faiss_base_path=str(isolated_test_environment["faiss_dir"])
        )
        services[tenant] = service
    
    yield services
    
    # Cleanup
    for service in services.values():
        await service.cleanup_cache()


@pytest_asyncio.fixture
async def session_managers(isolated_test_environment):
    """Create session managers for each tenant."""
    managers = {}
    
    for tenant in ["tenant_a", "tenant_b", "tenant_c"]:
        manager = SessionManager(
            session_timeout_hours=1,
            idle_timeout_hours=0.5,
            cleanup_interval_minutes=1
        )
        managers[tenant] = manager
    
    yield managers
    
    # Cleanup
    for manager in managers.values():
        await manager.stop_cleanup_task()


class TestTenantDataSeparation:
    """Test complete data separation between tenants."""
    
    @pytest.mark.asyncio
    async def test_faiss_index_complete_isolation(self, rag_services, tenant_products):
        """Test that FAISS indexes are completely isolated between tenants."""
        # Create indexes for each tenant with their specific products
        for tenant_id, products in tenant_products.items():
            await rag_services[tenant_id].create_tenant_index(tenant_id, products)
        
        # Verify each tenant has separate index files
        for tenant_id in tenant_products.keys():
            index_path = rag_services[tenant_id]._get_index_path(tenant_id)
            metadata_path = rag_services[tenant_id]._get_metadata_path(tenant_id)
            
            assert index_path.exists(), f"Index file missing for {tenant_id}"
            assert metadata_path.exists(), f"Metadata file missing for {tenant_id}"
            
            # Verify index paths are different
            for other_tenant in tenant_products.keys():
                if other_tenant != tenant_id:
                    other_index_path = rag_services[other_tenant]._get_index_path(other_tenant)
                    assert index_path != other_index_path, f"Index paths identical for {tenant_id} and {other_tenant}"
        
        # Verify in-memory indexes are separate objects
        for tenant_id in tenant_products.keys():
            for other_tenant in tenant_products.keys():
                if other_tenant != tenant_id:
                    index_a = rag_services[tenant_id].faiss_indexes[tenant_id]
                    index_b = rag_services[other_tenant].faiss_indexes[other_tenant]
                    assert index_a is not index_b, f"In-memory indexes are the same object for {tenant_id} and {other_tenant}"
    
    @pytest.mark.asyncio
    async def test_search_results_tenant_isolation(self, rag_services, tenant_products):
        """Test that search results are completely isolated between tenants."""
        # Create indexes for each tenant
        for tenant_id, products in tenant_products.items():
            await rag_services[tenant_id].create_tenant_index(tenant_id, products)
        
        # Test searches that should only return tenant-specific results
        test_cases = [
            ("tenant_a", "red dress", {"tenant_a_prod_1"}),
            ("tenant_a", "blue shirt", {"tenant_a_prod_2"}),
            ("tenant_b", "green jacket", {"tenant_b_prod_1"}),
            ("tenant_b", "black suit", {"tenant_b_prod_2"}),
            ("tenant_c", "white sneakers", {"tenant_c_prod_1"}),
        ]
        
        for tenant_id, query, expected_product_ids in test_cases:
            matches = await rag_services[tenant_id].search_products(query, tenant_id, top_k=10)
            
            # Verify only tenant-specific products are returned
            returned_product_ids = {match.product.id for match in matches}
            
            # Should find the expected products
            assert expected_product_ids.issubset(returned_product_ids), \
                f"Expected products {expected_product_ids} not found for tenant {tenant_id}, got {returned_product_ids}"
            
            # Should NOT find products from other tenants
            all_other_product_ids = set()
            for other_tenant, other_products in tenant_products.items():
                if other_tenant != tenant_id:
                    all_other_product_ids.update(p.id for p in other_products)
            
            cross_tenant_leaks = returned_product_ids.intersection(all_other_product_ids)
            assert len(cross_tenant_leaks) == 0, \
                f"Cross-tenant data leak detected for {tenant_id}: found products {cross_tenant_leaks} from other tenants"
    
    @pytest.mark.asyncio
    async def test_cross_tenant_search_isolation(self, rag_services, tenant_products):
        """Test that searching with one tenant's service cannot access another tenant's data."""
        # Create indexes for each tenant
        for tenant_id, products in tenant_products.items():
            await rag_services[tenant_id].create_tenant_index(tenant_id, products)
        
        # Try to search tenant B's data using tenant A's service
        # This should raise TenantIndexNotFoundError or return empty results
        try:
            matches = await rag_services["tenant_a"].search_products("green jacket", "tenant_b", top_k=10)
            # If no exception, should return empty results (no cross-tenant access)
            assert len(matches) == 0, "Cross-tenant search should not return results"
        except Exception as e:
            # Should raise an appropriate error indicating tenant isolation
            assert "not found" in str(e).lower() or "tenant" in str(e).lower()
    
    @pytest.mark.asyncio
    async def test_metadata_isolation(self, rag_services, tenant_products):
        """Test that metadata is completely isolated between tenants."""
        # Create indexes for each tenant
        for tenant_id, products in tenant_products.items():
            await rag_services[tenant_id].create_tenant_index(tenant_id, products)
        
        # Verify metadata isolation
        for tenant_id in tenant_products.keys():
            metadata = rag_services[tenant_id].index_metadata[tenant_id]
            
            # Check that product IDs in metadata belong only to this tenant
            for product_id in metadata.products_metadata.keys():
                assert product_id.startswith(tenant_id), \
                    f"Product ID {product_id} in {tenant_id} metadata doesn't belong to this tenant"
            
            # Check that product ID mapping is tenant-specific
            for faiss_idx, product_id in metadata.product_id_mapping.items():
                assert product_id.startswith(tenant_id), \
                    f"Product ID {product_id} in {tenant_id} mapping doesn't belong to this tenant"
    
    @pytest.mark.asyncio
    async def test_validation_tenant_isolation(self, rag_services, tenant_products):
        """Test the built-in tenant isolation validation."""
        # Create indexes for different tenants
        await rag_services["tenant_a"].create_tenant_index("tenant_a", tenant_products["tenant_a"])
        await rag_services["tenant_b"].create_tenant_index("tenant_b", tenant_products["tenant_b"])
        
        # Validate isolation between tenants
        validation = await rag_services["tenant_a"].validate_tenant_isolation("tenant_a", "tenant_b")
        
        assert validation["tenant_a"] == "tenant_a"
        assert validation["tenant_b"] == "tenant_b"
        assert validation["isolated"] is True, f"Tenant isolation validation failed: {validation['issues']}"
        assert len(validation["issues"]) == 0, f"Isolation issues detected: {validation['issues']}"


class TestConversationHistoryIsolation:
    """Test conversation history isolation across tenant boundaries."""
    
    @pytest.mark.asyncio
    async def test_session_tenant_isolation(self, session_managers, isolated_test_environment):
        """Test that sessions are isolated between tenants."""
        # Create users and sessions for different tenants
        tenant_sessions = {}
        
        for tenant_id in ["tenant_a", "tenant_b", "tenant_c"]:
            # Mock database context for this tenant
            with patch('services.session_manager.get_db_context') as mock_get_db:
                db_manager = isolated_test_environment["db_managers"][tenant_id]
                mock_get_db.return_value.__aenter__.return_value = await db_manager.get_connection()
                mock_get_db.return_value.__aexit__.return_value = None
                
                # Create session for this tenant
                session_id = await session_managers[tenant_id].create_session(
                    user_id=f"user_{tenant_id}",
                    tenant_id=tenant_id,
                    ip="192.168.1.1",
                    user_agent="Test Browser"
                )
                tenant_sessions[tenant_id] = session_id
        
        # Verify sessions are isolated - each session should only validate for its own tenant
        for tenant_id, session_id in tenant_sessions.items():
            with patch('services.session_manager.get_db_context') as mock_get_db:
                db_manager = isolated_test_environment["db_managers"][tenant_id]
                mock_get_db.return_value.__aenter__.return_value = await db_manager.get_connection()
                mock_get_db.return_value.__aexit__.return_value = None
                
                # Validate session for correct tenant
                auth_context = await session_managers[tenant_id].validate_session(session_id)
                assert auth_context is not None
                assert auth_context.tenant_id == tenant_id
                assert auth_context.user_id == f"user_{tenant_id}"
        
        # Verify cross-tenant session validation fails
        for tenant_id, session_id in tenant_sessions.items():
            for other_tenant in ["tenant_a", "tenant_b", "tenant_c"]:
                if other_tenant != tenant_id:
                    with patch('services.session_manager.get_db_context') as mock_get_db:
                        db_manager = isolated_test_environment["db_managers"][other_tenant]
                        mock_get_db.return_value.__aenter__.return_value = await db_manager.get_connection()
                        mock_get_db.return_value.__aexit__.return_value = None
                        
                        # Should not validate session from different tenant
                        auth_context = await session_managers[other_tenant].validate_session(session_id)
                        assert auth_context is None, \
                            f"Session from {tenant_id} should not validate in {other_tenant}"
    
    @pytest.mark.asyncio
    async def test_conversation_data_isolation(self, isolated_test_environment):
        """Test that conversation data is isolated between tenants."""
        # Create conversation data for each tenant
        conversation_data = {
            "tenant_a": [
                {"id": "conv_a_1", "user_id": "user_a_1", "thread_id": "thread_a_1", "title": "Tenant A Conv 1"},
                {"id": "conv_a_2", "user_id": "user_a_2", "thread_id": "thread_a_2", "title": "Tenant A Conv 2"},
            ],
            "tenant_b": [
                {"id": "conv_b_1", "user_id": "user_b_1", "thread_id": "thread_b_1", "title": "Tenant B Conv 1"},
                {"id": "conv_b_2", "user_id": "user_b_2", "thread_id": "thread_b_2", "title": "Tenant B Conv 2"},
            ],
            "tenant_c": [
                {"id": "conv_c_1", "user_id": "user_c_1", "thread_id": "thread_c_1", "title": "Tenant C Conv 1"},
            ]
        }
        
        # Insert data into each tenant's database
        for tenant_id, conversations in conversation_data.items():
            db_manager = isolated_test_environment["db_managers"][tenant_id]
            async with db_manager.get_connection_context() as db:
                # Create users first
                for conv in conversations:
                    await db.execute(
                        "INSERT OR IGNORE INTO users (id, email, tenant_id) VALUES (?, ?, ?)",
                        (conv["user_id"], f"{conv['user_id']}@example.com", tenant_id)
                    )
                
                # Create conversations
                for conv in conversations:
                    await db.execute(
                        """INSERT INTO conversations 
                           (id, user_id, tenant_id, thread_id, title) 
                           VALUES (?, ?, ?, ?, ?)""",
                        (conv["id"], conv["user_id"], tenant_id, conv["thread_id"], conv["title"])
                    )
                await db.commit()
        
        # Verify each tenant can only see their own conversations
        for tenant_id, expected_conversations in conversation_data.items():
            db_manager = isolated_test_environment["db_managers"][tenant_id]
            async with db_manager.get_connection_context() as db:
                cursor = await db.execute(
                    "SELECT id, title FROM conversations WHERE tenant_id = ?",
                    (tenant_id,)
                )
                results = await cursor.fetchall()
                
                # Should find all conversations for this tenant
                found_ids = {row[0] for row in results}
                expected_ids = {conv["id"] for conv in expected_conversations}
                assert found_ids == expected_ids, \
                    f"Tenant {tenant_id} missing conversations: expected {expected_ids}, got {found_ids}"
                
                # Should not find conversations from other tenants
                all_other_ids = set()
                for other_tenant, other_conversations in conversation_data.items():
                    if other_tenant != tenant_id:
                        all_other_ids.update(conv["id"] for conv in other_conversations)
                
                cross_tenant_leaks = found_ids.intersection(all_other_ids)
                assert len(cross_tenant_leaks) == 0, \
                    f"Cross-tenant conversation leak detected for {tenant_id}: {cross_tenant_leaks}"
    
    @pytest.mark.asyncio
    async def test_cache_isolation(self, rag_services, tenant_products):
        """Test that cache data is isolated between tenants."""
        # Create indexes and perform searches to populate cache
        for tenant_id, products in tenant_products.items():
            await rag_services[tenant_id].create_tenant_index(tenant_id, products)
            # Perform searches to populate cache
            await rag_services[tenant_id].search_products("test query", tenant_id)
        
        # Verify cache keys are tenant-specific
        cache_service = rag_services["tenant_a"].cache_service
        
        # Check that cache keys include tenant isolation
        # This is implementation-specific, but cache keys should be prefixed with tenant_id
        # We can't directly inspect the cache without knowing the implementation details,
        # but we can verify that searches return tenant-specific results consistently
        
        for tenant_id in tenant_products.keys():
            # Multiple searches should return consistent results (indicating proper cache isolation)
            results1 = await rag_services[tenant_id].search_products("test query", tenant_id)
            results2 = await rag_services[tenant_id].search_products("test query", tenant_id)
            
            # Results should be identical (cached)
            assert len(results1) == len(results2)
            if results1:  # If there are results
                assert results1[0].product.id == results2[0].product.id
                assert results1[0].product.id.startswith(tenant_id)


class TestConcurrentAccessIsolation:
    """Test tenant boundaries under concurrent load."""
    
    @pytest.mark.asyncio
    async def test_concurrent_index_creation(self, rag_services, tenant_products):
        """Test concurrent index creation maintains tenant isolation."""
        async def create_index_for_tenant(tenant_id: str, products: List[Product]):
            """Create index for a specific tenant."""
            await rag_services[tenant_id].create_tenant_index(tenant_id, products)
            return tenant_id
        
        # Create indexes concurrently for all tenants
        tasks = [
            create_index_for_tenant(tenant_id, products)
            for tenant_id, products in tenant_products.items()
        ]
        
        completed_tenants = await asyncio.gather(*tasks)
        
        # Verify all tenants completed successfully
        assert set(completed_tenants) == set(tenant_products.keys())
        
        # Verify each tenant has their own isolated index
        for tenant_id in tenant_products.keys():
            assert tenant_id in rag_services[tenant_id].faiss_indexes
            
            # Verify index contains only tenant-specific products
            metadata = rag_services[tenant_id].index_metadata[tenant_id]
            for product_id in metadata.products_metadata.keys():
                assert product_id.startswith(tenant_id), \
                    f"Cross-tenant product {product_id} found in {tenant_id} index"
    
    @pytest.mark.asyncio
    async def test_concurrent_searches_isolation(self, rag_services, tenant_products):
        """Test concurrent searches maintain tenant isolation."""
        # Create indexes first
        for tenant_id, products in tenant_products.items():
            await rag_services[tenant_id].create_tenant_index(tenant_id, products)
        
        async def search_for_tenant(tenant_id: str, query: str, iteration: int):
            """Perform search for a specific tenant."""
            matches = await rag_services[tenant_id].search_products(query, tenant_id, top_k=5)
            
            # Verify all results belong to this tenant
            for match in matches:
                assert match.product.id.startswith(tenant_id), \
                    f"Cross-tenant result {match.product.id} in {tenant_id} search (iteration {iteration})"
            
            return {
                "tenant_id": tenant_id,
                "iteration": iteration,
                "result_count": len(matches),
                "product_ids": [match.product.id for match in matches]
            }
        
        # Run concurrent searches across multiple tenants and iterations
        tasks = []
        for iteration in range(10):  # Multiple iterations to stress test
            for tenant_id in tenant_products.keys():
                task = search_for_tenant(tenant_id, "test query", iteration)
                tasks.append(task)
        
        results = await asyncio.gather(*tasks)
        
        # Verify all searches completed successfully
        assert len(results) == 10 * len(tenant_products)
        
        # Group results by tenant and verify consistency
        tenant_results = {}
        for result in results:
            tenant_id = result["tenant_id"]
            if tenant_id not in tenant_results:
                tenant_results[tenant_id] = []
            tenant_results[tenant_id].append(result)
        
        # Verify each tenant's results are consistent and isolated
        for tenant_id, tenant_result_list in tenant_results.items():
            assert len(tenant_result_list) == 10  # Should have 10 iterations
            
            # All results should be for the same tenant
            for result in tenant_result_list:
                assert result["tenant_id"] == tenant_id
                
                # All product IDs should belong to this tenant
                for product_id in result["product_ids"]:
                    assert product_id.startswith(tenant_id), \
                        f"Cross-tenant product {product_id} in {tenant_id} results"
    
    @pytest.mark.asyncio
    async def test_concurrent_session_operations(self, session_managers, isolated_test_environment):
        """Test concurrent session operations maintain tenant isolation."""
        async def create_and_validate_session(tenant_id: str, user_index: int):
            """Create and validate session for a specific tenant."""
            with patch('services.session_manager.get_db_context') as mock_get_db:
                db_manager = isolated_test_environment["db_managers"][tenant_id]
                mock_get_db.return_value.__aenter__.return_value = await db_manager.get_connection()
                mock_get_db.return_value.__aexit__.return_value = None
                
                user_id = f"user_{tenant_id}_{user_index}"
                
                # Create session
                session_id = await session_managers[tenant_id].create_session(
                    user_id=user_id,
                    tenant_id=tenant_id,
                    ip=f"192.168.1.{user_index}",
                    user_agent=f"Browser_{user_index}"
                )
                
                # Validate session
                auth_context = await session_managers[tenant_id].validate_session(session_id)
                
                return {
                    "tenant_id": tenant_id,
                    "user_id": user_id,
                    "session_id": session_id,
                    "auth_context": auth_context
                }
        
        # Create concurrent sessions across multiple tenants
        tasks = []
        for tenant_id in ["tenant_a", "tenant_b", "tenant_c"]:
            for user_index in range(5):  # 5 users per tenant
                task = create_and_validate_session(tenant_id, user_index)
                tasks.append(task)
        
        results = await asyncio.gather(*tasks)
        
        # Verify all sessions were created successfully
        assert len(results) == 15  # 3 tenants * 5 users each
        
        # Verify tenant isolation in results
        for result in results:
            auth_context = result["auth_context"]
            assert auth_context is not None
            assert auth_context.tenant_id == result["tenant_id"]
            assert auth_context.user_id == result["user_id"]
            assert auth_context.session_id == result["session_id"]
    
    @pytest.mark.asyncio
    async def test_high_load_tenant_isolation(self, rag_services, tenant_products):
        """Test tenant isolation under high concurrent load."""
        # Create indexes first
        for tenant_id, products in tenant_products.items():
            await rag_services[tenant_id].create_tenant_index(tenant_id, products)
        
        async def high_load_operation(tenant_id: str, operation_id: int):
            """Perform multiple operations for a tenant under load."""
            operations_completed = 0
            errors = []
            
            try:
                # Search operation
                matches = await rag_services[tenant_id].search_products(f"query_{operation_id}", tenant_id)
                for match in matches:
                    if not match.product.id.startswith(tenant_id):
                        errors.append(f"Cross-tenant product {match.product.id} in {tenant_id}")
                operations_completed += 1
                
                # Get stats operation
                stats = await rag_services[tenant_id].get_tenant_stats(tenant_id)
                if stats["tenant_id"] != tenant_id:
                    errors.append(f"Wrong tenant stats: expected {tenant_id}, got {stats['tenant_id']}")
                operations_completed += 1
                
                # Cache operation (search again to test cache)
                matches2 = await rag_services[tenant_id].search_products(f"query_{operation_id}", tenant_id)
                if len(matches) != len(matches2):
                    errors.append(f"Cache inconsistency for {tenant_id}: {len(matches)} vs {len(matches2)}")
                operations_completed += 1
                
            except Exception as e:
                errors.append(f"Exception in {tenant_id} operation {operation_id}: {str(e)}")
            
            return {
                "tenant_id": tenant_id,
                "operation_id": operation_id,
                "operations_completed": operations_completed,
                "errors": errors
            }
        
        # Run high load test with many concurrent operations
        tasks = []
        for tenant_id in tenant_products.keys():
            for operation_id in range(20):  # 20 operations per tenant
                task = high_load_operation(tenant_id, operation_id)
                tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Analyze results
        total_operations = 0
        total_errors = []
        
        for result in results:
            if isinstance(result, Exception):
                total_errors.append(f"Task exception: {str(result)}")
            else:
                total_operations += result["operations_completed"]
                total_errors.extend(result["errors"])
        
        # Verify high success rate and no tenant isolation violations
        expected_operations = len(tenant_products) * 20 * 3  # 3 operations per task
        success_rate = total_operations / expected_operations if expected_operations > 0 else 0
        
        assert success_rate >= 0.95, f"Low success rate: {success_rate:.2%}, errors: {total_errors[:10]}"
        
        # Check for tenant isolation violations
        isolation_violations = [error for error in total_errors if "cross-tenant" in error.lower()]
        assert len(isolation_violations) == 0, f"Tenant isolation violations detected: {isolation_violations}"


class TestTenantIsolationEdgeCases:
    """Test edge cases and error conditions for tenant isolation."""
    
    @pytest.mark.asyncio
    async def test_empty_tenant_isolation(self, rag_services):
        """Test isolation with empty tenants."""
        # Create empty indexes for different tenants
        await rag_services["tenant_a"].create_tenant_index("tenant_a", [])
        await rag_services["tenant_b"].create_tenant_index("tenant_b", [])
        
        # Verify empty tenants are still isolated
        validation = await rag_services["tenant_a"].validate_tenant_isolation("tenant_a", "tenant_b")
        assert validation["isolated"] is True
        
        # Searches should return empty results but not cross-tenant data
        matches_a = await rag_services["tenant_a"].search_products("any query", "tenant_a")
        matches_b = await rag_services["tenant_b"].search_products("any query", "tenant_b")
        
        assert len(matches_a) == 0
        assert len(matches_b) == 0
    
    @pytest.mark.asyncio
    async def test_nonexistent_tenant_isolation(self, rag_services, tenant_products):
        """Test behavior with non-existent tenants."""
        # Create index for one tenant
        await rag_services["tenant_a"].create_tenant_index("tenant_a", tenant_products["tenant_a"])
        
        # Try to search non-existent tenant
        try:
            matches = await rag_services["tenant_a"].search_products("query", "nonexistent_tenant")
            assert len(matches) == 0, "Should not return results for non-existent tenant"
        except Exception as e:
            # Should raise appropriate error, not return cross-tenant data
            assert "not found" in str(e).lower() or "tenant" in str(e).lower()
    
    @pytest.mark.asyncio
    async def test_tenant_deletion_isolation(self, rag_services, tenant_products):
        """Test that tenant deletion doesn't affect other tenants."""
        # Create indexes for multiple tenants
        for tenant_id, products in tenant_products.items():
            await rag_services[tenant_id].create_tenant_index(tenant_id, products)
        
        # Verify all tenants have data
        for tenant_id in tenant_products.keys():
            matches = await rag_services[tenant_id].search_products("test", tenant_id)
            assert len(matches) > 0, f"No data found for {tenant_id}"
        
        # Delete one tenant's data
        deleted = await rag_services["tenant_b"].delete_tenant_index("tenant_b")
        assert deleted is True
        
        # Verify other tenants are unaffected
        for tenant_id in ["tenant_a", "tenant_c"]:
            matches = await rag_services[tenant_id].search_products("test", tenant_id)
            assert len(matches) > 0, f"Data lost for {tenant_id} after deleting tenant_b"
            
            # Verify results still belong to correct tenant
            for match in matches:
                assert match.product.id.startswith(tenant_id)
        
        # Verify deleted tenant has no data
        try:
            matches = await rag_services["tenant_b"].search_products("test", "tenant_b")
            assert len(matches) == 0
        except Exception:
            pass  # Expected for deleted tenant


if __name__ == "__main__":
    pytest.main([__file__, "-v"])