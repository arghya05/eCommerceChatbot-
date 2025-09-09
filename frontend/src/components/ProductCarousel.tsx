'use client'

import { useState, useRef, useEffect } from 'react'
import { Product } from '@/types/chat'

interface ProductCarouselProps {
  products: Product[]
  onProductSelect?: (product: Product) => void
  className?: string
}

export default function ProductCarousel({ 
  products, 
  onProductSelect = () => {}, 
  className = '' 
}: ProductCarouselProps) {
  const [canScrollLeft, setCanScrollLeft] = useState(false)
  const [canScrollRight, setCanScrollRight] = useState(false)
  const [isAutoScrolling, setIsAutoScrolling] = useState(false)
  const scrollContainerRef = useRef<HTMLDivElement>(null)
  const autoScrollIntervalRef = useRef<NodeJS.Timeout | null>(null)
  const carouselRef = useRef<HTMLDivElement>(null)

  // Check scroll position to show/hide navigation buttons
  const checkScrollPosition = () => {
    if (scrollContainerRef.current) {
      const { scrollLeft, scrollWidth, clientWidth } = scrollContainerRef.current
      setCanScrollLeft(scrollLeft > 0)
      setCanScrollRight(scrollLeft < scrollWidth - clientWidth - 1)
    }
  }

  useEffect(() => {
    checkScrollPosition()
    const container = scrollContainerRef.current
    if (container) {
      container.addEventListener('scroll', checkScrollPosition)
      return () => container.removeEventListener('scroll', checkScrollPosition)
    }
  }, [products])

  const scroll = (direction: 'left' | 'right') => {
    if (scrollContainerRef.current) {
      const { scrollWidth, clientWidth } = scrollContainerRef.current
      const newScrollLeft = direction === 'left' ? 0 : scrollWidth - clientWidth
      
      scrollContainerRef.current.scrollTo({
        left: newScrollLeft,
        behavior: 'smooth'
      })
    }
  }

  // Auto-scroll functionality
  const startAutoScroll = (direction: 'left' | 'right') => {
    if (autoScrollIntervalRef.current) return // Already scrolling
    
    setIsAutoScrolling(true)
    let scrollSpeed = 1 // Start slow
    
    autoScrollIntervalRef.current = setInterval(() => {
      if (scrollContainerRef.current) {
        const { scrollLeft, scrollWidth, clientWidth } = scrollContainerRef.current
        
        // Gradually increase speed for smoother experience
        scrollSpeed = Math.min(scrollSpeed + 0.1, 3)
        
        if (direction === 'left' && scrollLeft > 0) {
          scrollContainerRef.current.scrollLeft -= scrollSpeed
        } else if (direction === 'right' && scrollLeft < scrollWidth - clientWidth - 1) {
          scrollContainerRef.current.scrollLeft += scrollSpeed
        } else {
          // Reached the end, stop auto-scrolling
          stopAutoScroll()
        }
      }
    }, 16) // ~60fps for smooth scrolling
  }

  const stopAutoScroll = () => {
    if (autoScrollIntervalRef.current) {
      clearInterval(autoScrollIntervalRef.current)
      autoScrollIntervalRef.current = null
    }
    setIsAutoScrolling(false)
  }

  // Handle mouse movement for auto-scroll
  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!carouselRef.current) return
    
    // Check if mouse is over navigation buttons (exclude them from auto-scroll)
    const target = e.target as HTMLElement
    if (target.closest('button') || target.closest('[role="button"]')) {
      stopAutoScroll()
      return
    }
    
    const rect = carouselRef.current.getBoundingClientRect()
    const mouseX = e.clientX - rect.left
    const mouseY = e.clientY - rect.top
    const carouselWidth = rect.width
    const edgeThreshold = 100 // Pixels from edge to trigger auto-scroll
    
    // Only trigger auto-scroll if mouse is in the scrollable product area (not in header)
    const headerHeight = 60 // Approximate height of the header with title and buttons
    if (mouseY < headerHeight) {
      stopAutoScroll()
      return
    }
    
    // Calculate distance from edges for smoother activation
    const leftDistance = mouseX
    const rightDistance = carouselWidth - mouseX
    
    if (leftDistance < edgeThreshold && canScrollLeft) {
      // Mouse near left edge
      if (!isAutoScrolling) {
        startAutoScroll('left')
      }
    } else if (rightDistance < edgeThreshold && canScrollRight) {
      // Mouse near right edge
      if (!isAutoScrolling) {
        startAutoScroll('right')
      }
    } else {
      // Mouse in center area
      stopAutoScroll()
    }
  }

  const handleMouseLeave = () => {
    stopAutoScroll()
  }

  // Cleanup auto-scroll on unmount
  useEffect(() => {
    return () => {
      stopAutoScroll()
    }
  }, [])

  const handleProductClick = (product: Product) => {
    onProductSelect(product)
  }

  const formatPrice = (price?: number) => {
    if (price === undefined) return null
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD'
    }).format(price)
  }

  if (!products || products.length === 0) {
    return null
  }

  return (
    <div 
      ref={carouselRef}
      className={`relative bg-white rounded-lg border border-gray-200 p-4 ${className} ${isAutoScrolling ? 'cursor-grabbing' : ''}`}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
    >
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-medium text-gray-900">
          Recommended Products ({products.length})
        </h3>
        
        {/* Navigation buttons - only show on desktop when scrolling is possible */}
        {(canScrollLeft || canScrollRight) && (
          <div className="hidden md:flex space-x-1">
            <button
              onClick={() => scroll('left')}
              className="p-1 rounded-full bg-gray-100 hover:bg-gray-200 transition-colors"
              aria-label="Scroll to beginning"
            >
              <svg className="w-4 h-4 text-gray-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
              </svg>
            </button>
            <button
              onClick={() => scroll('right')}
              className="p-1 rounded-full bg-gray-100 hover:bg-gray-200 transition-colors"
              aria-label="Scroll to end"
            >
              <svg className="w-4 h-4 text-gray-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
              </svg>
            </button>
          </div>
        )}
      </div>

      {/* Auto-scroll hover zones */}
      {canScrollLeft && (
        <div className="absolute left-4 top-16 bottom-4 w-20 bg-gradient-to-r from-white/80 to-transparent pointer-events-none z-10 flex items-center justify-start pl-2">
          <div className={`transition-opacity duration-200 ${isAutoScrolling ? 'opacity-100' : 'opacity-0 group-hover:opacity-60'}`}>
            <svg className="w-6 h-6 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
            </svg>
          </div>
        </div>
      )}
      
      {canScrollRight && (
        <div className="absolute right-4 top-16 bottom-4 w-20 bg-gradient-to-l from-white/80 to-transparent pointer-events-none z-10 flex items-center justify-end pr-2">
          <div className={`transition-opacity duration-200 ${isAutoScrolling ? 'opacity-100' : 'opacity-0 group-hover:opacity-60'}`}>
            <svg className="w-6 h-6 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
            </svg>
          </div>
        </div>
      )}

      {/* Scrollable container */}
      <div
        ref={scrollContainerRef}
        className="flex space-x-3 overflow-x-auto scrollbar-hide pb-2 group"
        style={{ scrollbarWidth: 'none', msOverflowStyle: 'none' }}
      >
        {products.map((product) => (
          <div
            key={product.id}
            onClick={() => handleProductClick(product)}
            className="flex-shrink-0 w-48 sm:w-52 md:w-56 bg-white border border-gray-200 rounded-lg shadow-sm hover:shadow-md transition-shadow cursor-pointer group"
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                handleProductClick(product)
              }
            }}
          >
            {/* Product image */}
            <div className="aspect-square w-full bg-gray-100 rounded-t-lg overflow-hidden">
              {product.image_url && product.image_url.trim() !== '' ? (
                <img
                  src={product.image_url}
                  alt={product.name}
                  className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-200"
                  loading="lazy"
                  onError={(e) => {
                    // Fallback to placeholder if image fails to load
                    const target = e.target as HTMLImageElement
                    target.src = 'data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMjAwIiBoZWlnaHQ9IjIwMCIgdmlld0JveD0iMCAwIDIwMCAyMDAiIGZpbGw9Im5vbmUiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+CjxyZWN0IHdpZHRoPSIyMDAiIGhlaWdodD0iMjAwIiBmaWxsPSIjRjNGNEY2Ii8+CjxwYXRoIGQ9Ik0xMDAgNzBDOTQuNDc3MiA3MCA5MCA3NC40NzcyIDkwIDgwVjEyMEM5MCAxMjUuNTIzIDk0LjQ3NzIgMTMwIDEwMCAxMzBIMTIwQzEyNS41MjMgMTMwIDEzMCAxMjUuNTIzIDEzMCAxMjBWODBDMTMwIDc0LjQ3NzIgMTI1LjUyMyA3MCAxMjAgNzBIMTAwWiIgZmlsbD0iIzlDQTNBRiIvPgo8L3N2Zz4K'
                  }}
                />
              ) : (
                // Show placeholder when image_url is empty or null
                <div className="w-full h-full flex items-center justify-center bg-gray-100">
                  <svg 
                    className="w-12 h-12 text-gray-400" 
                    fill="none" 
                    stroke="currentColor" 
                    viewBox="0 0 24 24"
                  >
                    <path 
                      strokeLinecap="round" 
                      strokeLinejoin="round" 
                      strokeWidth={1.5} 
                      d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" 
                    />
                  </svg>
                </div>
              )}
            </div>

            {/* Product details */}
            <div className="p-3">
              <h4 className="font-medium text-sm text-gray-900 line-clamp-2 mb-1">
                {product.name}
              </h4>
              
              <p className="text-xs text-gray-600 line-clamp-2 mb-2">
                {product.description}
              </p>

              {/* Price and relevance score */}
              <div className="flex items-center justify-between mb-2">
                {product.price && (
                  <span className="text-sm font-semibold text-gray-900">
                    {formatPrice(product.price)}
                  </span>
                )}
                {product.relevance_score && (
                  <span className="text-xs text-gray-500">
                    {Math.round(product.relevance_score * 100)}% match
                  </span>
                )}
              </div>

              {/* Product attributes */}
              <div className="space-y-1">
                {product.style && (
                  <div className="text-xs text-gray-600">
                    <span className="font-medium">Style:</span> {product.style}
                  </div>
                )}
                
                {product.color && product.color.length > 0 && (
                  <div className="text-xs text-gray-600">
                    <span className="font-medium">Colors:</span> {product.color.slice(0, 3).join(', ')}
                    {product.color.length > 3 && ` +${product.color.length - 3} more`}
                  </div>
                )}
                
                {product.size && product.size.length > 0 && (
                  <div className="text-xs text-gray-600">
                    <span className="font-medium">Sizes:</span> {product.size.slice(0, 4).join(', ')}
                    {product.size.length > 4 && ` +${product.size.length - 4} more`}
                  </div>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Mobile scroll indicator */}
      <div className="md:hidden flex justify-center mt-2">
        <div className="text-xs text-gray-500">
          Swipe to see more products →
        </div>
      </div>
    </div>
  )
}