# Design Document

## Overview

This design implements a comprehensive user authentication system for the chatbot application, extending the existing authentication infrastructure to support user registration, login, email verification, and secure session management. The system will integrate with the current FastAPI backend and Next.js frontend while maintaining security best practices and OWASP compliance.

## Architecture

### High-Level Architecture

```mermaid
graph TB
    subgraph "Frontend (Next.js)"
        A[Login Screen] --> B[Signup Screen]
        B --> C[Email Verification Screen]
        C --> D[Chat Interface]
        A --> D
    end
    
    subgraph "Backend (FastAPI)"
        E[Auth Router] --> F[Auth Service]
        F --> G[Email Service]
        F --> H[Password Service]
        F --> I[Session Manager]
        I --> J[Database]
        G --> K[SMTP Service]
    end
    
    subgraph "Database (SQLite)"
        J --> L[Users Table]
        J --> M[Sessions Table]
        J --> N[Email Verifications Table]
    end
    
    subgraph "External Services"
        K --> O[Gmail SMTP]
    end
    
    A --> E
    B --> E
    C --> E
```

### Component Interaction Flow

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant A as Auth Router
    participant AS as Auth Service
    participant ES as Email Service
    participant DB as Database
    participant SMTP as Gmail SMTP
    
    Note over U,SMTP: Registration Flow
    U->>F: Fill signup form
    F->>A: POST /auth/register
    A->>AS: validate_and_create_user()
    AS->>DB: Check email exists
    AS->>DB: Create user (unverified)
    AS->>ES: send_verification_email()
    ES->>SMTP: Send 6-digit code
    AS->>DB: Store verification code
    A->>F: Registration success
    F->>U: Show verification screen
    
    Note over U,SMTP: Email Verification Flow
    U->>F: Enter verification code
    F->>A: POST /auth/verify-email
    A->>AS: verify_email_code()
    AS->>DB: Validate code & expiry
    AS->>DB: Mark user as verified
    A->>F: Verification success
    F->>U: Redirect to login
    
    Note over U,SMTP: Login Flow
    U->>F: Fill login form
    F->>A: POST /auth/login
    A->>AS: authenticate_user()
    AS->>DB: Validate credentials
    AS->>AS: Create session
    A->>F: Login success + session cookie
    F->>U: Redirect to chat
```

## Components and Interfaces

### 1. Database Schema Extensions

#### Users Table Enhancement
```sql
CREATE TABLE users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    tenant_id TEXT NOT NULL DEFAULT 'default',
    is_verified BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

#### Email Verifications Table
```sql
CREATE TABLE email_verifications (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    verification_code TEXT NOT NULL,
    expires_at TIMESTAMP NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
```

### 2. Backend Services

#### Auth Service Interface
```python
class AuthService:
    async def register_user(self, email: str, password: str, tenant_id: str = "default") -> UserRegistrationResult
    async def verify_email(self, user_id: str, code: str) -> bool
    async def authenticate_user(self, email: str, password: str, tenant_id: str = "default") -> Optional[AuthContext]
    async def resend_verification_code(self, email: str) -> bool
    async def validate_password_strength(self, password: str) -> PasswordValidationResult
```

#### Email Service Interface
```python
class EmailService:
    async def send_verification_email(self, email: str, code: str) -> bool
    async def configure_smtp(self, host: str, port: int, username: str, password: str) -> None
```

#### Password Service Interface
```python
class PasswordService:
    def hash_password(self, password: str) -> str
    def verify_password(self, password: str, hash: str) -> bool
    def validate_strength(self, password: str) -> PasswordValidationResult
```

### 3. API Endpoints

#### Authentication Router
```python
# POST /auth/register
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    confirm_password: str
    tenant_id: Optional[str] = "default"

# POST /auth/verify-email  
class VerifyEmailRequest(BaseModel):
    user_id: str
    verification_code: str

# POST /auth/login
class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    tenant_id: Optional[str] = "default"

# POST /auth/resend-verification
class ResendVerificationRequest(BaseModel):
    email: EmailStr
```

### 4. Frontend Components

#### Component Structure
```typescript
// Login Screen Component
interface LoginScreenProps {
  onLoginSuccess: (sessionData: SessionData) => void;
  onNavigateToSignup: () => void;
}

// Signup Screen Component  
interface SignupScreenProps {
  onSignupSuccess: (userId: string) => void;
  onNavigateToLogin: () => void;
}

// Email Verification Component
interface EmailVerificationProps {
  userId: string;
  email: string;
  onVerificationSuccess: () => void;
}
```

