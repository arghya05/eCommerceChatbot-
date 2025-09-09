"""
Monitoring and observability endpoints.

Provides endpoints for metrics collection, health checks, and system monitoring.
"""
import logging
from typing import Dict, Any, Optional
from datetime import datetime

from fastapi import APIRouter, Request, HTTPException, Query, Depends
from fastapi.responses import JSONResponse, PlainTextResponse

from services.metrics_service import metrics_service
from services.health_service import health_service, HealthStatus
from middleware.auth_middleware import get_current_auth_context
from models.auth import AuthContext

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/monitoring", tags=["monitoring"])


@router.get("/health")
async def health_check(
    force_refresh: bool = Query(False, description="Force refresh of health checks"),
    detailed: bool = Query(False, description="Include detailed check information")
) -> Dict[str, Any]:
    """
    Comprehensive health check endpoint.
    
    Returns overall system health status and individual service checks.
    This endpoint is designed for load balancers and monitoring systems.
    """
    try:
        health_summary = await health_service.get_health_summary(force_refresh=force_refresh)
        
        # Determine HTTP status code based on health
        overall_status = health_summary["overall_status"]
        if overall_status == HealthStatus.HEALTHY.value:
            status_code = 200
        elif overall_status == HealthStatus.DEGRADED.value:
            status_code = 200  # Still serving traffic but with warnings
        else:  # UNHEALTHY or UNKNOWN
            status_code = 503
        
        # Filter response based on detailed flag
        if not detailed:
            # Return simplified response for load balancers
            response = {
                "status": overall_status,
                "timestamp": health_summary["timestamp"],
                "version": "1.0.0"
            }
        else:
            response = health_summary
            response["version"] = "1.0.0"
        
        return JSONResponse(content=response, status_code=status_code)
        
    except Exception as e:
        logger.error(f"Health check endpoint failed: {e}", exc_info=True)
        return JSONResponse(
            content={
                "status": HealthStatus.UNHEALTHY.value,
                "timestamp": datetime.utcnow().isoformat(),
                "error": "Health check failed",
                "version": "1.0.0"
            },
            status_code=503
        )


