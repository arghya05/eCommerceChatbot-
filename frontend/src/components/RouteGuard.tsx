'use client'

import { useEffect, ReactNode } from 'react'
import { useRouter, usePathname } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'
import { useSessionManagement } from '@/hooks/useSessionManagement'

interface RouteGuardProps {
  children: ReactNode
}

/**
 * Route guard component that validates authentication on route changes
 * and handles session expiration with proper user feedback
 */
export function RouteGuard({ children }: RouteGuardProps) {
  const { authState, validateSession } = useAuth()
  const router = useRouter()
  const pathname = usePathname()
  
  // Set up session management with activity-based validation
  useSessionManagement({
    checkInterval: 5 * 60 * 1000, // Check every 5 minutes
    validateOnActivity: true,
    activityDebounce: 30 * 1000, // Debounce activity checks to 30 seconds
  })

  // List of public routes that don't require authentication
  const publicRoutes = [
    '/auth',
    '/auth/login',
    '/auth/signup', 
    '/auth/verify-email',
    '/auth',
    '/',
  ]

  // Check if current route is public
  const isPublicRoute = publicRoutes.some(route => 
    pathname === route || pathname.startsWith(route + '/')
  )

  useEffect(() => {
    const handleRouteChange = async () => {
      // Skip validation for public routes
      if (isPublicRoute) {
        return
      }

      // If user is not authenticated, redirect to login
      if (!authState.isAuthenticated && !authState.isLoading) {
        const redirectUrl = encodeURIComponent(pathname)
        router.push(`/auth?redirect=${redirectUrl}`)
        return
      }

      // If user is authenticated, validate session
      if (authState.isAuthenticated) {
        const isValid = await validateSession()
        
        if (!isValid) {
          // Session is invalid, user will be redirected by handleSessionExpiration
          return
        }
      }
    }

    handleRouteChange()
  }, [pathname, authState.isAuthenticated, authState.isLoading, isPublicRoute, router, validateSession])

  // Show loading state while checking authentication
  if (authState.isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-blue-50 to-indigo-100">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-600 mx-auto mb-4"></div>
          <p className="text-gray-600">Loading...</p>
        </div>
      </div>
    )
  }

  // For protected routes, ensure user is authenticated
  if (!isPublicRoute && !authState.isAuthenticated) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-blue-50 to-indigo-100">
        <div className="text-center">
          <p className="text-gray-600">Redirecting to login...</p>
        </div>
      </div>
    )
  }

  return <>{children}</>
}

/**
 * Hook to check if user should have access to current route
 */
export function useRouteAccess() {
  const { authState } = useAuth()
  const pathname = usePathname()

  const publicRoutes = [
    '/auth',
    '/auth/login',
    '/auth/signup', 
    '/auth/verify-email',
    '/auth',
    '/',
  ]

  const isPublicRoute = publicRoutes.some(route => 
    pathname === route || pathname.startsWith(route + '/')
  )

  const hasAccess = isPublicRoute || authState.isAuthenticated
  const needsAuth = !isPublicRoute && !authState.isAuthenticated

  return {
    hasAccess,
    needsAuth,
    isPublicRoute,
    isAuthenticated: authState.isAuthenticated,
    isLoading: authState.isLoading,
  }
}