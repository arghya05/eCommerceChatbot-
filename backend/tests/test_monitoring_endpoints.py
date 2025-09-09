"""
Tests for monitoring endpoints.

Tests health check and metrics endpoints functionality.
"""
import pytest
import json
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
from datetime import datetime

from main import app
from services.health_service import HealthStatus, HealthCheck
from models.auth import AuthContext


class TestMonitoringEndpoints:
    """Test cases for monitoring endpoints."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.client = TestClient(app)
    
    def test_health_endpoint_healthy(self):
        """Test health endpoint with healthy status."""
        with patch('routers.monitoring.health_service') as mock_health_service:
            # Mock healthy status
            mock_health_service.get_health_summary = AsyncMock(return_value={
                "overall_status": "healthy",
                "timestamp": datetime.utcnow().isoformat(),
                "checks": {
                    "database": {
                        "status": "healthy",
                        "message": "Database connection successful"
                    }
                }
            })
            
            response = self.client.get("/monitoring/health")
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "healthy"
            assert "timestamp" in data
            assert "version" in data
    
    def test_health_endpoint_unhealthy(self):
        """Test health endpoint with unhealthy status."""
        with patch('routers.monitoring.health_service') as mock_health_service:
            # Mock unhealthy status
            mock_health_service.get_health_summary = AsyncMock(return_value={
                "overall_status": "unhealthy",
                "timestamp": datetime.utcnow().isoformat(),
                "checks": {
                    "database": {
                        "status": "unhealthy",
                        "message": "Database connection failed"
                    }
                }
            })
            
            response = self.client.get("/monitoring/health")
            
            assert response.status_code == 503
            data = response.json()
            assert data["status"] == "unhealthy"
    
    def test_health_endpoint_detailed(self):
        """Test health endpoint with detailed information."""
        with patch('routers.monitoring.health_service') as mock_health_service:
            # Mock detailed health data
            mock_health_service.get_health_summary = AsyncMock(return_value={
                "overall_status": "healthy",
                "timestamp": datetime.utcnow().isoformat(),
                "checks": {
                    "database": {
                        "status": "healthy",
                        "message": "Database connection successful",
                        "response_time_ms": 25.5
                    },
                    "openrouter_api": {
                        "status": "healthy",
                        "message": "OpenRouter API accessible",
                        "response_time_ms": 150.0
                    }
                },
                "metrics": {
                    "authentication": {"success_rate_percent": 95.0},
                    "websockets": {"active_connections": 3}
                }
            })
            
            response = self.client.get("/monitoring/health?detailed=true")
            
            assert response.status_code == 200
            data = response.json()
            assert "checks" in data
            assert "metrics" in data
            assert len(data["checks"]) == 2
    
    def test_health_endpoint_force_refresh(self):
        """Test health endpoint with force refresh."""
        with patch('routers.monitoring.health_service') as mock_health_service:
            mock_health_service.get_health_summary = AsyncMock(return_value={
                "overall_status": "healthy",
                "timestamp": datetime.utcnow().isoformat(),
                "checks": {}
            })
            
            response = self.client.get("/monitoring/health?force_refresh=true")
            
            assert response.status_code == 200
            # Verify force_refresh was passed to the service
            mock_health_service.get_health_summary.assert_called_once_with(force_refresh=True)
    
    def test_health_endpoint_exception(self):
        """Test health endpoint when service raises exception."""
        with patch('routers.monitoring.health_service') as mock_health_service:
            # Mock service exception
            mock_health_service.get_health_summary = AsyncMock(side_effect=Exception("Service error"))
            
            response = self.client.get("/monitoring/health")
            
            assert response.status_code == 503
            data = response.json()
            assert data["status"] == "unhealthy"
            assert "error" in data
    
    def test_liveness_probe(self):
        """Test Kubernetes liveness probe endpoint."""
        response = self.client.get("/monitoring/health/live")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "alive"
        assert "timestamp" in data
    
    def test_readiness_probe_ready(self):
        """Test Kubernetes readiness probe when ready."""
        with patch('routers.monitoring.health_service') as mock_health_service:
            # Mock ready state
            mock_health_service.check_all = AsyncMock(return_value={
                "database": HealthCheck("database", HealthStatus.HEALTHY, "OK")
            })
            
            response = self.client.get("/monitoring/health/ready")
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "ready"
    
    def test_readiness_probe_not_ready(self):
        """Test Kubernetes readiness probe when not ready."""
        with patch('routers.monitoring.health_service') as mock_health_service:
            # Mock not ready state
            mock_health_service.check_all = AsyncMock(return_value={
                "database": HealthCheck("database", HealthStatus.UNHEALTHY, "Connection failed")
            })
            
            response = self.client.get("/monitoring/health/ready")
            
            assert response.status_code == 503
            data = response.json()
            assert data["status"] == "not_ready"
            assert "failed_services" in data
            assert "database" in data["failed_services"]
    
    def test_readiness_probe_exception(self):
        """Test readiness probe when service raises exception."""
        with patch('routers.monitoring.health_service') as mock_health_service:
            mock_health_service.check_all = AsyncMock(side_effect=Exception("Service error"))
            
            response = self.client.get("/monitoring/health/ready")
            
            assert response.status_code == 503
            data = response.json()
            assert data["status"] == "not_ready"
            assert "error" in data
    
    def test_metrics_endpoint_json_format(self):
        """Test metrics endpoint with JSON format."""
        with patch('routers.monitoring.metrics_service') as mock_metrics_service, \
             patch('routers.monitoring.get_current_auth_context') as mock_auth:
            
            # Mock authentication
            mock_auth.return_value = AuthContext(
                user_id="user1",
                tenant_id="tenant1",
                session_id="session1"
            )
            
            # Mock metrics data
            mock_metrics_service.get_all_metrics.return_value = {
                "counters": {
                    "auth_success_total": {"value": 100, "labels": {}}
                },
                "gauges": {
                    "ws_active_connections": {"value": 5, "labels": {}}
                },
                "histograms": {
                    "faiss_query_latency_seconds": {
                        "count": 50,
                        "mean": 0.15,
                        "labels": {}
                    }
                }
            }
            
            response = self.client.get("/monitoring/metrics")
            
            assert response.status_code == 200
            data = response.json()
            assert "metrics" in data
            assert data["format"] == "json"
            assert "timestamp" in data
    
    def test_metrics_endpoint_prometheus_format(self):
        """Test metrics endpoint with Prometheus format."""
        with patch('routers.monitoring.metrics_service') as mock_metrics_service, \
             patch('routers.monitoring.get_current_auth_context') as mock_auth:
            
            # Mock authentication
            mock_auth.return_value = AuthContext(
                user_id="user1",
                tenant_id="tenant1",
                session_id="session1"
            )
            
            # Mock metrics data
            mock_metrics_service.get_all_metrics.return_value = {
                "counters": {
                    "auth_success_total": {"value": 100, "labels": {}}
                },
                "gauges": {
                    "ws_active_connections": {"value": 5, "labels": {}}
                },
                "histograms": {
                    "faiss_query_latency_seconds": {
                        "count": 50,
                        "sum": 7.5,
                        "mean": 0.15,
                        "labels": {}
                    }
                }
            }
            
            response = self.client.get("/monitoring/metrics?format=prometheus")
            
            assert response.status_code == 200
            assert response.headers["content-type"] == "text/plain; charset=utf-8"
            
            content = response.text
            assert "ecommerce_chatbot_auth_success_total" in content
            assert "ecommerce_chatbot_ws_active_connections" in content
            assert "ecommerce_chatbot_faiss_query_latency_seconds" in content
    
    def test_metrics_endpoint_unauthorized(self):
        """Test metrics endpoint without authentication."""
        with patch('routers.monitoring.get_current_auth_context') as mock_auth:
            # Mock authentication failure
            from fastapi import HTTPException
            mock_auth.side_effect = HTTPException(status_code=401, detail="Authentication required")
            
            response = self.client.get("/monitoring/metrics")
            
            assert response.status_code == 401
    
    def test_health_metrics_endpoint(self):
        """Test health metrics endpoint (no auth required)."""
        with patch('routers.monitoring.metrics_service') as mock_metrics_service:
            # Mock health metrics
            mock_metrics_service.get_health_metrics.return_value = {
                "authentication": {
                    "success_rate_percent": 95.0,
                    "total_attempts": 1000,
                    "failed_attempts": 50
                },
                "websockets": {
                    "active_connections": 5,
                    "total_connections": 100
                },
                "faiss": {
                    "total_queries": 500,
                    "avg_latency_ms": 150.0
                }
            }
            
            response = self.client.get("/monitoring/metrics/health")
            
            assert response.status_code == 200
            data = response.json()
            assert "health_metrics" in data
            assert "timestamp" in data
            
            health_metrics = data["health_metrics"]
            assert "authentication" in health_metrics
            assert "websockets" in health_metrics
            assert "faiss" in health_metrics
    
    def test_performance_metrics_endpoint(self):
        """Test performance metrics endpoint."""
        with patch('routers.monitoring.metrics_service') as mock_metrics_service, \
             patch('routers.monitoring.get_current_auth_context') as mock_auth:
            
            # Mock authentication
            mock_auth.return_value = AuthContext(
                user_id="user1",
                tenant_id="tenant1",
                session_id="session1"
            )
            
            # Mock histogram metrics
            mock_histogram = MagicMock()
            mock_histogram.get_stats.return_value = {
                "count": 100,
                "mean": 0.15,
                "p95": 0.25,
                "p99": 0.35
            }
            
            mock_metrics_service.get_histogram.return_value = mock_histogram
            
            response = self.client.get("/monitoring/metrics/performance")
            
            assert response.status_code == 200
            data = response.json()
            assert "faiss_performance" in data
            assert "langgraph_performance" in data
            assert "http_performance" in data
            assert "timestamp" in data
    
    def test_metrics_reset_endpoint(self):
        """Test metrics reset endpoint."""
        with patch('routers.monitoring.get_current_auth_context') as mock_auth:
            # Mock authentication
            mock_auth.return_value = AuthContext(
                user_id="user1",
                tenant_id="tenant1",
                session_id="session1"
            )
            
            response = self.client.post("/monitoring/metrics/reset")
            
            assert response.status_code == 200
            data = response.json()
            assert "message" in data
            assert "All metrics have been reset" in data["message"]
            assert "timestamp" in data
    
    def test_prometheus_format_conversion(self):
        """Test Prometheus format conversion utility."""
        from routers.monitoring import _convert_to_prometheus_format
        
        metrics = {
            "counters": {
                "test_counter": {"value": 42, "labels": {"service": "test"}}
            },
            "gauges": {
                "test_gauge": {"value": 3.14, "labels": {}}
            },
            "histograms": {
                "test_histogram": {
                    "count": 10,
                    "sum": 15.5,
                    "mean": 1.55,
                    "labels": {"endpoint": "/api/test"}
                }
            }
        }
        
        prometheus_output = _convert_to_prometheus_format(metrics)
        
        # Check that output contains expected Prometheus format elements
        assert "# HELP ecommerce_chatbot_test_counter Counter metric" in prometheus_output
        assert "# TYPE ecommerce_chatbot_test_counter counter" in prometheus_output
        assert 'ecommerce_chatbot_test_counter{service="test"} 42' in prometheus_output
        
        assert "# HELP ecommerce_chatbot_test_gauge Gauge metric" in prometheus_output
        assert "# TYPE ecommerce_chatbot_test_gauge gauge" in prometheus_output
        assert "ecommerce_chatbot_test_gauge 3.14" in prometheus_output
        
        assert "# HELP ecommerce_chatbot_test_histogram Histogram metric" in prometheus_output
        assert "# TYPE ecommerce_chatbot_test_histogram histogram" in prometheus_output
        assert 'ecommerce_chatbot_test_histogram_count{endpoint="/api/test"} 10' in prometheus_output
        assert 'ecommerce_chatbot_test_histogram_sum{endpoint="/api/test"} 15.5' in prometheus_output
    
    def test_prometheus_labels_formatting(self):
        """Test Prometheus labels formatting utility."""
        from routers.monitoring import _format_prometheus_labels
        
        # Test empty labels
        assert _format_prometheus_labels({}) == ""
        
        # Test single label
        labels = {"service": "test"}
        result = _format_prometheus_labels(labels)
        assert result == '{service="test"}'
        
        # Test multiple labels
        labels = {"service": "test", "endpoint": "/api/health"}
        result = _format_prometheus_labels(labels)
        assert 'service="test"' in result
        assert 'endpoint="/api/health"' in result
        
        # Test label value escaping
        labels = {"message": 'Error: "Connection failed"'}
        result = _format_prometheus_labels(labels)
        assert 'message="Error: \\"Connection failed\\""' in result