@router.get("/health/live")
async def liveness_probe() -> Dict[str, str]:
    """
    Kubernetes liveness probe endpoint.
    
    Returns 200 if the application is running and can serve requests.
    This is a lightweight check that doesn't test external dependencies.
    """
    return {
        "status": "alive",
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/health/ready")
async def readiness_probe() -> Dict[str, Any]:
    """
    Kubernetes readiness probe endpoint.
    
    Returns 200 if the application is ready to serve requests.
    This checks critical dependencies like database connectivity.
    """
    try:
        # Check only critical services for readiness
        checks = await health_service.check_all()
        critical_services = ["database"]
        
        ready = True
        failed_services = []
        
        for service in critical_services:
            if service in checks:
                if checks[service].status == HealthStatus.UNHEALTHY:
                    ready = False
                    failed_services.append(service)
        
        if ready:
            return JSONResponse(
                content={
                    "status": "ready",
                    "timestamp": datetime.utcnow().isoformat()
                },
                status_code=200
            )
        else:
            return JSONResponse(
                content={
                    "status": "not_ready",
                    "failed_services": failed_services,
                    "timestamp": datetime.utcnow().isoformat()
                },
                status_code=503
            )
            
    except Exception as e:
        logger.error(f"Readiness probe failed: {e}", exc_info=True)
        return JSONResponse(
            content={
                "status": "not_ready",
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat()
            },
            status_code=503
        )


@router.get("/metrics")
async def get_metrics(
    format: str = Query("json", description="Response format: json or prometheus"),
    auth_context: AuthContext = Depends(get_current_auth_context)
) -> Any:
    """
    Get application metrics.
    
    Requires authentication. Returns metrics in JSON or Prometheus format.
    """
    try:
        all_metrics = metrics_service.get_all_metrics()
        
        if format.lower() == "prometheus":
            # Convert to Prometheus format
            prometheus_output = _convert_to_prometheus_format(all_metrics)
            return PlainTextResponse(content=prometheus_output, media_type="text/plain")
        else:
            # Return JSON format
            return {
                "metrics": all_metrics,
                "format": "json",
                "timestamp": datetime.utcnow().isoformat()
            }
            
    except Exception as e:
        logger.error(f"Metrics endpoint failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to retrieve metrics")


@router.get("/metrics/health")
async def get_health_metrics() -> Dict[str, Any]:
    """
    Get key health metrics for monitoring dashboards.
    
    This endpoint provides a subset of metrics focused on system health
    and is accessible without authentication for monitoring systems.
    """
    try:
        health_metrics = metrics_service.get_health_metrics()
        return {
            "health_metrics": health_metrics,
            "timestamp": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Health metrics endpoint failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to retrieve health metrics")


@router.get("/metrics/performance")
async def get_performance_metrics(
    auth_context: AuthContext = Depends(get_current_auth_context)
) -> Dict[str, Any]:
    """
    Get detailed performance metrics.
    
    Requires authentication. Provides detailed performance data for
    FAISS queries, LangGraph execution, and system performance.
    """
    try:
        # Get specific performance-related metrics
        faiss_latency = metrics_service.get_histogram("faiss_query_latency_seconds")
        langgraph_execution = metrics_service.get_histogram("langgraph_execution_seconds")
        langgraph_steps = metrics_service.get_histogram("langgraph_step_seconds")
        http_duration = metrics_service.get_histogram("http_request_duration_seconds")
        
        performance_data = {
            "faiss_performance": faiss_latency.get_stats() if faiss_latency else {},
            "langgraph_performance": {
                "execution_times": langgraph_execution.get_stats() if langgraph_execution else {},
                "step_times": langgraph_steps.get_stats() if langgraph_steps else {}
            },
            "http_performance": http_duration.get_stats() if http_duration else {},
            "timestamp": datetime.utcnow().isoformat()
        }
        
        return performance_data
        
    except Exception as e:
        logger.error(f"Performance metrics endpoint failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to retrieve performance metrics")


@router.post("/metrics/reset")
async def reset_metrics(
    auth_context: AuthContext = Depends(get_current_auth_context)
) -> Dict[str, str]:
    """
    Reset all metrics counters and histograms.
    
    Requires authentication. Use with caution as this will clear all
    collected metrics data.
    """
    try:
        # Create new metrics service instance to reset all data
        global metrics_service
        from services.metrics_service import MetricsService
        metrics_service = MetricsService()
        
        logger.warning(f"Metrics reset by user {auth_context.user_id} in tenant {auth_context.tenant_id}")
        
        return {
            "message": "All metrics have been reset",
            "timestamp": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Metrics reset failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to reset metrics")


def _convert_to_prometheus_format(metrics: Dict[str, Any]) -> str:
    """
    Convert metrics to Prometheus exposition format.
    
    Args:
        metrics: Metrics dictionary from metrics service
        
    Returns:
        Prometheus-formatted metrics string
    """
    lines = []
    timestamp = int(datetime.utcnow().timestamp() * 1000)
    
    # Add metadata
    lines.append("# HELP ecommerce_chatbot_info Application information")
    lines.append("# TYPE ecommerce_chatbot_info gauge")
    lines.append(f'ecommerce_chatbot_info{{version="1.0.0"}} 1 {timestamp}')
    lines.append("")
    
    # Convert counters
    for name, data in metrics.get("counters", {}).items():
        metric_name = f"ecommerce_chatbot_{name}"
        lines.append(f"# HELP {metric_name} Counter metric")
        lines.append(f"# TYPE {metric_name} counter")
        
        labels = _format_prometheus_labels(data.get("labels", {}))
        lines.append(f"{metric_name}{labels} {data['value']} {timestamp}")
        lines.append("")
    
    # Convert gauges
    for name, data in metrics.get("gauges", {}).items():
        metric_name = f"ecommerce_chatbot_{name}"
        lines.append(f"# HELP {metric_name} Gauge metric")
        lines.append(f"# TYPE {metric_name} gauge")
        
        labels = _format_prometheus_labels(data.get("labels", {}))
        lines.append(f"{metric_name}{labels} {data['value']} {timestamp}")
        lines.append("")
    
    # Convert histograms
    for name, data in metrics.get("histograms", {}).items():
        metric_name = f"ecommerce_chatbot_{name}"
        lines.append(f"# HELP {metric_name} Histogram metric")
        lines.append(f"# TYPE {metric_name} histogram")
        
        labels = _format_prometheus_labels(data.get("labels", {}))
        
        # Add histogram buckets (simplified)
        buckets = [0.001, 0.01, 0.1, 0.5, 1.0, 5.0, 10.0, float("inf")]
        count = data.get("count", 0)
        
        for bucket in buckets:
            bucket_labels = labels.rstrip("}") + f',le="{bucket}"}}' if labels != "{}" else f'{{le="{bucket}"}}'
            lines.append(f"{metric_name}_bucket{bucket_labels} {count} {timestamp}")
        
        lines.append(f"{metric_name}_sum{labels} {data.get('sum', 0)} {timestamp}")
        lines.append(f"{metric_name}_count{labels} {count} {timestamp}")
        lines.append("")
    
    return "\n".join(lines)


def _format_prometheus_labels(labels: Dict[str, str]) -> str:
    """Format labels for Prometheus exposition format."""
    if not labels:
        return ""
    
    formatted_labels = []
    for key, value in labels.items():
        # Escape quotes in values
        escaped_value = str(value).replace('"', '\\"')
        formatted_labels.append(f'{key}="{escaped_value}"')
    
    return "{" + ",".join(formatted_labels) + "}"