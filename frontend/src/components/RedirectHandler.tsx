'use client'

import { useEffect } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'

/**
 * Component to handle redirects after successful authentication
 */
export function RedirectHandler() {
  const { authState } = useAuth()
  const router = useRouter()
  const searchParams = useSearchParams()

  useEffect(() => {
    // Only redirect if user is authenticated and not loading
    if (authState.isAuthenticated && !authState.isLoading) {
      const redirectUrl = searchParams.get('redirect')
      
      if (redirectUrl) {
        // Validate redirect URL to prevent open redirect attacks
        const isValidRedirect = isValidRedirectUrl(redirectUrl)
        
        if (isValidRedirect) {
          router.push(decodeURIComponent(redirectUrl))
        } else {
          // Invalid redirect, go to default authenticated page
          router.push('/')
        }
      } else {
        // No redirect specified, go to default authenticated page
        router.push('/')
      }
    }
  }, [authState.isAuthenticated, authState.isLoading, router, searchParams])

  return null // This component doesn't render anything
}

/**
 * Validate redirect URL to prevent open redirect attacks
 */
function isValidRedirectUrl(url: string): boolean {
  try {
    // Decode the URL first
    const decodedUrl = decodeURIComponent(url)
    
    // Check if it's a relative URL (starts with /)
    if (decodedUrl.startsWith('/')) {
      // Ensure it doesn't contain protocol or domain
      if (!decodedUrl.includes('://') && !decodedUrl.startsWith('//')) {
        return true
      }
    }
    
    // For absolute URLs, check if it's from the same origin
    const urlObj = new URL(decodedUrl, window.location.origin)
    return urlObj.origin === window.location.origin
  } catch {
    // Invalid URL format
    return false
  }
}

/**
 * Hook to get redirect URL from search params
 */
export function useRedirectUrl(): string | null {
  const searchParams = useSearchParams()
  const redirectUrl = searchParams.get('redirect')
  
  if (redirectUrl && isValidRedirectUrl(redirectUrl)) {
    return decodeURIComponent(redirectUrl)
  }
  
  return null
}

/**
 * Hook to create login URL with redirect parameter
 */
export function useLoginUrl(currentPath?: string): string {
  const pathname = currentPath || (typeof window !== 'undefined' ? window.location.pathname : '/')
  
  // Don't redirect to auth pages
  const authPages = ['/auth/login', '/auth/signup', '/auth/verify-email', '/auth']
  const shouldRedirect = !authPages.some(page => pathname.startsWith(page)) && pathname !== '/'
  
  if (shouldRedirect) {
    const redirectParam = encodeURIComponent(pathname)
    return `/auth?redirect=${redirectParam}`
  }
  
  return '/auth'
}