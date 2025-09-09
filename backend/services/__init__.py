"""
Services package for the e-commerce chatbot backend.
"""
# Import session manager conditionally to avoid import issues during testing
try:
    from .session_manager import SessionManager, session_manager
    _session_imports = ["SessionManager", "session_manager"]
except ImportError:
    _session_imports = []

from .openrouter_service import OpenRouterService, OpenRouterError, OpenRouterRateLimitError, OpenRouterServiceUnavailableError
from .assemblyai_service import AssemblyAIService, AssemblyAIError, AssemblyAIRateLimitError, AssemblyAIServiceUnavailableError
from .azure_openai_service import AzureOpenAIService, AzureOpenAIError, AzureOpenAIRateLimitError, AzureOpenAIServiceUnavailableError

__all__ = _session_imports + [
    "OpenRouterService", 
    "OpenRouterError", 
    "OpenRouterRateLimitError", 
    "OpenRouterServiceUnavailableError",
    "AssemblyAIService", 
    "AssemblyAIError", 
    "AssemblyAIRateLimitError", 
    "AssemblyAIServiceUnavailableError",
    "AzureOpenAIService", 
    "AzureOpenAIError", 
    "AzureOpenAIRateLimitError", 
    "AzureOpenAIServiceUnavailableError"
]