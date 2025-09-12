'use client'

import { Sun, Moon, LogOut } from 'lucide-react'
import { useTheme } from '@/contexts/ThemeContext'
import { useAuth } from '@/contexts/AuthContext'
import { useRouter } from 'next/navigation'

interface ChatHeaderProps {
  isConnected: boolean
}

export default function ChatHeader({ isConnected }: ChatHeaderProps) {
  const { theme, toggleTheme } = useTheme()
  const { authState, logout } = useAuth()
  const router = useRouter()

  const handleLogout = async () => {
    try {
      await logout()
    } catch (error) {
      console.error('Logout failed:', error)
    }
    
    // Redirect to login page
    router.push('/auth')
  }

  return (
    <div className="sticky top-0 z-30 flex items-center justify-between px-3 sm:px-4 py-3 sm:py-4 border-b border-gray-200 dark:border-gray-700 bg-white/80 dark:bg-gray-800/80 backdrop-blur supports-[backdrop-filter]:bg-white/60 dark:supports-[backdrop-filter]:bg-gray-800/60">
      <div className="flex items-center space-x-3">
        <h1 className="text-base sm:text-xl font-semibold text-gray-800 dark:text-gray-200">
          E-commerce Assistant
        </h1>
        <div className="flex items-center space-x-2">
          <div 
            className={`w-2 h-2 rounded-full ${isConnected ? 'bg-green-500' : 'bg-red-500'}`} 
            role="status" 
          />
          <span className="hidden sm:inline text-sm text-gray-600 dark:text-gray-400">
            {isConnected ? 'Connected' : 'Disconnected'}
          </span>
        </div>
      </div>

      <div className="flex items-center space-x-1 sm:space-x-2">
        {/* Theme Toggle */}
        <button
          onClick={toggleTheme}
          className="p-2 text-gray-600 dark:text-gray-400 hover:text-gray-800 dark:hover:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg transition-colors"
          title={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
        >
          {theme === 'light' ? (
            <Moon className="h-5 w-5" />
          ) : (
            <Sun className="h-5 w-5" />
          )}
        </button>

        {/* User Info */}
        {authState.user && (
          <div className="hidden sm:block text-sm text-gray-600 dark:text-gray-400 px-2">
            {authState.user.email}
          </div>
        )}

        {/* Logout Button */}
        {authState.isAuthenticated && (
          <button
            onClick={handleLogout}
            className="flex items-center space-x-2 px-2 sm:px-3 py-2 text-sm text-gray-600 dark:text-gray-400 hover:text-gray-800 dark:hover:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg transition-colors"
            title="Logout"
          >
            <LogOut className="h-4 w-4" />
            <span className="hidden sm:inline">Logout</span>
          </button>
        )}
      </div>
    </div>
  )
}