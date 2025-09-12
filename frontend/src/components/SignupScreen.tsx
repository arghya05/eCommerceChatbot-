'use client'

import { useState } from 'react'
import { Lock, Building, Mail } from 'lucide-react'
import { AuthApiError } from '@/services/auth'

interface SignupScreenProps {
  onSignupSuccess: (signupData: { email: string; password: string; confirmPassword: string; tenantId?: string }) => Promise<void>
  onNavigateToLogin: () => void
}

interface SignupFormData {
  email: string
  password: string
  confirmPassword: string
  tenantId: string
}

interface FormErrors {
  email?: string
  password?: string
  confirmPassword?: string
  tenantId?: string
  general?: string
}

export default function SignupScreen({ onSignupSuccess, onNavigateToLogin }: SignupScreenProps) {
  const [formData, setFormData] = useState<SignupFormData>({
    email: '',
    password: '',
    confirmPassword: '',
    tenantId: ''
  })
  
  const [errors, setErrors] = useState<FormErrors>({})
  const [isLoading, setIsLoading] = useState(false)

  const validateEmail = (email: string): string | undefined => {
    if (!email.trim()) return 'Email is required'
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
    if (!emailRegex.test(email.trim())) return 'Please enter a valid email address'
    return undefined
  }

  const validatePassword = (password: string): string | undefined => {
    if (!password) return 'Password is required'
    if (password.length < 8) return 'Password must be at least 8 characters'
    
    // Enhanced password strength validation
    const hasUpperCase = /[A-Z]/.test(password)
    const hasLowerCase = /[a-z]/.test(password)
    const hasNumbers = /\d/.test(password)
    const hasSpecialChar = /[!@#$%^&*(),.?":{}|<>]/.test(password)
    
    if (!hasUpperCase || !hasLowerCase) {
      return 'Password must contain both uppercase and lowercase letters'
    }
    if (!hasNumbers) {
      return 'Password must contain at least one number'
    }
    if (!hasSpecialChar) {
      return 'Password must contain at least one special character'
    }
    
    return undefined
  }

  const validateConfirmPassword = (confirmPassword: string, password: string): string | undefined => {
    if (!confirmPassword) return 'Please confirm your password'
    if (confirmPassword !== password) return 'Passwords don\'t match'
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

  const getPasswordStrengthIndicator = (password: string) => {
    if (!password) return { strength: 0, label: '', color: '' }
    
    let strength = 0
    const checks = [
      password.length >= 8,
      /[A-Z]/.test(password),
      /[a-z]/.test(password),
      /\d/.test(password),
      /[!@#$%^&*(),.?":{}|<>]/.test(password)
    ]
    
    strength = checks.filter(Boolean).length
    
    if (strength <= 2) return { strength, label: 'Weak', color: 'text-red-600' }
    if (strength <= 3) return { strength, label: 'Fair', color: 'text-yellow-600' }
    if (strength <= 4) return { strength, label: 'Good', color: 'text-blue-600' }
    return { strength, label: 'Strong', color: 'text-green-600' }
  }

  const validateForm = (): boolean => {
    const newErrors: FormErrors = {}
    
    const emailError = validateEmail(formData.email)
    if (emailError) newErrors.email = emailError
    
    const passwordError = validatePassword(formData.password)
    if (passwordError) newErrors.password = passwordError
    
    const confirmPasswordError = validateConfirmPassword(formData.confirmPassword, formData.password)
    if (confirmPasswordError) newErrors.confirmPassword = confirmPasswordError
    
    const tenantIdError = validateTenantId(formData.tenantId)
    if (tenantIdError) newErrors.tenantId = tenantIdError
    
    setErrors(newErrors)
    return Object.keys(newErrors).length === 0
  }

  const handleInputChange = (field: keyof SignupFormData, value: string) => {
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
      
      // Re-validate confirm password if it exists
      if (formData.confirmPassword) {
        const confirmPasswordError = validateConfirmPassword(formData.confirmPassword, value)
        if (confirmPasswordError) {
          newErrors.confirmPassword = confirmPasswordError
        } else {
          delete newErrors.confirmPassword
        }
      }
    }
    
    if (field === 'confirmPassword') {
      const confirmPasswordError = validateConfirmPassword(value, formData.password)
      if (confirmPasswordError) {
        newErrors.confirmPassword = confirmPasswordError
      } else {
        delete newErrors.confirmPassword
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
    
    if (!validateForm()) return
    
    setIsLoading(true)
    setErrors({})
    
    try {
      await onSignupSuccess({
        email: formData.email,
        password: formData.password,
        confirmPassword: formData.confirmPassword,
        tenantId: formData.tenantId || 'default'
      })
    } catch (error) {
      console.error('Signup error:', error); // Debug log
      if (error instanceof AuthApiError) {
        const fieldErrors = error.getFieldErrors()
        if (Object.keys(fieldErrors).length > 0) {
          setErrors(fieldErrors)
        } else {
          setErrors({ general: error.getUserMessage() })
        }
      } else {
        setErrors({ general: 'Network error. Please try again.' })
      }
    } finally {
      setIsLoading(false)
    }
  }

  const isFormValid = Object.keys(errors).filter(key => key !== 'general').length === 0 && 
                     formData.email.trim() && 
                     formData.password && 
                     formData.confirmPassword &&
                     formData.password === formData.confirmPassword

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 via-white to-purple-50 flex items-center justify-center p-4 sm:p-6 lg:p-8">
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

        {/* Signup Card */}
        <div className="bg-white rounded-2xl shadow-xl p-6 sm:p-8 border border-gray-100">
          <h2 className="text-xl sm:text-2xl font-semibold text-gray-800 mb-4 sm:mb-6 text-center">Create Account</h2>
          
          {errors.general && (
            <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
              {errors.general}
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
                  <Mail className="h-5 w-5 text-gray-400" />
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
                  placeholder="Create a password (8+ characters)"
                />
              </div>
              {errors.password && (
                <p className="mt-1 text-sm text-red-600">{errors.password}</p>
              )}
              {formData.password && !errors.password && (
                <div className="mt-2">
                  <div className="flex items-center space-x-2">
                    <div className="flex-1 bg-gray-200 rounded-full h-2">
                      <div 
                        className={`h-2 rounded-full transition-all duration-300 ${
                          getPasswordStrengthIndicator(formData.password).strength <= 2 ? 'bg-red-500' :
                          getPasswordStrengthIndicator(formData.password).strength <= 3 ? 'bg-yellow-500' :
                          getPasswordStrengthIndicator(formData.password).strength <= 4 ? 'bg-blue-500' : 'bg-green-500'
                        }`}
                        style={{ width: `${(getPasswordStrengthIndicator(formData.password).strength / 5) * 100}%` }}
                      />
                    </div>
                    <span className={`text-sm font-medium ${getPasswordStrengthIndicator(formData.password).color}`}>
                      {getPasswordStrengthIndicator(formData.password).label}
                    </span>
                  </div>
                  <div className="mt-1 text-xs text-gray-600">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-1">
                      <span className={formData.password.length >= 8 ? 'text-green-600' : 'text-gray-400'}>
                        ✓ 8+ characters
                      </span>
                      <span className={/[A-Z]/.test(formData.password) && /[a-z]/.test(formData.password) ? 'text-green-600' : 'text-gray-400'}>
                        ✓ Upper & lowercase
                      </span>
                      <span className={/\d/.test(formData.password) ? 'text-green-600' : 'text-gray-400'}>
                        ✓ Number
                      </span>
                      <span className={/[!@#$%^&*(),.?":{}|<>]/.test(formData.password) ? 'text-green-600' : 'text-gray-400'}>
                        ✓ Special character
                      </span>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Confirm Password Field */}
            <div>
              <label htmlFor="confirmPassword" className="block text-sm font-medium text-gray-700 mb-2">
                Confirm Password
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                  <Lock className="h-5 w-5 text-gray-400" />
                </div>
                <input
                  id="confirmPassword"
                  type="password"
                  value={formData.confirmPassword}
                  onChange={(e) => handleInputChange('confirmPassword', e.target.value)}
                  className={`w-full pl-10 pr-4 py-2.5 sm:py-3 border rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors text-sm sm:text-base text-gray-900 placeholder-gray-500 ${
                    errors.confirmPassword ? 'border-red-300 bg-red-50' : 'border-gray-300 bg-white'
                  }`}
                  placeholder="Confirm your password"
                />
              </div>
              {errors.confirmPassword && (
                <p className="mt-1 text-sm text-red-600">{errors.confirmPassword}</p>
              )}
              {formData.confirmPassword && !errors.confirmPassword && formData.password === formData.confirmPassword && (
                <p className="mt-1 text-sm text-green-600">✓ Passwords match</p>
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
                  className={`w-full pl-10 pr-4 py-2.5 sm:py-3 border-2 rounded-lg focus:ring-2 focus:border-transparent transition-colors text-sm sm:text-base text-gray-900 placeholder-gray-500 ${
                    errors.tenantId 
                      ? 'border-red-300 bg-red-50 focus:ring-red-500' 
                      : 'border-pink-300 bg-white focus:ring-pink-500'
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
              disabled={isLoading || !isFormValid}
              className="w-full bg-gradient-to-r from-blue-500 to-purple-600 text-white py-2.5 sm:py-3 px-4 rounded-lg font-semibold text-sm sm:text-base hover:from-blue-600 hover:to-purple-700 focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isLoading ? 'Creating Account...' : 'CREATE ACCOUNT'}
            </button>
          </form>

          {/* Footer Links */}
          <div className="mt-4 sm:mt-6 text-center">
            <div className="text-gray-600 text-xs sm:text-sm">
              Already have an account?{' '}
              <button
                type="button"
                onClick={onNavigateToLogin}
                className="text-blue-600 hover:text-blue-700 font-medium transition-colors"
              >
                Log In
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}