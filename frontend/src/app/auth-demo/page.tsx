'use client'

import AuthenticationFlow from '@/components/AuthenticationFlow'

export default function AuthDemo() {
  const handleAuthenticationComplete = () => {
    console.log('Authentication completed!')
    // In a real app, this would redirect to the main application
  }

  return (
    <AuthenticationFlow onAuthenticationComplete={handleAuthenticationComplete} />
  )
}