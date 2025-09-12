'use client'

import ChatContainer from '@/components/ChatContainer'
import ProtectedRoute from '@/components/ProtectedRoute'

export default function Home() {
  return (
    <ProtectedRoute>
      <div className="min-h-dvh bg-gray-50 dark:bg-gray-900 px-2 sm:px-4 pt-2 sm:pt-4 pb-[env(safe-area-inset-bottom)]">
        <ChatContainer />
      </div>
    </ProtectedRoute>
  )
}
