/**
 * Test file for ProductCarousel auto-scroll functionality
 * This is a simple test to verify the component renders correctly
 */

import { render, screen } from '@testing-library/react'
import ProductCarousel from './ProductCarousel'
import { Product } from '@/types/chat'

// Mock products for testing
const mockProducts: Product[] = [
  {
    id: '1',
    name: 'Test Product 1',
    description: 'Test description 1',
    image_url: 'https://example.com/image1.jpg',
    size: ['M', 'L'],
    color: ['Red', 'Blue'],
    style: 'Casual',
    price: 29.99
  },
  {
    id: '2',
    name: 'Test Product 2',
    description: 'Test description 2',
    image_url: 'https://example.com/image2.jpg',
    size: ['S', 'M'],
    color: ['Green'],
    style: 'Formal',
    price: 49.99
  }
]

describe('ProductCarousel', () => {
  it('renders products correctly', () => {
    render(<ProductCarousel products={mockProducts} />)
    
    expect(screen.getByText('Test Product 1')).toBeInTheDocument()
    expect(screen.getByText('Test Product 2')).toBeInTheDocument()
  })

  it('shows product count in header', () => {
    render(<ProductCarousel products={mockProducts} />)
    
    expect(screen.getByText('Recommended Products (2)')).toBeInTheDocument()
  })

  it('handles empty products array', () => {
    const { container } = render(<ProductCarousel products={[]} />)
    
    expect(container.firstChild).toBeNull()
  })
})