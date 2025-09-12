'use client'

import { useState, useRef, useEffect, useCallback } from 'react'

interface AudioCaptureProps {
  onAudioCapture: (audioBlob: Blob) => void
  isRecording: boolean
  onStartRecording: () => void
  onStopRecording: () => void
  disabled?: boolean
  className?: string
}

interface AudioLevelData {
  level: number
  timestamp: number
}

export default function AudioCapture({
  onAudioCapture,
  isRecording,
  onStartRecording,
  onStopRecording,
  disabled = false,
  className = ''
}: AudioCaptureProps) {
  const [isSupported, setIsSupported] = useState(true)
  const [permissionStatus, setPermissionStatus] = useState<'granted' | 'denied' | 'prompt'>('prompt')
  const [audioLevel, setAudioLevel] = useState(0)
  const [error, setError] = useState<string | null>(null)
  
  const mediaRecorderRef = useRef<MediaRecorder | null>(null)
  const audioContextRef = useRef<AudioContext | null>(null)
  const analyserRef = useRef<AnalyserNode | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const chunksRef = useRef<Blob[]>([])
  const animationFrameRef = useRef<number | null>(null)

  // Check browser support on mount
  useEffect(() => {
    const checkSupport = () => {
      const hasMediaRecorder = typeof MediaRecorder !== 'undefined'
      const hasGetUserMedia = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia)
      const hasAudioContext = typeof AudioContext !== 'undefined' || typeof (window as any).webkitAudioContext !== 'undefined'
      
      setIsSupported(hasMediaRecorder && hasGetUserMedia && hasAudioContext)
      
      if (!hasMediaRecorder) {
        setError('MediaRecorder API not supported in this browser')
      } else if (!hasGetUserMedia) {
        setError('getUserMedia API not supported in this browser')
      } else if (!hasAudioContext) {
        setError('AudioContext API not supported in this browser')
      }
    }

    checkSupport()
  }, [])

  // Audio level monitoring
  const updateAudioLevel = useCallback(() => {
    if (!analyserRef.current) return

    const dataArray = new Uint8Array(analyserRef.current.frequencyBinCount)
    analyserRef.current.getByteFrequencyData(dataArray)
    
    // Calculate RMS (Root Mean Square) for audio level
    let sum = 0
    for (let i = 0; i < dataArray.length; i++) {
      sum += dataArray[i] * dataArray[i]
    }
    const rms = Math.sqrt(sum / dataArray.length)
    const level = Math.min(rms / 128, 1) // Normalize to 0-1
    
    setAudioLevel(level)
    
    if (isRecording) {
      animationFrameRef.current = requestAnimationFrame(updateAudioLevel)
    }
  }, [isRecording])

  // Start recording
  const startRecording = useCallback(async () => {
    if (!isSupported || disabled) return

    try {
      setError(null)
      
      // Request microphone access
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
          sampleRate: 16000 // Optimal for speech recognition
        }
      })
      
      streamRef.current = stream
      setPermissionStatus('granted')

      // Set up audio context for level monitoring
      const AudioContextClass = AudioContext || (window as any).webkitAudioContext
      audioContextRef.current = new AudioContextClass()
      analyserRef.current = audioContextRef.current.createAnalyser()
      
      const source = audioContextRef.current.createMediaStreamSource(stream)
      source.connect(analyserRef.current)
      
      analyserRef.current.fftSize = 256
      analyserRef.current.smoothingTimeConstant = 0.8

      // Set up MediaRecorder
      const mediaRecorder = new MediaRecorder(stream, {
        mimeType: MediaRecorder.isTypeSupported('audio/webm;codecs=opus') 
          ? 'audio/webm;codecs=opus' 
          : 'audio/webm'
      })
      
      mediaRecorderRef.current = mediaRecorder
      chunksRef.current = []

      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data)
        }
      }

      mediaRecorder.onstop = () => {
        const audioBlob = new Blob(chunksRef.current, { 
          type: mediaRecorder.mimeType || 'audio/webm' 
        })
        onAudioCapture(audioBlob)
        
        // Cleanup
        if (streamRef.current) {
          streamRef.current.getTracks().forEach(track => track.stop())
          streamRef.current = null
        }
        if (audioContextRef.current) {
          audioContextRef.current.close()
          audioContextRef.current = null
        }
        if (animationFrameRef.current) {
          cancelAnimationFrame(animationFrameRef.current)
          animationFrameRef.current = null
        }
        
        setAudioLevel(0)
      }

      mediaRecorder.onerror = (event) => {
        console.error('MediaRecorder error:', event)
        setError('Recording failed. Please try again.')
        stopRecording()
      }

      // Start recording
      mediaRecorder.start(100) // Collect data every 100ms
      onStartRecording()
      
      // Start audio level monitoring
      updateAudioLevel()
      
    } catch (err) {
      console.error('Failed to start recording:', err)
      
      if (err instanceof DOMException) {
        if (err.name === 'NotAllowedError') {
          setPermissionStatus('denied')
          setError('Microphone access denied. Please allow microphone access and try again.')
        } else if (err.name === 'NotFoundError') {
          setError('No microphone found. Please connect a microphone and try again.')
        } else {
          setError('Failed to access microphone. Please check your browser settings.')
        }
      } else {
        setError('An unexpected error occurred while starting recording.')
      }
    }
  }, [isSupported, disabled, onStartRecording, onAudioCapture, updateAudioLevel])

  // Stop recording
  const stopRecording = useCallback(() => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state === 'recording') {
      mediaRecorderRef.current.stop()
    }
    onStopRecording()
  }, [onStopRecording])

  // Handle button click
  const handleToggleRecording = useCallback(() => {
    if (isRecording) {
      stopRecording()
    } else {
      startRecording()
    }
  }, [isRecording, startRecording, stopRecording])

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (animationFrameRef.current) {
        cancelAnimationFrame(animationFrameRef.current)
      }
      if (streamRef.current) {
        streamRef.current.getTracks().forEach(track => track.stop())
      }
      if (audioContextRef.current) {
        audioContextRef.current.close()
      }
    }
  }, [])

  if (!isSupported) {
    return (
      <button
        disabled
        className={`px-4 py-2 bg-gray-300 text-gray-500 rounded-md cursor-not-allowed ${className}`}
        title="Audio recording not supported in this browser"
        aria-label="Audio recording not supported"
      >
        🎤
      </button>
    )
  }

  return (
    <div className="relative">
      <button
        type="button"
        onClick={handleToggleRecording}
        disabled={disabled}
        className={`
          relative px-4 py-2 rounded-md focus:outline-none focus:ring-2 focus:ring-offset-2 transition-all duration-200
          ${isRecording 
            ? 'bg-red-500 hover:bg-red-600 focus:ring-red-500 text-white animate-pulse' 
            : 'bg-blue-500 hover:bg-blue-600 focus:ring-blue-500 text-white'
          }
          ${disabled ? 'bg-gray-300 text-gray-500 cursor-not-allowed' : ''}
          ${className}
        `}
        title={isRecording ? 'Stop recording' : 'Start voice recording'}
        aria-label={isRecording ? 'Stop recording' : 'Start voice recording'}
        aria-pressed={isRecording}
      >
        {/* Microphone icon */}
        <span className="text-lg">
          {isRecording ? '⏹️' : '🎤'}
        </span>
        
        {/* Audio level indicator */}
        {isRecording && (
          <div 
            className="absolute inset-0 rounded-md border-2 border-white opacity-60"
            style={{
              transform: `scale(${1 + audioLevel * 0.2})`,
              transition: 'transform 0.1s ease-out'
            }}
          />
        )}
      </button>
      
      {/* Visual feedback for recording status */}
      {isRecording && (
        <div className="absolute -top-2 -right-2 w-4 h-4 bg-red-500 rounded-full animate-ping" />
      )}
      
      {/* Audio level bar */}
      {isRecording && (
        <div className="absolute -bottom-8 left-1/2 transform -translate-x-1/2 w-16 h-1 bg-gray-200 rounded-full overflow-hidden">
          <div 
            className="h-full bg-green-500 transition-all duration-100 ease-out"
            style={{ width: `${audioLevel * 100}%` }}
          />
        </div>
      )}
      
      {/* Error message */}
      {error && (
        <div className="absolute top-full mt-2 left-1/2 transform -translate-x-1/2 bg-red-500 text-white text-xs px-2 py-1 rounded whitespace-nowrap z-10">
          {error}
        </div>
      )}
      
      {/* Permission prompt */}
      {permissionStatus === 'denied' && (
        <div className="absolute top-full mt-2 left-1/2 transform -translate-x-1/2 bg-yellow-500 text-white text-xs px-2 py-1 rounded whitespace-nowrap z-10">
          Microphone access required
        </div>
      )}
    </div>
  )
}