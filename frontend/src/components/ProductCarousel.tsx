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
    if (!container) return
    container.addEventListener('scroll', checkScrollPosition)
    window.addEventListener('resize', checkScrollPosition)
    return () => {
      container.removeEventListener('scroll', checkScrollPosition)
      window.removeEventListener('resize', checkScrollPosition)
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

  // Page-like incremental scroll (more intuitive than jump-to-end)
  const scrollByPage = (direction: 'left' | 'right') => {
    if (!scrollContainerRef.current) return
    stopAutoScroll()
    const { clientWidth } = scrollContainerRef.current
    const delta = Math.max(200, Math.floor(clientWidth * 0.9))
    scrollContainerRef.current.scrollBy({
      left: direction === 'left' ? -delta : delta,
      behavior: 'smooth'
    })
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

  // Scroll exactly one product card at a time
  const scrollByItem = (direction: 'left' | 'right') => {
    const container = scrollContainerRef.current
    if (!container) return
    stopAutoScroll()
    const firstChild = container.firstElementChild as HTMLElement | null
    if (!firstChild) return
    const cardWidth = firstChild.getBoundingClientRect().width
    const computed = getComputedStyle(container)
    const gap = parseFloat(computed.columnGap || computed.gap || '0') || 0
    const delta = cardWidth + gap
    container.scrollBy({
      left: direction === 'left' ? -delta : delta,
      behavior: 'smooth'
    })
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
      className={`group relative bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 p-3 sm:p-4 ${className} ${isAutoScrolling ? 'cursor-grabbing' : ''}`}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
    >
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm sm:text-base font-medium text-gray-900 dark:text-gray-100">
          Recommended Products ({products.length})
        </h3>
        
        {/* Navigation buttons - only show on desktop when scrolling is possible */}
        {(canScrollLeft || canScrollRight) && (
          <div className="flex space-x-1">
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
      {/* Decorative gradient hints removed to avoid duplicate arrows */}

      {/* Overlay navigation buttons (always clickable) */}
      {canScrollLeft && (
        <button
          type="button"
          aria-label="Scroll left"
          onClick={() => scrollByItem('left')}
          className="hidden md:flex items-center justify-center absolute top-1/2 -translate-y-1/2 left-1 sm:left-2 z-20 w-7 h-7 sm:w-8 sm:h-8 rounded-full bg-white/90 dark:bg-gray-800/90 shadow hover:bg-white dark:hover:bg-gray-800"
        >
          <svg className="w-4 h-4 text-gray-700 dark:text-gray-200" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
          </svg>
        </button>
      )}
      {canScrollRight && (
        <button
          type="button"
          aria-label="Scroll right"
          onClick={() => scrollByItem('right')}
          className="hidden md:flex items-center justify-center absolute top-1/2 -translate-y-1/2 right-1 sm:right-2 z-20 w-7 h-7 sm:w-8 sm:h-8 rounded-full bg-white/90 dark:bg-gray-800/90 shadow hover:bg-white dark:hover:bg-gray-800"
        >
          <svg className="w-4 h-4 text-gray-700 dark:text-gray-200" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
          </svg>
        </button>
      )}

      {/* Scrollable container */}
      <div
        ref={scrollContainerRef}
        className="flex gap-2 sm:gap-3 overflow-x-auto scrollbar-hide pb-1.5 sm:pb-2 snap-x snap-mandatory"
        style={{ scrollbarWidth: 'none', msOverflowStyle: 'none' }}
      >
        {products.map((product) => (
          <div
            key={product.id}
            onClick={() => handleProductClick(product)}
            className="flex-shrink-0 w-[70vw] xs:w-60 sm:w-56 md:w-60 lg:w-64 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg shadow-sm hover:shadow-md transition-shadow cursor-pointer snap-start"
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
            <div className="aspect-square w-full bg-gray-100 dark:bg-gray-700 rounded-t-lg overflow-hidden">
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
                <div className="w-full h-full flex items-center justify-center bg-gray-100 dark:bg-gray-700">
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
            <div className="p-2.5 sm:p-3">
              <h4 className="font-medium text-sm text-gray-900 dark:text-gray-100 line-clamp-2 mb-1">
                {product.name}
              </h4>
              
              <p className="text-xs text-gray-600 dark:text-gray-300 line-clamp-2 mb-2">
                {product.description}
              </p>

              {/* Price and relevance score */}
              <div className="flex items-center justify-between mb-2">
                {product.price && (
                  <span className="text-sm font-semibold text-gray-900 dark:text-gray-100">
                    {formatPrice(product.price)}
                  </span>
                )}
                {product.relevance_score && (
                  <span className="text-xs text-gray-500 dark:text-gray-300">
                    {Math.round(product.relevance_score * 100)}% match
                  </span>
                )}
              </div>

              {/* Product attributes */}
              <div className="space-y-1">
                {product.style && (
                  <div className="text-xs text-gray-600 dark:text-gray-300">
                    <span className="font-medium">Style:</span> {product.style}
                  </div>
                )}
                
                {product.color && product.color.length > 0 && (
                  <div className="text-xs text-gray-600 dark:text-gray-300">
                    <span className="font-medium">Colors:</span> {product.color.slice(0, 3).join(', ')}
                    {product.color.length > 3 && ` +${product.color.length - 3} more`}
                  </div>
                )}
                
                {product.size && product.size.length > 0 && (
                  <div className="text-xs text-gray-600 dark:text-gray-300">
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
        <div className="text-xs text-gray-500 dark:text-gray-300">
          Swipe to see more products →
        </div>
      </div>
    </div>
  )
}