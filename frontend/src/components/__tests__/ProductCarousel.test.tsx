import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { vi, describe, it, expect, beforeEach } from 'vitest'
import ProductCarousel from '../ProductCarousel'
import { Product } from '@/types/chat'

// Mock products for testing
const mockProducts: Product[] = [
  {
    id: '1',
    name: 'Wireless Bluetooth Headphones',
    description: 'High-quality wireless headphones with noise cancellation',
    image_url: 'https://example.com/headphones.jpg',
    size: ['One Size'],
    color: ['Black', 'White', 'Blue'],
    style: 'Over-ear',
    price: 199.99,
    relevance_score: 0.95
  },
  {
    id: '2',
    name: 'Smartphone Case',
    description: 'Protective case for latest smartphone models',
    image_url: 'https://example.com/case.jpg',
    size: ['iPhone 14', 'iPhone 15', 'Samsung S23'],
    color: ['Clear', 'Black', 'Red', 'Blue', 'Green'],
    style: 'Protective',
    price: 29.99,
    relevance_score: 0.87
  },
  {
    id: '3',
    name: 'Running Shoes',
    description: 'Comfortable running shoes for daily exercise',
    image_url: 'https://example.com/shoes.jpg',
    size: ['7', '8', '9', '10', '11', '12'],
    color: ['White', 'Black'],
    style: 'Athletic',
    price: 129.99,
    relevance_score: 0.92
  },
  {
    id: '4',
    name: 'Laptop Backpack',
    description: 'Spacious backpack with laptop compartment',
    image_url: 'https://example.com/backpack.jpg',
    size: ['15 inch', '17 inch'],
    color: ['Black', 'Gray', 'Navy'],
    style: 'Business',
    price: 79.99
  },
  {
    id: '5',
    name: 'Coffee Mug',
    description: 'Ceramic coffee mug with handle',
    image_url: 'https://example.com/mug.jpg',
    size: ['12oz', '16oz'],
    color: ['White', 'Black', 'Red'],
    style: 'Classic'
  }
]

// Mock IntersectionObserver for scroll tests
const mockIntersectionObserver = vi.fn()
mockIntersectionObserver.mockReturnValue({
  observe: () => null,
  unobserve: () => null,
  disconnect: () => null
})
window.IntersectionObserver = mockIntersectionObserver

