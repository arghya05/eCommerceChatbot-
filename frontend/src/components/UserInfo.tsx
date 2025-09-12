'use client'

import { User } from 'lucide-react'
import { useAuth } from '@/contexts/AuthContext'

interface UserInfoProps {
  className?: string
  showEmail?: boolean
  showTenant?: boolean
}

export default function UserInfo({ 
  className = '', 
  showEmail = true, 
  showTenant = false 
}: UserInfoProps) {
  const { authState } = useAuth()

  if (!authState.isAuthenticated || !authState.user) {
    return null
  }

  const { user } = authState

  return (
    <div className={`flex items-center space-x-2 ${className}`}>
      <div className="flex items-center justify-center w-8 h-8 bg-blue-100 rounded-full">
        <User className="h-4 w-4 text-blue-600" />
      </div>
      <div className="flex flex-col">
        {showEmail && (
          <span className="text-sm font-medium text-gray-800">{user.email}</span>
        )}
        {showTenant && user.tenant_id !== 'default' && (
          <span className="text-xs text-gray-500">Tenant: {user.tenant_id}</span>
        )}
      </div>
    </div>
  )
}