/**
 * Frontend Debug Configuration
 * Add this to your Next.js app for enhanced debugging
 */

// Debug utility functions
export const debugLog = {
  // WebSocket debugging
  websocket: (event, data) => {
    if (process.env.NODE_ENV === 'development') {
      console.group(`🔌 WebSocket: ${event}`)
      console.log('Timestamp:', new Date().toISOString())
      console.log('Data:', data)
      console.trace('Call stack')
      console.groupEnd()
    }
  },

  // Component lifecycle debugging
  component: (componentName, action, props) => {
    if (process.env.NODE_ENV === 'development') {
      console.group(`⚛️  Component: ${componentName} - ${action}`)
      console.log('Props:', props)
      console.log('Timestamp:', new Date().toISOString())
      console.trace('Call stack')
      console.groupEnd()
    }
  },

  // API call debugging
  api: (method, url, data, response) => {
    if (process.env.NODE_ENV === 'development') {
      console.group(`🌐 API: ${method} ${url}`)
      console.log('Request data:', data)
      console.log('Response:', response)
      console.log('Timestamp:', new Date().toISOString())
      console.groupEnd()
    }
  },

  // User interaction debugging
  interaction: (element, action, details) => {
    if (process.env.NODE_ENV === 'development') {
      console.group(`👆 Interaction: ${element} - ${action}`)
      console.log('Details:', details)
      console.log('Timestamp:', new Date().toISOString())
      console.groupEnd()
    }
  }
}

// Performance monitoring
export const debugPerformance = {
  startTimer: (label) => {
    if (process.env.NODE_ENV === 'development') {
      console.time(`⏱️  ${label}`)
    }
  },

  endTimer: (label) => {
    if (process.env.NODE_ENV === 'development') {
      console.timeEnd(`⏱️  ${label}`)
    }
  },

  mark: (label) => {
    if (process.env.NODE_ENV === 'development') {
      performance.mark(label)
      console.log(`📍 Performance mark: ${label}`)
    }
  }
}

// React DevTools integration
export const enableReactDevTools = () => {
  if (typeof window !== 'undefined' && process.env.NODE_ENV === 'development') {
    // Enable React DevTools profiler
    window.__REACT_DEVTOOLS_GLOBAL_HOOK__?.onCommitFiberRoot = (id, root, priorityLevel) => {
      console.log('🔄 React commit:', { id, priorityLevel })
    }
  }
}

// Error boundary debugging
export const debugErrorBoundary = (error, errorInfo) => {
  console.group('🚨 Error Boundary Caught Error')
  console.error('Error:', error)
  console.error('Error Info:', errorInfo)
  console.error('Component Stack:', errorInfo.componentStack)
  console.groupEnd()
}

// Network debugging
export const debugNetwork = () => {
  if (typeof window !== 'undefined' && process.env.NODE_ENV === 'development') {
    // Monitor fetch requests
    const originalFetch = window.fetch
    window.fetch = async (...args) => {
      const [url, options] = args
      console.group(`🌐 Fetch: ${url}`)
      console.log('Options:', options)
      
      const startTime = performance.now()
      try {
        const response = await originalFetch(...args)
        const endTime = performance.now()
        
        console.log(`✅ Response: ${response.status} (${Math.round(endTime - startTime)}ms)`)
        console.groupEnd()
        
        return response
      } catch (error) {
        const endTime = performance.now()
        console.log(`❌ Error: ${error.message} (${Math.round(endTime - startTime)}ms)`)
        console.groupEnd()
        throw error
      }
    }
  }
}

// Initialize debugging
export const initializeDebug = () => {
  if (process.env.NODE_ENV === 'development') {
    console.log('🔍 Debug mode initialized')
    enableReactDevTools()
    debugNetwork()
    
    // Add global debug helpers
    if (typeof window !== 'undefined') {
      window.debugLog = debugLog
      window.debugPerformance = debugPerformance
    }
  }
}