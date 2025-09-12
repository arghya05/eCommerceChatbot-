// Authentication-related type definitions

export interface User {
  id: string
  email: string
  tenant_id: string
  is_verified: boolean
  created_at: string
  updated_at: string
}

export interface AuthState {
  isAuthenticated: boolean
  isLoading: boolean
  user: User | null
  sessionId: string | null
  error: string | null
}

export interface LoginCredentials {
  email: string
  password: string
  tenantId?: string
}

export interface SignupData {
  email: string
  password: string
  confirmPassword: string
  tenantId?: string
}

export interface EmailVerificationData {
  userId: string
  verificationCode: string
}

export interface AuthContextType {
  authState: AuthState
  login: (credentials: LoginCredentials) => Promise<void>
  signup: (data: SignupData) => Promise<string> // Returns userId for verification
  verifyEmail: (data: EmailVerificationData) => Promise<void>
  resendVerification: (email: string) => Promise<void>
  logout: () => Promise<void>
  checkAuthStatus: () => Promise<void>
  validateSession: () => Promise<boolean>
}

export type AuthAction = 
  | { type: 'AUTH_START' }
  | { type: 'AUTH_SUCCESS'; payload: { user: User; sessionId: string } }
  | { type: 'AUTH_FAILURE'; payload: { error: string } }
  | { type: 'AUTH_LOGOUT' }
  | { type: 'AUTH_CLEAR_ERROR' }
  | { type: 'AUTH_SET_LOADING'; payload: { isLoading: boolean } }

// Form validation types
export interface ValidationResult {
  isValid: boolean
  errors: Record<string, string>
}

export interface FormField {
  value: string
  error?: string
  touched: boolean
}

export interface LoginForm {
  email: FormField
  password: FormField
  tenantId: FormField
}

export interface SignupForm {
  email: FormField
  password: FormField
  confirmPassword: FormField
  tenantId: FormField
}

export interface VerificationForm {
  verificationCode: FormField
}