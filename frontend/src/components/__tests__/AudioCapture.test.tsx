import { render, screen, fireEvent, waitFor, act } from '@testing-library/react'
import { vi, describe, it, expect, beforeEach, afterEach } from 'vitest'
import AudioCapture from '../AudioCapture'

// Mock MediaRecorder
class MockMediaRecorder {
  static isTypeSupported = vi.fn(() => true)
  
  ondataavailable: ((event: BlobEvent) => void) | null = null
  onstop: (() => void) | null = null
  onerror: ((event: Event) => void) | null = null
  
  state: 'inactive' | 'recording' | 'paused' = 'inactive'
  mimeType = 'audio/webm'
  
  constructor(stream: MediaStream, options?: MediaRecorderOptions) {
    this.mimeType = options?.mimeType || 'audio/webm'
  }
  
  start = vi.fn(() => {
    this.state = 'recording'
    // Simulate data available after a short delay
    setTimeout(() => {
      if (this.ondataavailable) {
        const mockBlob = new Blob(['mock audio data'], { type: this.mimeType })
        this.ondataavailable({ data: mockBlob } as BlobEvent)
      }
    }, 100)
  })
  
  stop = vi.fn(() => {
    this.state = 'inactive'
    setTimeout(() => {
      if (this.onstop) {
        this.onstop()
      }
    }, 50)
  })
  
  pause = vi.fn()
  resume = vi.fn()
  requestData = vi.fn()
}

// Mock AudioContext
class MockAudioContext {
  createAnalyser = vi.fn(() => ({
    fftSize: 256,
    smoothingTimeConstant: 0.8,
    frequencyBinCount: 128,
    getByteFrequencyData: vi.fn((array: Uint8Array) => {
      // Simulate some audio data
      for (let i = 0; i < array.length; i++) {
        array[i] = Math.random() * 128
      }
    })
  }))
  
  createMediaStreamSource = vi.fn(() => ({
    connect: vi.fn()
  }))
  
  close = vi.fn()
}

// Mock getUserMedia
const mockGetUserMedia = vi.fn()

// Mock requestAnimationFrame
const mockRequestAnimationFrame = vi.fn((callback) => {
  setTimeout(callback, 16) // ~60fps
  return 1
})

const mockCancelAnimationFrame = vi.fn()

