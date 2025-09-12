'use client'

import React, { useState } from 'react'
import { User, Lock, Building } from 'lucide-react'
import { SessionExpirationNotification } from '@/components/SessionExpirationNotification'
import { AuthApiError } from '@/services/auth'
import { useAuth } from '@/contexts/AuthContext'

interface LoginScreenProps {
  onLoginSuccess: (credentials: { email: string; password: string; tenantId?: string }) => Promise<void>
  onNavigateToSignup: () => void
}

interface LoginFormData {
  email: string
  password: string
  tenantId: string
}

interface FormErrors {
  email?: string
  password?: string
  tenantId?: string
  general?: string
}

export default function LoginScreen({ onLoginSuccess, onNavigateToSignup }: LoginScreenProps) {
  const [formData, setFormData] = useState<LoginFormData>({
    email: '',
    password: '',
    tenantId: ''
  })
  
  const [errors, setErrors] = useState<FormErrors>({})
  const [isLoading, setIsLoading] = useState(false)
  const { authState } = useAuth()

  // Merge local general error with global auth error so banner reliably shows
  const generalError = errors.general || (authState.error ?? undefined)

  // Optional debug: Log errors state changes in development only
  React.useEffect(() => {
    if (process.env.NODE_ENV !== 'production') {
      console.log('Errors state changed:', errors)
    }
  }, [errors])

  const validateEmail = (email: string): string | undefined => {
    if (!email.trim()) return 'Email is required'
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
    if (!emailRegex.test(email.trim())) return 'Please enter a valid email address'
    return undefined
  }

  const validatePassword = (password: string): string | undefined => {
    if (!password) return 'Password is required'
    if (password.length < 1) return 'Password cannot be empty'
    return undefined
  }

  const validateTenantId = (tenantId: string): string | undefined => {
    // Tenant ID is optional, but if provided, should be valid
    if (tenantId && tenantId.trim().length > 0) {
      if (tenantId.trim().length < 2) return 'Tenant ID must be at least 2 characters'
      if (!/^[a-zA-Z0-9_-]+$/.test(tenantId.trim())) return 'Tenant ID can only contain letters, numbers, hyphens, and underscores'
    }
    return undefined
  }

  const validateForm = (): FormErrors => {
    const newErrors: FormErrors = {}
    
    const emailError = validateEmail(formData.email)
    if (emailError) newErrors.email = emailError
    
    const passwordError = validatePassword(formData.password)
    if (passwordError) newErrors.password = passwordError
    
    const tenantIdError = validateTenantId(formData.tenantId)
    if (tenantIdError) newErrors.tenantId = tenantIdError
    
    return newErrors
  }

  const handleInputChange = (field: keyof LoginFormData, value: string) => {
    setFormData(prev => ({ ...prev, [field]: value }))
    
    // Real-time validation
    const newErrors = { ...errors }
    
    if (field === 'email') {
      const emailError = validateEmail(value)
      if (emailError) {
        newErrors.email = emailError
      } else {
        delete newErrors.email
      }
    }
    
    if (field === 'password') {
      const passwordError = validatePassword(value)
      if (passwordError) {
        newErrors.password = passwordError
      } else {
        delete newErrors.password
      }
    }
    
    if (field === 'tenantId') {
      const tenantIdError = validateTenantId(value)
      if (tenantIdError) {
        newErrors.tenantId = tenantIdError
      } else {
        delete newErrors.tenantId
      }
    }
    
    setErrors(newErrors)
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    
    const validationErrors = validateForm()
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors)
      return
    }
    
    setIsLoading(true)
    setErrors({})
    
    try {
      await onLoginSuccess({
        email: formData.email,
        password: formData.password,
        tenantId: formData.tenantId || 'default'
      })
    } catch (error) {
      if (process.env.NODE_ENV !== 'production') {
        console.error('Login error:', error)
        console.log('Error type:', typeof error, (error as any)?.constructor?.name)
      }

      if (error instanceof AuthApiError) {
        if (process.env.NODE_ENV !== 'production') {
          console.log('AuthApiError details:', {
            errorCode: error.errorCode,
            userMessage: error.userMessage,
            message: error.message,
            getUserMessage: error.getUserMessage(),
          })
        }

        const fieldErrors = error.getFieldErrors()
        if (process.env.NODE_ENV !== 'production') {
          console.log('Field errors:', fieldErrors)
        }

        if (Object.keys(fieldErrors).length > 0) {
          setErrors(fieldErrors)
        } else {
          const userMessage = error.getUserMessage()
          setErrors({ general: userMessage })
        }
      } else {
        setErrors({ general: 'Network error. Please try again.' })
      }
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 via-white to-purple-50 flex items-center justify-center p-4 sm:p-6 lg:p-8">
      <SessionExpirationNotification />
      <div className="w-full max-w-md mx-auto">
        {/* Branding Header */}
        <div className="text-center mb-6 sm:mb-8">
          <div className="flex items-center justify-center mb-4">
            <div className="w-24 h-24 sm:w-32 sm:h-32 rounded-full overflow-hidden shadow-lg">
              <img 
                src="/bot_1-Shopping-preview.jpg" 
                alt="Chat & Shop Bot" 
                className="w-full h-full object-cover"
              />
            </div>
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold text-gray-800 mb-2">Chat & Shop</h1>
          <p className="text-sm sm:text-base text-gray-600">Your AI Shopping Assistant</p>
        </div>

        {/* Login Card */}
        <div className="bg-white rounded-2xl shadow-xl p-6 sm:p-8 border border-gray-100">
          <h2 className="text-xl sm:text-2xl font-semibold text-gray-800 mb-4 sm:mb-6 text-center">Welcome Back</h2>
          
          {generalError && (
            <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
              {generalError}
            </div>
          )}
          
          <form onSubmit={handleSubmit} className="space-y-4 sm:space-y-5">
            {/* Email Field */}
            <div>
              <label htmlFor="email" className="block text-sm font-medium text-gray-700 mb-2">
                Email Address
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                  <User className="h-5 w-5 text-gray-400" />
                </div>
                <input
                  id="email"
                  type="email"
                  value={formData.email}
                  onChange={(e) => handleInputChange('email', e.target.value)}
                  className={`w-full pl-10 pr-4 py-2.5 sm:py-3 border rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors text-sm sm:text-base text-gray-900 placeholder-gray-500 ${
                    errors.email ? 'border-red-300 bg-red-50' : 'border-gray-300 bg-white'
                  }`}
                  placeholder="Enter your email"
                />
              </div>
              {errors.email && (
                <p className="mt-1 text-sm text-red-600">{errors.email}</p>
              )}
            </div>

            {/* Password Field */}
            <div>
              <label htmlFor="password" className="block text-sm font-medium text-gray-700 mb-2">
                Password
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                  <Lock className="h-5 w-5 text-gray-400" />
                </div>
                <input
                  id="password"
                  type="password"
                  value={formData.password}
                  onChange={(e) => handleInputChange('password', e.target.value)}
                  className={`w-full pl-10 pr-4 py-2.5 sm:py-3 border rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors text-sm sm:text-base text-gray-900 placeholder-gray-500 ${
                    errors.password ? 'border-red-300 bg-red-50' : 'border-gray-300 bg-white'
                  }`}
                  placeholder="Enter your password"
                />
              </div>
              {errors.password && (
                <p className="mt-1 text-sm text-red-600">{errors.password}</p>
              )}
            </div>

            {/* Tenant ID Field */}
            <div>
              <label htmlFor="tenantId" className="block text-sm font-medium text-gray-700 mb-2">
                Tenant ID <span className="text-gray-400 text-xs">(Optional)</span>
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                  <Building className="h-5 w-5 text-gray-400" />
                </div>
                <input
                  id="tenantId"
                  type="text"
                  value={formData.tenantId}
                  onChange={(e) => handleInputChange('tenantId', e.target.value)}
                  className={`w-full pl-10 pr-4 py-2.5 sm:py-3 border rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors text-sm sm:text-base text-gray-900 placeholder-gray-500 ${
                    errors.tenantId
                      ? 'border-red-300 bg-red-50'
                      : 'border-gray-300 bg-white'
                  }`}
                  placeholder="Enter tenant ID (optional)"
                />
              </div>
              {errors.tenantId && (
                <p className="mt-1 text-sm text-red-600">{errors.tenantId}</p>
              )}
            </div>

            {/* Submit Button */}
            <button
              type="submit"
              disabled={isLoading || Object.keys(errors).filter(key => key !== 'general').length > 0 || !formData.email.trim() || !formData.password}
              className="w-full bg-gradient-to-r from-blue-500 to-purple-600 text-white py-2.5 sm:py-3 px-4 rounded-lg font-semibold text-sm sm:text-base hover:from-blue-600 hover:to-purple-700 focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isLoading ? 'Logging in...' : 'LOG IN'}
            </button>
          </form>

          {/* Footer Links */}
          <div className="mt-4 sm:mt-6 text-center space-y-2">
            <button
              type="button"
              className="text-gray-500 hover:text-gray-700 text-xs sm:text-sm transition-colors"
            >
              Forgot Password?
            </button>
            <div className="text-gray-600 text-xs sm:text-sm">
              Don't have an account?{' '}
              <button
                type="button"
                onClick={onNavigateToSignup}
                className="text-blue-600 hover:text-blue-700 font-medium transition-colors"
              >
                Sign Up
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}