#### Form Validation Schema
```typescript
const loginSchema = z.object({
  email: z.string().email("Invalid email format"),
  password: z.string().min(1, "Password is required"),
  tenantId: z.string().optional()
});

const signupSchema = z.object({
  email: z.string().email("Invalid email format"),
  password: z.string().min(8, "Password must be at least 8 characters"),
  confirmPassword: z.string(),
  tenantId: z.string().optional()
}).refine(data => data.password === data.confirmPassword, {
  message: "Passwords don't match",
  path: ["confirmPassword"]
});
```

## Data Models

### Enhanced User Model
```python
class User(BaseModel):
    id: str
    email: EmailStr
    password_hash: str
    tenant_id: str = "default"
    is_verified: bool = False
    created_at: datetime
    updated_at: datetime
```

### Email Verification Model
```python
class EmailVerification(BaseModel):
    id: str
    user_id: str
    verification_code: str
    expires_at: datetime
    created_at: datetime
```

### Authentication Response Models
```python
class UserRegistrationResult(BaseModel):
    success: bool
    user_id: Optional[str]
    message: str
    requires_verification: bool = True

class LoginResult(BaseModel):
    success: bool
    auth_context: Optional[AuthContext]
    message: str
    session_id: Optional[str]
```

## Error Handling

### Error Categories and Responses

#### Validation Errors
- Invalid email format
- Password strength requirements not met
- Password confirmation mismatch
- Missing required fields

#### Authentication Errors
- Invalid credentials
- Account not verified
- Account locked/disabled
- Session expired

#### System Errors
- Database connection failures
- Email service unavailable
- SMTP configuration errors

### Error Response Format
```python
class AuthError(BaseModel):
    error_code: str
    message: str
    details: Optional[Dict[str, Any]]
    field_errors: Optional[Dict[str, List[str]]]
```

### Logging Strategy
```python
# Separate auth log file: logs/auth.log
class AuthLogger:
    def log_registration_attempt(self, email: str, tenant_id: str, success: bool, error: str = None)
    def log_login_attempt(self, email: str, tenant_id: str, success: bool, error: str = None)
    def log_verification_attempt(self, user_id: str, success: bool, error: str = None)
    def log_password_reset_attempt(self, email: str, success: bool, error: str = None)
```

## Testing Strategy

### Unit Tests
- Password hashing and verification
- Email validation and formatting
- Session creation and validation
- Database operations

### Integration Tests
- Complete registration flow
- Email verification process
- Login and session management
- Error handling scenarios

### End-to-End Tests
- User registration through UI
- Email verification workflow
- Login and redirect to chat
- Form validation and error display

### Security Tests
- SQL injection prevention
- Password strength enforcement
- Session hijacking protection
- CSRF token validation

## Security Considerations

### Password Security
- Bcrypt hashing with salt rounds ≥ 12
- Password strength requirements (8+ chars, mixed case, numbers)
- No password storage in logs or error messages

### Session Security
- Secure HTTP-only cookies
- CSRF protection for state-changing operations
- Session timeout and idle timeout
- Secure session ID generation

### Email Security
- Rate limiting for verification emails
- Verification code expiration (15 minutes)
- Secure SMTP configuration with TLS

### Input Validation
- Server-side validation for all inputs
- SQL injection prevention with parameterized queries
- XSS prevention with proper escaping
- Email format validation

## Performance Considerations

### Database Optimization
- Indexes on frequently queried fields (email, tenant_id)
- Connection pooling for concurrent requests
- Prepared statements for repeated queries

### Caching Strategy
- Session data caching in memory
- Rate limiting cache for failed attempts
- Email verification code caching

### Email Service
- Asynchronous email sending
- Retry mechanism for failed sends
- Connection pooling for SMTP

## Deployment Configuration

### Environment Variables
```bash
# Database
DATABASE_URL=sqlite:///data/chatbot.db

# Email Configuration
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-email@gmail.com
SMTP_PASSWORD=your-app-password
SMTP_USE_TLS=true

# Security
SESSION_SECRET_KEY=your-secret-key
PASSWORD_SALT_ROUNDS=12
VERIFICATION_CODE_EXPIRY_MINUTES=15

# Logging
AUTH_LOG_LEVEL=INFO
AUTH_LOG_FILE=logs/auth.log
```

### Frontend Environment
```bash
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
NEXT_PUBLIC_ENABLE_AUTH=true
```