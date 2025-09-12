'use client'

import { useEffect, ReactNode } from 'react'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'

interface PublicRouteProps {
  children: ReactNode
  redirectTo?: string
  fallback?: ReactNode
}

/**
 * PublicRoute component for authentication pages
 * Redirects authenticated users to the main app
 */
export default function PublicRoute({ 
  children, 
  redirectTo = '/',
  fallback = <LoadingSpinner />
}: PublicRouteProps) {
  const { authState } = useAuth()
  const router = useRouter()

  useEffect(() => {
    // If not loading and authenticated, redirect to main app
    if (!authState.isLoading && authState.isAuthenticated) {
      router.push(redirectTo)
    }
  }, [authState.isLoading, authState.isAuthenticated, router, redirectTo])

  // Show auth content while loading or if not authenticated
  // Keeping children mounted avoids losing local UI state (e.g., form errors)
  if (!authState.isAuthenticated || authState.isLoading) {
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