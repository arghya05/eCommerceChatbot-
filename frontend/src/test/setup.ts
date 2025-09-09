import '@testing-library/jest-dom'
import { vi } from 'vitest'
import React from 'react'

// Mock CSS imports
vi.mock('../app/globals.css', () => ({}))

// Mock Next.js Image component
vi.mock('next/image', () => ({
  default: ({ src, alt, ...props }: any) => React.createElement('img', { src, alt, ...props })
}))

// Mock DOM methods
Object.defineProperty(HTMLElement.prototype, 'scrollIntoView', {
  configurable: true,
  value: vi.fn(),
})

// Mock MediaRecorder for future audio tests
global.MediaRecorder = vi.fn().mockImplementation(() => ({
  start: vi.fn(),
  stop: vi.fn(),
  addEventListener: vi.fn(),
  removeEventListener: vi.fn(),
})) as any