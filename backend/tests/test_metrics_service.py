"""
Tests for the metrics service.

Tests metrics collection, storage, and retrieval functionality.
"""
import pytest
import time
from datetime import datetime

from services.metrics_service import MetricsService, MetricsTimer


class TestMetricsService:
    """Test cases for MetricsService."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.metrics_service = MetricsService()
    
    def test_initialization(self):
        """Test metrics service initialization."""
        assert self.metrics_service is not None
        
        # Check that core metrics are initialized
        metrics = self.metrics_service.get_all_metrics()
        
        assert "counters" in metrics
        assert "gauges" in metrics
        assert "histograms" in metrics
        
        # Check specific metrics exist
        assert "auth_success_total" in metrics["counters"]
        assert "ws_active_connections" in metrics["gauges"]
        assert "faiss_query_latency_seconds" in metrics["histograms"]
    
    def test_auth_metrics(self):
        """Test authentication metrics recording."""
        # Record successful authentication
        self.metrics_service.record_auth_success("tenant1", "user1")
        
        # Record failed authentication
        self.metrics_service.record_auth_failure("invalid_session", "192.168.1.1")
        
        # Check metrics
        metrics = self.metrics_service.get_all_metrics()
        
        assert metrics["counters"]["auth_success_total"]["value"] == 1
        assert metrics["counters"]["auth_failed_total"]["value"] == 1
    
    def test_websocket_metrics(self):
        """Test WebSocket metrics recording."""
        # Record connection
        self.metrics_service.record_ws_connection("user1", "tenant1")
        
        # Record messages
        self.metrics_service.record_ws_message_sent("chat_response")
        self.metrics_service.record_ws_message_received("chat_message")
        
        # Record disconnection
        self.metrics_service.record_ws_disconnection("user1", "tenant1")
        
        # Check metrics
        metrics = self.metrics_service.get_all_metrics()
        
        assert metrics["gauges"]["ws_active_connections"]["value"] == 0  # Connected then disconnected
        assert metrics["counters"]["ws_connections_total"]["value"] == 1
        assert metrics["counters"]["ws_disconnections_total"]["value"] == 1
        assert metrics["counters"]["ws_messages_sent_total"]["value"] == 1
        assert metrics["counters"]["ws_messages_received_total"]["value"] == 1
    
    def test_faiss_metrics(self):
        """Test FAISS metrics recording."""
        # Record query
        self.metrics_service.record_faiss_query("tenant1", 0.150, 5)
        
        # Record index load
        self.metrics_service.record_faiss_index_load("tenant1", 2.5)
        
        # Check metrics
        metrics = self.metrics_service.get_all_metrics()
        
        assert metrics["counters"]["faiss_queries_total"]["value"] == 1
        assert metrics["counters"]["faiss_index_loads_total"]["value"] == 1
        
        # Check histogram stats
        query_stats = metrics["histograms"]["faiss_query_latency_seconds"]
        assert query_stats["count"] == 1
        assert query_stats["mean"] == 0.150
        
        load_stats = metrics["histograms"]["faiss_index_load_seconds"]
        assert load_stats["count"] == 1
        assert load_stats["mean"] == 2.5
    
    def test_langgraph_metrics(self):
        """Test LangGraph metrics recording."""
        # Record successful execution
        self.metrics_service.record_langgraph_execution(1.5, 4, True)
        
        # Record failed execution
        self.metrics_service.record_langgraph_execution(0.8, 2, False)
        
        # Record individual steps
        self.metrics_service.record_langgraph_step("query_understanding", 0.2)
        self.metrics_service.record_langgraph_step("retrieve", 0.5)
        
        # Check metrics
        metrics = self.metrics_service.get_all_metrics()
        
        assert metrics["counters"]["langgraph_executions_total"]["value"] == 2
        assert metrics["counters"]["langgraph_errors_total"]["value"] == 1
        
        # Check execution times
        exec_stats = metrics["histograms"]["langgraph_execution_seconds"]
        assert exec_stats["count"] == 2
        
        # Check step times
        step_stats = metrics["histograms"]["langgraph_step_seconds"]
        assert step_stats["count"] == 2
    
    def test_http_metrics(self):
        """Test HTTP request metrics recording."""
        # Record successful request
        self.metrics_service.record_http_request("GET", "/api/health", 200, 0.05)
        
        # Record failed request
        self.metrics_service.record_http_request("POST", "/api/chat", 500, 1.2)
        
        # Check metrics
        metrics = self.metrics_service.get_all_metrics()
        
        assert metrics["counters"]["http_requests_total"]["value"] == 2
        
        # Check duration histogram
        duration_stats = metrics["histograms"]["http_request_duration_seconds"]
        assert duration_stats["count"] == 2
    
    def test_health_metrics(self):
        """Test health metrics retrieval."""
        # Add some test data
        self.metrics_service.record_auth_success("tenant1", "user1")
        self.metrics_service.record_auth_failure("invalid_session", "192.168.1.1")
        self.metrics_service.record_ws_connection("user1", "tenant1")
        self.metrics_service.record_faiss_query("tenant1", 0.1, 3)
        self.metrics_service.record_langgraph_execution(1.0, 3, True)
        
        # Get health metrics
        health_metrics = self.metrics_service.get_health_metrics()
        
        # Check structure
        assert "authentication" in health_metrics
        assert "websockets" in health_metrics
        assert "faiss" in health_metrics
        assert "langgraph" in health_metrics
        assert "system" in health_metrics
        assert "timestamp" in health_metrics
        
        # Check authentication metrics
        auth_metrics = health_metrics["authentication"]
        assert auth_metrics["success_rate_percent"] == 50.0  # 1 success, 1 failure
        assert auth_metrics["total_attempts"] == 2
        
        # Check WebSocket metrics
        ws_metrics = health_metrics["websockets"]
        assert ws_metrics["active_connections"] == 1
        assert ws_metrics["total_connections"] == 1
        
        # Check FAISS metrics
        faiss_metrics = health_metrics["faiss"]
        assert faiss_metrics["total_queries"] == 1
        assert faiss_metrics["avg_latency_ms"] == 100.0  # 0.1s = 100ms
        
        # Check LangGraph metrics
        lg_metrics = health_metrics["langgraph"]
        assert lg_metrics["success_rate_percent"] == 100.0
        assert lg_metrics["total_executions"] == 1
    
    def test_metrics_timer_context_manager(self):
        """Test MetricsTimer context manager."""
        # Test FAISS query timing
        with MetricsTimer(self.metrics_service, "faiss_query", tenant_id="tenant1", result_count=5):
            time.sleep(0.01)  # Simulate work
        
        # Check that metrics were recorded
        metrics = self.metrics_service.get_all_metrics()
        assert metrics["counters"]["faiss_queries_total"]["value"] == 1
        
        # Check that timing was recorded
        query_stats = metrics["histograms"]["faiss_query_latency_seconds"]
        assert query_stats["count"] == 1
        assert query_stats["mean"] >= 0.01  # Should be at least 10ms
    
    def test_histogram_statistics(self):
        """Test histogram statistical calculations."""
        histogram = self.metrics_service.get_histogram("faiss_query_latency_seconds")
        
        # Add test data
        test_values = [0.1, 0.2, 0.15, 0.3, 0.25, 0.18, 0.22, 0.12, 0.28, 0.16]
        for value in test_values:
            histogram.observe(value)
        
        stats = histogram.get_stats()
        
        assert stats["count"] == len(test_values)
        assert stats["min"] == min(test_values)
        assert stats["max"] == max(test_values)
        assert abs(stats["mean"] - sum(test_values) / len(test_values)) < 0.001
        assert stats["sum"] == sum(test_values)
        
        # Check percentiles exist
        assert "p95" in stats
        assert "p99" in stats
        assert "median" in stats
    
    def test_counter_operations(self):
        """Test counter metric operations."""
        counter = self.metrics_service.get_counter("auth_success_total")
        
        initial_value = counter.value
        
        # Test increment
        counter.increment()
        assert counter.value == initial_value + 1
        
        # Test increment with amount
        counter.increment(5)
        assert counter.value == initial_value + 6
    
    def test_gauge_operations(self):
        """Test gauge metric operations."""
        gauge = self.metrics_service.get_gauge("ws_active_connections")
        
        initial_value = gauge.value
        
        # Test set
        gauge.set(10.5)
        assert gauge.value == 10.5
        
        # Test increment
        gauge.increment(2.5)
        assert gauge.value == 13.0
        
        # Test decrement
        gauge.decrement(3.0)
        assert gauge.value == 10.0
    
    def test_system_uptime_metric(self):
        """Test system uptime metric."""
        # Update uptime
        self.metrics_service.update_system_uptime()
        
        # Get metrics
        metrics = self.metrics_service.get_all_metrics()
        
        # Check uptime is recorded
        uptime = metrics["gauges"]["system_uptime_seconds"]["value"]
        assert uptime > 0
        assert isinstance(uptime, (int, float))
    
    def test_metrics_thread_safety(self):
        """Test that metrics operations are thread-safe."""
        import threading
        import time
        
        def worker():
            for i in range(100):
                self.metrics_service.record_auth_success("tenant1", f"user{i}")
                time.sleep(0.001)  # Small delay to increase chance of race conditions
        
        # Start multiple threads
        threads = []
        for _ in range(5):
            thread = threading.Thread(target=worker)
            threads.append(thread)
            thread.start()
        
        # Wait for all threads to complete
        for thread in threads:
            thread.join()
        
        # Check final count
        metrics = self.metrics_service.get_all_metrics()
        assert metrics["counters"]["auth_success_total"]["value"] == 500  # 5 threads * 100 increments