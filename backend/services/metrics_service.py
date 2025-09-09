"""
Metrics collection service for observability and monitoring.

This service provides comprehensive metrics collection for authentication,
WebSocket connections, FAISS operations, and LangGraph execution times.
"""
import time
import asyncio
import logging
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import defaultdict, deque
from threading import Lock
import statistics

logger = logging.getLogger(__name__)


@dataclass
class MetricPoint:
    """Individual metric data point."""
    name: str
    value: float
    timestamp: datetime
    labels: Dict[str, str] = field(default_factory=dict)


@dataclass
class CounterMetric:
    """Counter metric that only increases."""
    name: str
    value: int = 0
    labels: Dict[str, str] = field(default_factory=dict)
    
    def increment(self, amount: int = 1):
        """Increment counter by specified amount."""
        self.value += amount


@dataclass
class GaugeMetric:
    """Gauge metric that can increase or decrease."""
    name: str
    value: float = 0.0
    labels: Dict[str, str] = field(default_factory=dict)
    
    def set(self, value: float):
        """Set gauge to specific value."""
        self.value = value
    
    def increment(self, amount: float = 1.0):
        """Increment gauge by specified amount."""
        self.value += amount
    
    def decrement(self, amount: float = 1.0):
        """Decrement gauge by specified amount."""
        self.value -= amount


@dataclass
class HistogramMetric:
    """Histogram metric for tracking distributions."""
    name: str
    values: deque = field(default_factory=lambda: deque(maxlen=1000))
    labels: Dict[str, str] = field(default_factory=dict)
    
    def observe(self, value: float):
        """Add observation to histogram."""
        self.values.append(value)
    
    def get_stats(self) -> Dict[str, float]:
        """Get statistical summary of histogram."""
        if not self.values:
            return {
                "count": 0,
                "sum": 0.0,
                "min": 0.0,
                "max": 0.0,
                "mean": 0.0,
                "median": 0.0,
                "p95": 0.0,
                "p99": 0.0
            }
        
        values_list = list(self.values)
        return {
            "count": len(values_list),
            "sum": sum(values_list),
            "min": min(values_list),
            "max": max(values_list),
            "mean": statistics.mean(values_list),
            "median": statistics.median(values_list),
            "p95": statistics.quantiles(values_list, n=20)[18] if len(values_list) >= 20 else max(values_list),
            "p99": statistics.quantiles(values_list, n=100)[98] if len(values_list) >= 100 else max(values_list)
        }