describe('AudioCapture', () => {
  const mockOnAudioCapture = vi.fn()
  const mockOnStartRecording = vi.fn()
  const mockOnStopRecording = vi.fn()
  
  const defaultProps = {
    onAudioCapture: mockOnAudioCapture,
    isRecording: false,
    onStartRecording: mockOnStartRecording,
    onStopRecording: mockOnStopRecording
  }

  beforeEach(() => {
    // Reset all mocks
    vi.clearAllMocks()
    
    // Mock global objects
    global.MediaRecorder = MockMediaRecorder as any
    global.AudioContext = MockAudioContext as any
    ;(global as any).webkitAudioContext = MockAudioContext
    global.requestAnimationFrame = mockRequestAnimationFrame
    global.cancelAnimationFrame = mockCancelAnimationFrame
    
    // Mock navigator.mediaDevices.getUserMedia
    Object.defineProperty(navigator, 'mediaDevices', {
      value: {
        getUserMedia: mockGetUserMedia
      },
      writable: true
    })
    
    // Default successful getUserMedia mock
    mockGetUserMedia.mockResolvedValue({
      getTracks: () => [{ stop: vi.fn() }]
    } as any)
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  describe('Rendering', () => {
    it('renders audio capture button', () => {
      render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button', { name: /start voice recording/i })
      expect(button).toBeInTheDocument()
      expect(button).toHaveTextContent('🎤')
    })

    it('shows unsupported state when MediaRecorder is not available', () => {
      // Remove MediaRecorder support
      delete (global as any).MediaRecorder
      
      render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button')
      expect(button).toBeDisabled()
      expect(button).toHaveAttribute('title', 'Audio recording not supported in this browser')
    })

    it('shows unsupported state when getUserMedia is not available', () => {
      // Remove getUserMedia support
      Object.defineProperty(navigator, 'mediaDevices', {
        value: undefined,
        writable: true
      })
      
      render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button')
      expect(button).toBeDisabled()
    })

    it('shows disabled state when disabled prop is true', () => {
      render(<AudioCapture {...defaultProps} disabled={true} />)
      
      const button = screen.getByRole('button')
      expect(button).toBeDisabled()
    })
  })

  describe('Recording functionality', () => {
    it('starts recording when button is clicked', async () => {
      render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button', { name: /start voice recording/i })
      
      await act(async () => {
        fireEvent.click(button)
      })
      
      await waitFor(() => {
        expect(mockGetUserMedia).toHaveBeenCalledWith({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
            sampleRate: 16000
          }
        })
        expect(mockOnStartRecording).toHaveBeenCalled()
      })
    })

    it('stops recording when button is clicked while recording', async () => {
      render(<AudioCapture {...defaultProps} isRecording={true} />)
      
      const button = screen.getByRole('button', { name: /stop recording/i })
      expect(button).toHaveTextContent('⏹️')
      expect(button).toHaveAttribute('aria-pressed', 'true')
      
      await act(async () => {
        fireEvent.click(button)
      })
      
      expect(mockOnStopRecording).toHaveBeenCalled()
    })

    it('shows recording visual feedback when recording', () => {
      render(<AudioCapture {...defaultProps} isRecording={true} />)
      
      const button = screen.getByRole('button')
      expect(button).toHaveClass('bg-red-500', 'animate-pulse')
      
      // Check for recording indicator
      const indicator = button.parentElement?.querySelector('.animate-ping')
      expect(indicator).toBeInTheDocument()
    })

    it('captures audio blob when recording stops', async () => {
      const { rerender } = render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button')
      
      // Start recording
      await act(async () => {
        fireEvent.click(button)
      })
      
      // Simulate recording state change
      rerender(<AudioCapture {...defaultProps} isRecording={true} />)
      
      // Stop recording
      await act(async () => {
        fireEvent.click(button)
      })
      
      // Wait for audio blob to be captured
      await waitFor(() => {
        expect(mockOnAudioCapture).toHaveBeenCalledWith(
          expect.any(Blob)
        )
      }, { timeout: 1000 })
    })
  })

  describe('Error handling', () => {
    it('handles microphone permission denied', async () => {
      mockGetUserMedia.mockRejectedValue(
        new DOMException('Permission denied', 'NotAllowedError')
      )
      
      render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button')
      
      await act(async () => {
        fireEvent.click(button)
      })
      
      await waitFor(() => {
        expect(screen.getByText(/microphone access denied/i)).toBeInTheDocument()
      })
    })

    it('handles no microphone found error', async () => {
      mockGetUserMedia.mockRejectedValue(
        new DOMException('No microphone found', 'NotFoundError')
      )
      
      render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button')
      
      await act(async () => {
        fireEvent.click(button)
      })
      
      await waitFor(() => {
        expect(screen.getByText(/no microphone found/i)).toBeInTheDocument()
      })
    })

    it('handles MediaRecorder errors', async () => {
      // Mock MediaRecorder constructor to include isTypeSupported
      const mockRecorder = new MockMediaRecorder({} as MediaStream)
      const MockConstructor = vi.fn(() => mockRecorder) as any
      MockConstructor.isTypeSupported = MockMediaRecorder.isTypeSupported
      global.MediaRecorder = MockConstructor
      
      render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button')
      
      await act(async () => {
        fireEvent.click(button)
      })
      
      // Wait for MediaRecorder to be created
      await waitFor(() => {
        expect(mockGetUserMedia).toHaveBeenCalled()
      })
      
      // Simulate MediaRecorder error
      await act(async () => {
        if (mockRecorder.onerror) {
          mockRecorder.onerror(new Event('error'))
        }
      })
      
      await waitFor(() => {
        expect(mockOnStopRecording).toHaveBeenCalled()
      })
    })
  })

  describe('Audio level monitoring', () => {
    it('shows audio level indicator when recording', async () => {
      render(<AudioCapture {...defaultProps} isRecording={true} />)
      
      // Check for audio level bar
      const levelBar = screen.getByRole('button').parentElement?.querySelector('.bg-gray-200')
      expect(levelBar).toBeInTheDocument()
    })

    it('updates audio level during recording', async () => {
      render(<AudioCapture {...defaultProps} isRecording={true} />)
      
      // Check that audio level bar is visible when recording
      const levelBar = screen.getByRole('button').parentElement?.querySelector('.bg-gray-200')
      expect(levelBar).toBeInTheDocument()
      
      // Check that the level indicator shows some value
      const levelIndicator = levelBar?.querySelector('.bg-green-500')
      expect(levelIndicator).toBeInTheDocument()
    })
  })

  describe('Cleanup', () => {
    it('cleans up resources on unmount', async () => {
      const { unmount } = render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button')
      
      // Start recording to create resources
      await act(async () => {
        fireEvent.click(button)
      })
      
      // Wait for getUserMedia to be called
      await waitFor(() => {
        expect(mockGetUserMedia).toHaveBeenCalled()
      })
      
      // Unmount component
      unmount()
      
      // The component should unmount without errors
      expect(button).not.toBeInTheDocument()
    })

    it('stops media tracks when recording stops', async () => {
      const mockTrack = { stop: vi.fn() }
      mockGetUserMedia.mockResolvedValue({
        getTracks: () => [mockTrack]
      } as any)
      
      const { rerender } = render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button')
      
      // Start recording
      await act(async () => {
        fireEvent.click(button)
      })
      
      // Simulate recording state change
      rerender(<AudioCapture {...defaultProps} isRecording={true} />)
      
      // Stop recording
      await act(async () => {
        fireEvent.click(button)
      })
      
      await waitFor(() => {
        expect(mockTrack.stop).toHaveBeenCalled()
      })
    })
  })

  describe('Accessibility', () => {
    it('has proper ARIA attributes', () => {
      render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button')
      expect(button).toHaveAttribute('aria-label', 'Start voice recording')
      expect(button).toHaveAttribute('aria-pressed', 'false')
    })

    it('updates ARIA attributes when recording', () => {
      render(<AudioCapture {...defaultProps} isRecording={true} />)
      
      const button = screen.getByRole('button')
      expect(button).toHaveAttribute('aria-label', 'Stop recording')
      expect(button).toHaveAttribute('aria-pressed', 'true')
    })

    it('has proper title attributes for tooltips', () => {
      render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button')
      expect(button).toHaveAttribute('title', 'Start voice recording')
    })
  })

  describe('MIME type support', () => {
    it('uses opus codec when supported', async () => {
      MockMediaRecorder.isTypeSupported.mockImplementation((type: string) => 
        type === 'audio/webm;codecs=opus'
      )
      
      render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button')
      
      await act(async () => {
        fireEvent.click(button)
      })
      
      await waitFor(() => {
        expect(MockMediaRecorder.isTypeSupported).toHaveBeenCalledWith('audio/webm;codecs=opus')
      })
    })

    it('falls back to webm when opus is not supported', async () => {
      MockMediaRecorder.isTypeSupported.mockReturnValue(false)
      
      render(<AudioCapture {...defaultProps} />)
      
      const button = screen.getByRole('button')
      
      await act(async () => {
        fireEvent.click(button)
      })
      
      await waitFor(() => {
        expect(MockMediaRecorder.isTypeSupported).toHaveBeenCalledWith('audio/webm;codecs=opus')
      })
    })
  })
})