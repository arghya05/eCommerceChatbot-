'use client'

import { useEffect, ReactNode } from 'react'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'

interface ProtectedRouteProps {
  children: ReactNode
  fallback?: ReactNode
  redirectTo?: string
}

/**
 * ProtectedRoute component that ensures only authenticated users can access certain pages
 * Redirects unauthenticated users to the login page
 */
export default function ProtectedRoute({ 
  children, 
  fallback = <LoadingSpinner />, 
  redirectTo = '/auth' 
}: ProtectedRouteProps) {
  const { authState } = useAuth()
  const router = useRouter()

  useEffect(() => {
    // If not loading and not authenticated, redirect to auth page
    if (!authState.isLoading && !authState.isAuthenticated) {
      router.push(redirectTo)
    }
  }, [authState.isLoading, authState.isAuthenticated, router, redirectTo])

  // Show loading while checking authentication
  if (authState.isLoading) {
    return <>{fallback}</>
  }

  // Show content only if authenticated
  if (authState.isAuthenticated) {
    return <>{children}</>
  }

  // Return null while redirecting
  return null
}

/**
 * Simple loading spinner component
 */
function LoadingSpinner() {
  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 via-white to-purple-50 flex items-center justify-center">
      <div className="text-center">
        <div className="w-16 h-16 bg-gradient-to-br from-blue-500 to-purple-600 rounded-full flex items-center justify-center mb-4 mx-auto animate-pulse">
          <div className="text-white text-2xl font-bold">🤖</div>
        </div>
        <h2 className="text-xl font-semibold text-gray-800 mb-2">Chat & Shop</h2>
        <p className="text-gray-600">Loading...</p>
      </div>
    </div>
  )
}