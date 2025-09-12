'use client'

import { useState } from 'react'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'
import LoginScreen from './LoginScreen'
import SignupScreen from './SignupScreen'
import EmailVerificationScreen from './EmailVerificationScreen'

type AuthFlowState = 'login' | 'signup' | 'verification'

interface AuthData {
  userId?: string
  email?: string
}

interface AuthenticationFlowProps {
  onAuthenticationComplete?: () => void
}

export default function AuthenticationFlow({ onAuthenticationComplete }: AuthenticationFlowProps) {
  const [authFlowState, setAuthFlowState] = useState<AuthFlowState>('login')
  const [authData, setAuthData] = useState<AuthData>({})
  const { login, signup, verifyEmail } = useAuth()
  const router = useRouter()

  const handleLoginSuccess = async (credentials: { email: string; password: string; tenantId?: string }) => {
    try {
      await login(credentials)
      // Navigation will be handled by the auth context and protected routes
      if (onAuthenticationComplete) {
        onAuthenticationComplete()
      } else {
        router.push('/')
      }
    } catch (error) {
      // Error handling is done in the LoginScreen component
      throw error
    }
  }

  const handleSignupSuccess = async (signupData: { email: string; password: string; confirmPassword: string; tenantId?: string }) => {
    try {
      const userId = await signup(signupData)
      setAuthData({ userId, email: signupData.email })
      setAuthFlowState('verification')
    } catch (error) {
      // Error handling is done in the SignupScreen component
      throw error
    }
  }

  const handleVerificationSuccess = async (verificationData: { userId: string; verificationCode: string }) => {
    try {
      await verifyEmail(verificationData)
      setAuthFlowState('login')
      // Show success message or auto-login could be implemented here
    } catch (error) {
      // Error handling is done in the EmailVerificationScreen component
      throw error
    }
  }

  const navigateToSignup = () => {
    setAuthFlowState('signup')
  }

  const navigateToLogin = () => {
    setAuthFlowState('login')
  }

  const navigateBackFromVerification = () => {
    setAuthFlowState('signup')
  }

  switch (authFlowState) {
    case 'login':
      return (
        <LoginScreen
          onLoginSuccess={handleLoginSuccess}
          onNavigateToSignup={navigateToSignup}
        />
      )
    
    case 'signup':
      return (
        <SignupScreen
          onSignupSuccess={handleSignupSuccess}
          onNavigateToLogin={navigateToLogin}
        />
      )
    
    case 'verification':
      return (
        <EmailVerificationScreen
          userId={authData.userId!}
          email={authData.email!}
          onVerificationSuccess={handleVerificationSuccess}
          onNavigateBack={navigateBackFromVerification}
        />
      )
    
    default:
      return null
  }
}