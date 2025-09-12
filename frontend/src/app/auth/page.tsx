'use client'

import PublicRoute from '@/components/PublicRoute'
import AuthenticationFlow from '@/components/AuthenticationFlow'

export default function AuthPage() {
  return (
    <PublicRoute>
      <AuthenticationFlow />
    </PublicRoute>
  )
}