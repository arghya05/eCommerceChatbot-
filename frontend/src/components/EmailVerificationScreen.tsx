'use client'

import { useState, useEffect, useRef } from 'react'
import { Mail, ArrowLeft } from 'lucide-react'
import { AuthApiError } from '@/services/auth'

interface EmailVerificationScreenProps {
  userId: string
  email: string
  onVerificationSuccess: (data: { userId: string; verificationCode: string }) => Promise<void>
  onNavigateBack?: () => void
}

interface FormErrors {
  code?: string
  general?: string
}

export default function EmailVerificationScreen({ 
  userId, 
  email, 
  onVerificationSuccess, 
  onNavigateBack 
}: EmailVerificationScreenProps) {
  const [verificationCode, setVerificationCode] = useState(['', '', '', '', '', ''])
  const [errors, setErrors] = useState<FormErrors>({})
  const [isLoading, setIsLoading] = useState(false)
  const [isResending, setIsResending] = useState(false)
  const [timeLeft, setTimeLeft] = useState(900) // 15 minutes in seconds
  const [canResend, setCanResend] = useState(false)
  const inputRefs = useRef<(HTMLInputElement | null)[]>([])

  // Countdown timer
  useEffect(() => {
    if (timeLeft > 0) {
      const timer = setTimeout(() => setTimeLeft(timeLeft - 1), 1000)
      return () => clearTimeout(timer)
    } else {
      setCanResend(true)
    }
  }, [timeLeft])

  const formatTime = (seconds: number): string => {
    const minutes = Math.floor(seconds / 60)
    const remainingSeconds = seconds % 60
    return `${minutes}:${remainingSeconds.toString().padStart(2, '0')}`
  }

  const handleCodeChange = (index: number, value: string) => {
    // Only allow digits
    if (value && !/^\d$/.test(value)) return

    const newCode = [...verificationCode]
    newCode[index] = value
    setVerificationCode(newCode)

    // Clear errors when user starts typing
    if (errors.code || errors.general) {
      setErrors({})
    }

    // Auto-focus next input
    if (value && index < 5) {
      inputRefs.current[index + 1]?.focus()
    }

    // Auto-submit when all fields are filled
    if (value && index === 5 && newCode.every(digit => digit !== '')) {
      // Small delay to ensure state is updated
      setTimeout(() => handleSubmit(newCode.join('')), 100)
    }
  }

  const handleKeyDown = (index: number, e: React.KeyboardEvent) => {
    if (e.key === 'Backspace' && !verificationCode[index] && index > 0) {
      inputRefs.current[index - 1]?.focus()
    }
  }

  const handlePaste = (e: React.ClipboardEvent) => {
    e.preventDefault()
    const pastedData = e.clipboardData.getData('text').replace(/\D/g, '').slice(0, 6)
    
    if (pastedData.length === 6) {
      const newCode = pastedData.split('')
      setVerificationCode(newCode)
      inputRefs.current[5]?.focus()
      
      // Auto-submit
      setTimeout(() => handleSubmit(pastedData), 100)
    }
  }

  const handleSubmit = async (code?: string) => {
    const codeToSubmit = code || verificationCode.join('')
    
    if (codeToSubmit.length !== 6) {
      setErrors({ code: 'Please enter the complete 6-digit code' })
      // Focus on first empty field
      const firstEmptyIndex = verificationCode.findIndex(digit => digit === '')
      if (firstEmptyIndex !== -1) {
        inputRefs.current[firstEmptyIndex]?.focus()
      }
      return
    }

    if (!/^\d{6}$/.test(codeToSubmit)) {
      setErrors({ code: 'Verification code must contain only numbers' })
      return
    }

    setIsLoading(true)
    setErrors({})

    try {
      await onVerificationSuccess({
        userId,
        verificationCode: codeToSubmit
      })
    } catch (error) {
      if (error instanceof (await import('@/services/auth')).AuthApiError) {
        setErrors({ general: error.getUserMessage() })
      } else {
        setErrors({ general: 'Network error. Please try again.' })
      }
      // Clear the code on error and focus first input
      setVerificationCode(['', '', '', '', '', ''])
      setTimeout(() => inputRefs.current[0]?.focus(), 100)
    } finally {
      setIsLoading(false)
    }
  }

  const handleResendCode = async () => {
    setIsResending(true)
    setErrors({})

    try {
      const { authApi, AuthApiError } = await import('@/services/auth')
      
      const result = await authApi.resendVerification({
        email: email
      })

      if (result.success) {
        setTimeLeft(900) // Reset timer to 15 minutes
        setCanResend(false)
        setVerificationCode(['', '', '', '', '', ''])
        inputRefs.current[0]?.focus()
      } else {
        setErrors({ general: result.message || 'Failed to resend verification code. Please try again.' })
      }
    } catch (error) {
      console.error('Verification error:', error); // Debug log
      if (error instanceof AuthApiError) {
        setErrors({ general: error.getUserMessage() })
      } else {
        setErrors({ general: 'Network error. Please try again.' })
      }
    } finally {
      setIsResending(false)
    }
  }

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

        {/* Verification Card */}
        <div className="bg-white rounded-2xl shadow-xl p-6 sm:p-8 border border-gray-100">
          {onNavigateBack && (
            <button
              onClick={onNavigateBack}
              className="flex items-center text-gray-600 hover:text-gray-800 mb-4 transition-colors text-sm"
            >
              <ArrowLeft className="h-4 w-4 mr-2" />
              Back
            </button>
          )}

          <h2 className="text-xl sm:text-2xl font-semibold text-gray-800 mb-2 text-center">Verify Your Email</h2>
          <p className="text-sm sm:text-base text-gray-600 text-center mb-4 sm:mb-6">
            We've sent a 6-digit verification code to<br />
            <span className="font-medium text-gray-800 break-all">{email}</span>
          </p>

          {errors.general && (
            <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
              {errors.general}
            </div>
          )}

          <form onSubmit={(e) => { e.preventDefault(); handleSubmit(); }} className="space-y-4 sm:space-y-6">
            {/* Verification Code Input */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-3 text-center">
                Enter Verification Code
              </label>
              <div className="flex justify-center space-x-1 sm:space-x-2">
                {verificationCode.map((digit, index) => (
                  <input
                    key={index}
                    ref={(el) => { inputRefs.current[index] = el }}
                    type="text"
                    inputMode="numeric"
                    maxLength={1}
                    value={digit}
                    onChange={(e) => handleCodeChange(index, e.target.value)}
                    onKeyDown={(e) => handleKeyDown(index, e)}
                    onPaste={index === 0 ? handlePaste : undefined}
                    className={`w-10 h-10 sm:w-12 sm:h-12 text-center text-lg sm:text-xl font-semibold border rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors text-gray-900 ${
                      errors.code ? 'border-red-300 bg-red-50' : 'border-gray-300 bg-white'
                    }`}
                    disabled={isLoading}
                  />
                ))}
              </div>
              {errors.code && (
                <p className="mt-2 text-sm text-red-600 text-center">{errors.code}</p>
              )}
            </div>

            {/* Timer */}
            <div className="text-center">
              {timeLeft > 0 ? (
                <p className="text-sm text-gray-600">
                  Code expires in <span className="font-medium text-gray-800">{formatTime(timeLeft)}</span>
                </p>
              ) : (
                <p className="text-sm text-red-600">
                  Verification code has expired
                </p>
              )}
            </div>

            {/* Submit Button */}
            <button
              type="submit"
              disabled={isLoading || verificationCode.some(digit => digit === '') || timeLeft <= 0}
              className="w-full bg-gradient-to-r from-blue-500 to-purple-600 text-white py-2.5 sm:py-3 px-4 rounded-lg font-semibold text-sm sm:text-base hover:from-blue-600 hover:to-purple-700 focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isLoading ? 'Verifying...' : timeLeft <= 0 ? 'CODE EXPIRED' : 'VERIFY EMAIL'}
            </button>
          </form>

          {/* Resend Code */}
          <div className="mt-4 sm:mt-6 text-center">
            <p className="text-xs sm:text-sm text-gray-600 mb-2">Didn't receive the code?</p>
            <button
              type="button"
              onClick={handleResendCode}
              disabled={!canResend || isResending}
              className="text-blue-600 hover:text-blue-700 font-medium text-xs sm:text-sm transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isResending ? 'Sending...' : 'Resend Code'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}