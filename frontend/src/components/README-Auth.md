# Authentication Components

This directory contains the frontend authentication components for the user authentication system.

## Components

### LoginScreen
- **File**: `LoginScreen.tsx`
- **Purpose**: Handles user login with email, password, and optional tenant ID
- **Features**:
  - Real-time form validation
  - Email format validation
  - Required field validation
  - "Chat & Shop" branding with chatbot mascot
  - Responsive design with gradient background
  - Navigation to signup screen

### SignupScreen
- **File**: `SignupScreen.tsx`
- **Purpose**: Handles user registration with email verification
- **Features**:
  - Email, password, confirm password, and optional tenant ID fields
  - Real-time validation for email format and password matching
  - Password strength validation (8+ characters)
  - Visual feedback for validation states
  - Navigation to login screen

### EmailVerificationScreen
- **File**: `EmailVerificationScreen.tsx`
- **Purpose**: Handles email verification with 6-digit code
- **Features**:
  - 6-digit code input with auto-focus navigation
  - Paste support for verification codes
  - 15-minute countdown timer
  - Resend verification code functionality
  - Auto-submit when all digits are entered

### AuthenticationFlow
- **File**: `AuthenticationFlow.tsx`
- **Purpose**: Orchestrates the complete authentication flow
- **Features**:
  - State management for login → signup → verification flow
  - Navigation between different authentication screens
  - Handles authentication completion callback

## Usage

```tsx
import AuthenticationFlow from '@/components/AuthenticationFlow'

function App() {
  const handleAuthComplete = () => {
    // Redirect to main application
    window.location.href = '/'
  }

  return (
    <AuthenticationFlow onAuthenticationComplete={handleAuthComplete} />
  )
}
```

## API Integration

The components expect the following API endpoints:

- `POST /api/auth/login` - User login
- `POST /api/auth/register` - User registration  
- `POST /api/auth/verify-email` - Email verification
- `POST /api/auth/resend-verification` - Resend verification code

## Design

The components follow the provided design specifications:
- Gradient background (blue to purple)
- White card layout with rounded corners and shadows
- "Chat & Shop" branding with chatbot mascot
- Form fields with icons (user, lock, building, mail)
- Pink border for tenant ID field
- Responsive design for different screen sizes

## Testing

Test files are located in `__tests__/` directory:
- `LoginScreen.test.tsx`
- `SignupScreen.test.tsx` 
- `EmailVerificationScreen.test.tsx`

## Demo

A demo page is available at `/auth-demo` to test the authentication flow.