describe('ProductCarousel', () => {
  const mockOnProductSelect = vi.fn()

  beforeEach(() => {
    mockOnProductSelect.mockClear()
  })

  describe('Basic Rendering', () => {
    it('renders nothing when no products provided', () => {
      const { container } = render(<ProductCarousel products={[]} />)
      expect(container.firstChild).toBeNull()
    })

    it('renders nothing when products array is undefined', () => {
      const { container } = render(<ProductCarousel products={undefined as any} />)
      expect(container.firstChild).toBeNull()
    })

    it('renders product carousel with products', () => {
      render(<ProductCarousel products={mockProducts} />)
      
      expect(screen.getByText('Recommended Products (5)')).toBeInTheDocument()
      expect(screen.getByText('Wireless Bluetooth Headphones')).toBeInTheDocument()
      expect(screen.getByText('Smartphone Case')).toBeInTheDocument()
    })

    it('displays all product information correctly', () => {
      render(<ProductCarousel products={[mockProducts[0]]} />)
      
      const product = mockProducts[0]
      expect(screen.getByText(product.name)).toBeInTheDocument()
      expect(screen.getByText(product.description)).toBeInTheDocument()
      expect(screen.getByText('$199.99')).toBeInTheDocument()
      expect(screen.getByText('95% match')).toBeInTheDocument()
      expect(screen.getByText('Style:')).toBeInTheDocument()
      expect(screen.getByText('Over-ear')).toBeInTheDocument()
      expect(screen.getByText('Colors:')).toBeInTheDocument()
      expect(screen.getByText('Black, White, Blue')).toBeInTheDocument()
      expect(screen.getByText('Sizes:')).toBeInTheDocument()
      expect(screen.getByText('One Size')).toBeInTheDocument()
    })

    it('handles products without price or relevance score', () => {
      render(<ProductCarousel products={[mockProducts[4]]} />)
      
      expect(screen.getByText('Coffee Mug')).toBeInTheDocument()
      expect(screen.queryByText('$')).not.toBeInTheDocument()
      expect(screen.queryByText('% match')).not.toBeInTheDocument()
    })

    it('truncates long color and size lists', () => {
      render(<ProductCarousel products={[mockProducts[1]]} />)
      
      // Should show first 3 colors + more indicator
      expect(screen.getByText((content, element) => {
        return element?.textContent === 'Colors: Clear, Black, Red +2 more'
      })).toBeInTheDocument()
    })

    it('truncates long size lists', () => {
      render(<ProductCarousel products={[mockProducts[2]]} />)
      
      // Should show first 4 sizes + more indicator  
      expect(screen.getByText((content, element) => {
        return element?.textContent === 'Sizes: 7, 8, 9, 10 +2 more'
      })).toBeInTheDocument()
    })
  })

  describe('Product Interactions', () => {
    it('calls onProductSelect when product is clicked', () => {
      render(<ProductCarousel products={mockProducts} onProductSelect={mockOnProductSelect} />)
      
      const productCard = screen.getByText('Wireless Bluetooth Headphones').closest('[role="button"]')
      fireEvent.click(productCard!)
      
      expect(mockOnProductSelect).toHaveBeenCalledWith(mockProducts[0])
    })

    it('calls onProductSelect when Enter key is pressed on product', () => {
      render(<ProductCarousel products={mockProducts} onProductSelect={mockOnProductSelect} />)
      
      const productCard = screen.getByText('Smartphone Case').closest('[role="button"]')
      fireEvent.keyDown(productCard!, { key: 'Enter' })
      
      expect(mockOnProductSelect).toHaveBeenCalledWith(mockProducts[1])
    })

    it('calls onProductSelect when Space key is pressed on product', () => {
      render(<ProductCarousel products={mockProducts} onProductSelect={mockOnProductSelect} />)
      
      const productCard = screen.getByText('Running Shoes').closest('[role="button"]')
      fireEvent.keyDown(productCard!, { key: ' ' })
      
      expect(mockOnProductSelect).toHaveBeenCalledWith(mockProducts[2])
    })

    it('does not call onProductSelect for other keys', () => {
      render(<ProductCarousel products={mockProducts} onProductSelect={mockOnProductSelect} />)
      
      const productCard = screen.getByText('Laptop Backpack').closest('[role="button"]')
      fireEvent.keyDown(productCard!, { key: 'Tab' })
      
      expect(mockOnProductSelect).not.toHaveBeenCalled()
    })

    it('uses default empty function when onProductSelect not provided', () => {
      render(<ProductCarousel products={mockProducts} />)
      
      const productCard = screen.getByText('Coffee Mug').closest('[role="button"]')
      
      // Should not throw error
      expect(() => fireEvent.click(productCard!)).not.toThrow()
    })
  })

  describe('Navigation Controls', () => {
    it('renders navigation buttons on desktop', () => {
      render(<ProductCarousel products={mockProducts} />)
      
      expect(screen.getByLabelText('Scroll left')).toBeInTheDocument()
      expect(screen.getByLabelText('Scroll right')).toBeInTheDocument()
    })

    it('shows mobile scroll indicator', () => {
      render(<ProductCarousel products={mockProducts} />)
      
      expect(screen.getByText('Swipe to see more products →')).toBeInTheDocument()
    })
  })

  describe('Image Handling', () => {
    it('handles image load errors with fallback', () => {
      render(<ProductCarousel products={[mockProducts[0]]} />)
      
      const image = screen.getByAltText('Wireless Bluetooth Headphones')
      
      // Simulate image load error
      fireEvent.error(image)
      
      // Should set fallback image
      expect(image.getAttribute('src')).toContain('data:image/svg+xml')
    })

    it('sets correct alt text for images', () => {
      render(<ProductCarousel products={mockProducts} />)
      
      mockProducts.forEach(product => {
        expect(screen.getByAltText(product.name)).toBeInTheDocument()
      })
    })

    it('sets loading="lazy" for performance', () => {
      render(<ProductCarousel products={[mockProducts[0]]} />)
      
      const image = screen.getByAltText('Wireless Bluetooth Headphones')
      expect(image.getAttribute('loading')).toBe('lazy')
    })
  })

  describe('Responsive Design', () => {
    it('applies responsive width classes to product cards', () => {
      render(<ProductCarousel products={mockProducts} />)
      
      const productCard = screen.getByText('Wireless Bluetooth Headphones').closest('[role="button"]')
      expect(productCard).toHaveClass('w-48', 'sm:w-52', 'md:w-56')
    })

    it('hides navigation buttons on mobile (md:hidden class)', () => {
      render(<ProductCarousel products={mockProducts} />)
      
      const navContainer = screen.getByLabelText('Scroll left').closest('div')
      expect(navContainer).toHaveClass('hidden', 'md:flex')
    })

    it('shows mobile scroll indicator only on mobile (md:hidden class)', () => {
      render(<ProductCarousel products={mockProducts} />)
      
      const mobileIndicator = screen.getByText('Swipe to see more products →').closest('div')?.parentElement
      expect(mobileIndicator).toHaveClass('md:hidden')
    })
  })

  describe('Accessibility', () => {
    it('has proper ARIA labels for navigation buttons', () => {
      render(<ProductCarousel products={mockProducts} />)
      
      expect(screen.getByLabelText('Scroll left')).toBeInTheDocument()
      expect(screen.getByLabelText('Scroll right')).toBeInTheDocument()
    })

    it('sets proper role and tabIndex for product cards', () => {
      render(<ProductCarousel products={mockProducts} />)
      
      const productCards = screen.getAllByRole('button')
      
      // Should have navigation buttons + product cards
      expect(productCards.length).toBeGreaterThan(mockProducts.length)
      
      // Check first product card
      const firstProductCard = screen.getByText('Wireless Bluetooth Headphones').closest('[role="button"]')
      expect(firstProductCard).toHaveAttribute('tabIndex', '0')
    })

    it('supports keyboard navigation', () => {
      render(<ProductCarousel products={mockProducts} onProductSelect={mockOnProductSelect} />)
      
      const productCard = screen.getByText('Wireless Bluetooth Headphones').closest('[role="button"]')
      
      // Should be focusable
      productCard?.focus()
      expect(document.activeElement).toBe(productCard)
      
      // Should respond to Enter
      fireEvent.keyDown(productCard!, { key: 'Enter' })
      expect(mockOnProductSelect).toHaveBeenCalled()
    })
  })

  describe('Custom Styling', () => {
    it('applies custom className prop', () => {
      const { container } = render(
        <ProductCarousel products={mockProducts} className="custom-class" />
      )
      
      expect(container.firstChild).toHaveClass('custom-class')
    })

    it('applies default styling when no className provided', () => {
      const { container } = render(<ProductCarousel products={mockProducts} />)
      
      expect(container.firstChild).toHaveClass('relative', 'bg-white', 'rounded-lg')
    })
  })

  describe('Price Formatting', () => {
    it('formats prices in USD currency', () => {
      render(<ProductCarousel products={[mockProducts[0]]} />)
      
      expect(screen.getByText('$199.99')).toBeInTheDocument()
    })

    it('handles decimal prices correctly', () => {
      render(<ProductCarousel products={[mockProducts[1]]} />)
      
      expect(screen.getByText('$29.99')).toBeInTheDocument()
    })

    it('does not show price when not provided', () => {
      render(<ProductCarousel products={[mockProducts[4]]} />)
      
      expect(screen.queryByText(/\$/)).not.toBeInTheDocument()
    })
  })

  describe('Relevance Score Display', () => {
    it('displays relevance score as percentage', () => {
      render(<ProductCarousel products={[mockProducts[0]]} />)
      
      expect(screen.getByText('95% match')).toBeInTheDocument()
    })

    it('rounds relevance score to nearest integer', () => {
      render(<ProductCarousel products={[mockProducts[1]]} />)
      
      expect(screen.getByText('87% match')).toBeInTheDocument()
    })

    it('does not show relevance score when not provided', () => {
      render(<ProductCarousel products={[mockProducts[4]]} />)
      
      expect(screen.queryByText(/% match/)).not.toBeInTheDocument()
    })
  })
})