class MetricsService:
    """
    Centralized metrics collection service.
    
    Provides thread-safe metrics collection for:
    - Authentication success/failure rates
    - Active WebSocket connections
    - FAISS query latency and performance
    - LangGraph execution times
    - System health metrics
    """
    
    def __init__(self):
        self._lock = Lock()
        self._counters: Dict[str, CounterMetric] = {}
        self._gauges: Dict[str, GaugeMetric] = {}
        self._histograms: Dict[str, HistogramMetric] = {}
        self._start_time = datetime.utcnow()
        
        # Initialize core metrics
        self._initialize_core_metrics()
        
        logger.info("Metrics service initialized")
    
    def _initialize_core_metrics(self):
        """Initialize core application metrics."""
        # Authentication metrics
        self._counters["auth_success_total"] = CounterMetric("auth_success_total")
        self._counters["auth_failed_total"] = CounterMetric("auth_failed_total")
        
        # WebSocket metrics
        self._gauges["ws_active_connections"] = GaugeMetric("ws_active_connections")
        self._counters["ws_connections_total"] = CounterMetric("ws_connections_total")
        self._counters["ws_disconnections_total"] = CounterMetric("ws_disconnections_total")
        self._counters["ws_messages_sent_total"] = CounterMetric("ws_messages_sent_total")
        self._counters["ws_messages_received_total"] = CounterMetric("ws_messages_received_total")
        
        # FAISS metrics
        self._histograms["faiss_query_latency_seconds"] = HistogramMetric("faiss_query_latency_seconds")
        self._histograms["faiss_index_load_seconds"] = HistogramMetric("faiss_index_load_seconds")
        self._counters["faiss_queries_total"] = CounterMetric("faiss_queries_total")
        self._counters["faiss_index_loads_total"] = CounterMetric("faiss_index_loads_total")
        
        # LangGraph metrics
        self._histograms["langgraph_execution_seconds"] = HistogramMetric("langgraph_execution_seconds")
        self._histograms["langgraph_step_seconds"] = HistogramMetric("langgraph_step_seconds")
        self._counters["langgraph_executions_total"] = CounterMetric("langgraph_executions_total")
        self._counters["langgraph_errors_total"] = CounterMetric("langgraph_errors_total")
        
        # System metrics
        self._gauges["system_uptime_seconds"] = GaugeMetric("system_uptime_seconds")
        self._counters["http_requests_total"] = CounterMetric("http_requests_total")
        self._histograms["http_request_duration_seconds"] = HistogramMetric("http_request_duration_seconds")
    
    # Authentication metrics
    def record_auth_success(self, tenant_id: str, user_id: str):
        """Record successful authentication."""
        with self._lock:
            self._counters["auth_success_total"].increment()
        logger.debug(f"Auth success recorded for user {user_id} in tenant {tenant_id}")
    
    def record_auth_failure(self, reason: str, ip_address: Optional[str] = None):
        """Record authentication failure."""
        with self._lock:
            self._counters["auth_failed_total"].increment()
        logger.debug(f"Auth failure recorded: {reason} from IP {ip_address}")
    
    # WebSocket metrics
    def record_ws_connection(self, user_id: str, tenant_id: str):
        """Record new WebSocket connection."""
        with self._lock:
            self._gauges["ws_active_connections"].increment()
            self._counters["ws_connections_total"].increment()
        logger.debug(f"WebSocket connection recorded for user {user_id} in tenant {tenant_id}")
    
    def record_ws_disconnection(self, user_id: str, tenant_id: str):
        """Record WebSocket disconnection."""
        with self._lock:
            self._gauges["ws_active_connections"].decrement()
            self._counters["ws_disconnections_total"].increment()
        logger.debug(f"WebSocket disconnection recorded for user {user_id} in tenant {tenant_id}")
    
    def record_ws_message_sent(self, message_type: str):
        """Record WebSocket message sent."""
        with self._lock:
            self._counters["ws_messages_sent_total"].increment()
        logger.debug(f"WebSocket message sent: {message_type}")
    
    def record_ws_message_received(self, message_type: str):
        """Record WebSocket message received."""
        with self._lock:
            self._counters["ws_messages_received_total"].increment()
        logger.debug(f"WebSocket message received: {message_type}")
    
    # FAISS metrics
    def record_faiss_query(self, tenant_id: str, latency_seconds: float, result_count: int):
        """Record FAISS query execution."""
        with self._lock:
            self._histograms["faiss_query_latency_seconds"].observe(latency_seconds)
            self._counters["faiss_queries_total"].increment()
        logger.debug(f"FAISS query recorded for tenant {tenant_id}: {latency_seconds:.3f}s, {result_count} results")
    
    def record_faiss_index_load(self, tenant_id: str, load_time_seconds: float):
        """Record FAISS index loading time."""
        with self._lock:
            self._histograms["faiss_index_load_seconds"].observe(load_time_seconds)
            self._counters["faiss_index_loads_total"].increment()
        logger.debug(f"FAISS index load recorded for tenant {tenant_id}: {load_time_seconds:.3f}s")
    
    # LangGraph metrics
    def record_langgraph_execution(self, execution_time_seconds: float, step_count: int, success: bool):
        """Record LangGraph execution."""
        with self._lock:
            self._histograms["langgraph_execution_seconds"].observe(execution_time_seconds)
            self._counters["langgraph_executions_total"].increment()
            if not success:
                self._counters["langgraph_errors_total"].increment()
        logger.debug(f"LangGraph execution recorded: {execution_time_seconds:.3f}s, {step_count} steps, success={success}")
    
    def record_langgraph_step(self, step_name: str, step_time_seconds: float):
        """Record individual LangGraph step execution."""
        with self._lock:
            self._histograms["langgraph_step_seconds"].observe(step_time_seconds)
        logger.debug(f"LangGraph step recorded: {step_name} took {step_time_seconds:.3f}s")
    
    # HTTP metrics
    def record_http_request(self, method: str, path: str, status_code: int, duration_seconds: float):
        """Record HTTP request."""
        with self._lock:
            self._counters["http_requests_total"].increment()
            self._histograms["http_request_duration_seconds"].observe(duration_seconds)
        logger.debug(f"HTTP request recorded: {method} {path} -> {status_code} in {duration_seconds:.3f}s")
    
    # System metrics
    def update_system_uptime(self):
        """Update system uptime metric."""
        uptime = (datetime.utcnow() - self._start_time).total_seconds()
        with self._lock:
            self._gauges["system_uptime_seconds"].set(uptime)
    
    # Metrics retrieval
    def get_all_metrics(self) -> Dict[str, Any]:
        """Get all current metrics."""
        with self._lock:
            # Update uptime before returning metrics
            self.update_system_uptime()
            
            metrics = {
                "counters": {name: {"value": counter.value, "labels": counter.labels} 
                           for name, counter in self._counters.items()},
                "gauges": {name: {"value": gauge.value, "labels": gauge.labels} 
                         for name, gauge in self._gauges.items()},
                "histograms": {name: {**histogram.get_stats(), "labels": histogram.labels} 
                             for name, histogram in self._histograms.items()},
                "timestamp": datetime.utcnow().isoformat(),
                "uptime_seconds": self._gauges["system_uptime_seconds"].value
            }
        
        return metrics
    
    def get_counter(self, name: str) -> Optional[CounterMetric]:
        """Get specific counter metric."""
        with self._lock:
            return self._counters.get(name)
    
    def get_gauge(self, name: str) -> Optional[GaugeMetric]:
        """Get specific gauge metric."""
        with self._lock:
            return self._gauges.get(name)
    
    def get_histogram(self, name: str) -> Optional[HistogramMetric]:
        """Get specific histogram metric."""
        with self._lock:
            return self._histograms.get(name)
    
    def get_health_metrics(self) -> Dict[str, Any]:
        """Get key health metrics for monitoring."""
        with self._lock:
            self.update_system_uptime()
            
            # Calculate error rates
            auth_success = self._counters["auth_success_total"].value
            auth_failed = self._counters["auth_failed_total"].value
            auth_total = auth_success + auth_failed
            auth_success_rate = (auth_success / auth_total * 100) if auth_total > 0 else 100.0
            
            langgraph_total = self._counters["langgraph_executions_total"].value
            langgraph_errors = self._counters["langgraph_errors_total"].value
            langgraph_success_rate = ((langgraph_total - langgraph_errors) / langgraph_total * 100) if langgraph_total > 0 else 100.0
            
            # Get FAISS performance stats
            faiss_stats = self._histograms["faiss_query_latency_seconds"].get_stats()
            
            return {
                "authentication": {
                    "success_rate_percent": round(auth_success_rate, 2),
                    "total_attempts": auth_total,
                    "failed_attempts": auth_failed
                },
                "websockets": {
                    "active_connections": self._gauges["ws_active_connections"].value,
                    "total_connections": self._counters["ws_connections_total"].value,
                    "messages_sent": self._counters["ws_messages_sent_total"].value,
                    "messages_received": self._counters["ws_messages_received_total"].value
                },
                "faiss": {
                    "total_queries": self._counters["faiss_queries_total"].value,
                    "avg_latency_ms": round(faiss_stats["mean"] * 1000, 2) if faiss_stats["count"] > 0 else 0,
                    "p95_latency_ms": round(faiss_stats["p95"] * 1000, 2) if faiss_stats["count"] > 0 else 0,
                    "index_loads": self._counters["faiss_index_loads_total"].value
                },
                "langgraph": {
                    "success_rate_percent": round(langgraph_success_rate, 2),
                    "total_executions": langgraph_total,
                    "error_count": langgraph_errors,
                    "avg_execution_time_ms": round(self._histograms["langgraph_execution_seconds"].get_stats()["mean"] * 1000, 2) if langgraph_total > 0 else 0
                },
                "system": {
                    "uptime_seconds": self._gauges["system_uptime_seconds"].value,
                    "http_requests_total": self._counters["http_requests_total"].value
                },
                "timestamp": datetime.utcnow().isoformat()
            }


class MetricsTimer:
    """Context manager for timing operations."""
    
    def __init__(self, metrics_service: MetricsService, metric_name: str, **labels):
        self.metrics_service = metrics_service
        self.metric_name = metric_name
        self.labels = labels
        self.start_time = None
    
    def __enter__(self):
        self.start_time = time.time()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.start_time is not None:
            duration = time.time() - self.start_time
            
            # Record to appropriate histogram based on metric name
            if "faiss_query" in self.metric_name:
                self.metrics_service.record_faiss_query(
                    tenant_id=self.labels.get("tenant_id", "unknown"),
                    latency_seconds=duration,
                    result_count=self.labels.get("result_count", 0)
                )
            elif "langgraph" in self.metric_name:
                self.metrics_service.record_langgraph_step(
                    step_name=self.labels.get("step_name", "unknown"),
                    step_time_seconds=duration
                )
            elif "http" in self.metric_name:
                self.metrics_service.record_http_request(
                    method=self.labels.get("method", "unknown"),
                    path=self.labels.get("path", "unknown"),
                    status_code=self.labels.get("status_code", 0),
                    duration_seconds=duration
                )


# Global metrics service instance
metrics_service = MetricsService()