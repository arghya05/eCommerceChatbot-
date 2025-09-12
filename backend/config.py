"""
Configuration management for the chatbot application.
Handles loading and validation of environment variables.
"""
import os
from typing import Optional, List
from pydantic import BaseModel, EmailStr, validator
from services.email_service import EmailConfig


class AuthConfig(BaseModel):
    """Authentication configuration settings."""
    verification_code_expiry_minutes: int = 15
    password_salt_rounds: int = 12
    log_level: str = "INFO"
    log_file: str = "logs/auth.log"
    max_login_attempts: int = 5
    lockout_duration_minutes: int = 30


class SecurityConfig(BaseModel):
    """Security configuration settings."""
    bcrypt_rounds: int = 12
    jwt_secret_key: str
    csrf_secret_key: str
    session_secret_key: str
    
    @validator('jwt_secret_key', 'csrf_secret_key', 'session_secret_key')
    def validate_secret_keys(cls, v):
        if len(v) < 32:
            raise ValueError('Secret keys must be at least 32 characters long')
        return v


class DatabaseConfig(BaseModel):
    """Database configuration settings."""
    url: str = "sqlite:///./data/chatbot.db"


class AppSettings:
    """Main application settings loaded from environment variables."""
    
    def __init__(self):
        # Application
        self.environment = os.getenv("ENVIRONMENT", "development")
        self.debug = os.getenv("DEBUG", "true").lower() == "true"
        self.log_level = os.getenv("LOG_LEVEL", "INFO")
        
        # Database
        self.database_url = os.getenv("DATABASE_URL", "sqlite:///./data/chatbot.db")
        
        # Session
        self.session_secret_key = os.getenv("SESSION_SECRET_KEY", "")
        self.session_cookie_name = os.getenv("SESSION_COOKIE_NAME", "chatbot_session")
        self.session_timeout_hours = int(os.getenv("SESSION_TIMEOUT_HOURS", "24"))
        
        # CORS
        self.allowed_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
        
        # Rate Limiting
        self.rate_limit_per_minute = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
        self.rate_limit_per_hour = int(os.getenv("RATE_LIMIT_PER_HOUR", "1000"))
        
        # Email/SMTP
        self.smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_username = os.getenv("SMTP_USERNAME")
        self.smtp_password = os.getenv("SMTP_PASSWORD")
        self.smtp_use_tls = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
        self.smtp_from_name = os.getenv("SMTP_FROM_NAME", "Chat & Shop")
        
        # Authentication
        self.auth_verification_code_expiry_minutes = int(os.getenv("AUTH_VERIFICATION_CODE_EXPIRY_MINUTES", "15"))
        self.auth_password_salt_rounds = int(os.getenv("AUTH_PASSWORD_SALT_ROUNDS", "12"))
        self.auth_log_level = os.getenv("AUTH_LOG_LEVEL", "INFO")
        self.auth_log_file = os.getenv("AUTH_LOG_FILE", "logs/auth.log")
        self.auth_max_login_attempts = int(os.getenv("AUTH_MAX_LOGIN_ATTEMPTS", "5"))
        self.auth_lockout_duration_minutes = int(os.getenv("AUTH_LOCKOUT_DURATION_MINUTES", "30"))
        
        # Security
        self.bcrypt_rounds = int(os.getenv("BCRYPT_ROUNDS", "12"))
        self.jwt_secret_key = os.getenv("JWT_SECRET_KEY")
        self.csrf_secret_key = os.getenv("CSRF_SECRET_KEY")
        
        # OpenRouter
        self.openrouter_api_key = os.getenv("OPENROUTER_API_KEY")
        self.openrouter_base_url = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
        
        # AssemblyAI
        self.assemblyai_key = os.getenv("ASSEMBLYAI_KEY")
        
        # Azure OpenAI
        self.azure_openai_api_key = os.getenv("AZURE_OPENAI_API_KEY")
        self.azure_openai_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        self.azure_openai_embedding_model = os.getenv("AZURE_OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
        self.azure_openai_api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-06-01")
        self.azure_openai_embedding_dimensions = int(os.getenv("AZURE_OPENAI_EMBEDDING_DIMENSIONS", "1536"))
        
        # FAISS
        self.faiss_index_path = os.getenv("FAISS_INDEX_PATH", "./faiss")
        self.embedding_dimension = int(os.getenv("EMBEDDING_DIMENSION", "1536"))
        
        # Frontend
        self.next_public_api_url = os.getenv("NEXT_PUBLIC_API_URL", "http://localhost:8000")
        self.next_public_ws_url = os.getenv("NEXT_PUBLIC_WS_URL", "ws://localhost:8000")
    
    @property
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.environment.lower() == "production"
    
    @property
    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.environment.lower() == "development"
    
    def get_email_config(self) -> Optional[EmailConfig]:
        """Get email configuration if SMTP credentials are provided."""
        if not self.smtp_username or not self.smtp_password:
            return None
        
        return EmailConfig(
            smtp_host=self.smtp_host,
            smtp_port=self.smtp_port,
            smtp_username=self.smtp_username,
            smtp_password=self.smtp_password,
            use_tls=self.smtp_use_tls,
            from_email=None,  # Will default to smtp_username in EmailService
            from_name=self.smtp_from_name
        )
    
    def get_auth_config(self) -> AuthConfig:
        """Get authentication configuration."""
        return AuthConfig(
            verification_code_expiry_minutes=self.auth_verification_code_expiry_minutes,
            password_salt_rounds=self.auth_password_salt_rounds,
            log_level=self.auth_log_level,
            log_file=self.auth_log_file,
            max_login_attempts=self.auth_max_login_attempts,
            lockout_duration_minutes=self.auth_lockout_duration_minutes
        )
    
    def get_security_config(self) -> Optional[SecurityConfig]:
        """Get security configuration if all required keys are provided."""
        if not all([self.jwt_secret_key, self.csrf_secret_key, self.session_secret_key]):
            return None
        
        return SecurityConfig(
            bcrypt_rounds=self.bcrypt_rounds,
            jwt_secret_key=self.jwt_secret_key,
            csrf_secret_key=self.csrf_secret_key,
            session_secret_key=self.session_secret_key
        )
    
    def get_database_config(self) -> DatabaseConfig:
        """Get database configuration."""
        return DatabaseConfig(url=self.database_url)
    
    def get_cors_origins(self) -> List[str]:
        """Get CORS allowed origins as a list."""
        origins = {origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()}
        # Ensure standard localhost dev origins are present
        if self.is_development:
            origins.add("http://localhost:3000")
            origins.add("http://127.0.0.1:3000")
        # IMPORTANT: Do not include '*' when using allow_credentials=True, or browsers will drop cookies
        origins.discard("*")
        return list(origins)


# Global settings instance
settings = AppSettings()


def get_settings() -> AppSettings:
    """Get the global settings instance."""
    return settings


def validate_required_config() -> List[str]:
    """
    Validate that all required configuration is present.
    
    Returns:
        List of missing configuration items
    """
    missing = []
    
    # Check email configuration
    if not settings.smtp_username:
        missing.append("SMTP_USERNAME")
    if not settings.smtp_password:
        missing.append("SMTP_PASSWORD")
    
    # Check security configuration
    if not settings.jwt_secret_key:
        missing.append("JWT_SECRET_KEY")
    if not settings.csrf_secret_key:
        missing.append("CSRF_SECRET_KEY")
    if not settings.session_secret_key:
        missing.append("SESSION_SECRET_KEY")
    
    return missing


def load_environment_config(env_file: Optional[str] = None) -> AppSettings:
    """
    Load configuration from a specific environment file.
    
    Args:
        env_file: Path to environment file (defaults to .env)
        
    Returns:
        AppSettings instance with loaded configuration
    """
    if env_file:
        # Load environment variables from specific file
        try:
            from dotenv import load_dotenv
            load_dotenv(env_file, override=True)
        except ImportError:
            pass  # dotenv not available, use existing environment
    
    return AppSettings()