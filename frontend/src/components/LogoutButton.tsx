'use client'

import { LogOut } from 'lucide-react'
import { useAuth } from '@/contexts/AuthContext'

interface LogoutButtonProps {
  className?: string
  showText?: boolean
}

export default function LogoutButton({ className = '', showText = true }: LogoutButtonProps) {
  const { logout, authState } = useAuth()

  const handleLogout = async () => {
    try {
      await logout()
    } catch (error) {
      console.error('Logout failed:', error)
      // Even if logout fails, the user will be redirected due to context state change
    }
  }

  if (!authState.isAuthenticated) {
    return null
  }

  return (
    <button
      onClick={handleLogout}
      className={`flex items-center space-x-2 px-3 py-2 text-sm text-gray-600 hover:text-gray-800 hover:bg-gray-100 rounded-lg transition-colors ${className}`}
      title="Logout"
    >
      <LogOut className="h-4 w-4" />
      {showText && <span>Logout</span>}
    </button>
  )
}