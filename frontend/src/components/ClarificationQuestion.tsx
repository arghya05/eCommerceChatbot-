'use client'

import { useState } from 'react'
import { ClarificationQuestion as ClarificationQuestionType } from '@/types/chat'

interface ClarificationQuestionProps {
  clarification: ClarificationQuestionType
  onResponse: (response: string) => void
  disabled?: boolean
}

export default function ClarificationQuestion({ 
  clarification, 
  onResponse, 
  disabled = false 
}: ClarificationQuestionProps) {
  const [customResponse, setCustomResponse] = useState('')
  const [selectedOption, setSelectedOption] = useState<string | null>(null)

  const handleOptionClick = (option: string) => {
    setSelectedOption(option)
    onResponse(option)
  }

  const handleCustomSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (customResponse.trim()) {
      onResponse(customResponse.trim())
      setCustomResponse('')
    }
  }

  return (
    <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 mt-2">
      <div className="flex items-start space-x-2 mb-3">
        <div className="w-6 h-6 bg-blue-500 rounded-full flex items-center justify-center flex-shrink-0 mt-0.5">
          <span className="text-white text-sm">?</span>
        </div>
        <div className="flex-1">
          <p className="text-blue-800 font-medium mb-3">{clarification.question}</p>
          
          {/* Quick response options */}
          {clarification.options && clarification.options.length > 0 && (
            <div className="space-y-2 mb-4">
              <p className="text-sm text-blue-600 font-medium">Quick responses:</p>
              <div className="flex flex-wrap gap-2">
                {clarification.options.map((option, index) => (
                  <button
                    key={index}
                    onClick={() => handleOptionClick(option)}
                    disabled={disabled}
                    className={`px-3 py-1.5 text-sm rounded-full border transition-colors ${
                      selectedOption === option
                        ? 'bg-blue-500 text-white border-blue-500'
                        : 'bg-white text-blue-700 border-blue-300 hover:bg-blue-100'
                    } disabled:opacity-50 disabled:cursor-not-allowed`}
                  >
                    {option}
                  </button>
                ))}
              </div>
            </div>
          )}
          
          {/* Custom response input */}
          <form onSubmit={handleCustomSubmit} className="flex space-x-2">
            <input
              type="text"
              value={customResponse}
              onChange={(e) => setCustomResponse(e.target.value)}
              placeholder="Or type your own response..."
              disabled={disabled}
              className="flex-1 px-3 py-2 text-sm border border-blue-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent disabled:bg-gray-100 disabled:cursor-not-allowed text-gray-900 placeholder-gray-500"
            />
            <button
              type="submit"
              disabled={!customResponse.trim() || disabled}
              className="px-4 py-2 text-sm bg-blue-500 text-white rounded-md hover:bg-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:bg-gray-300 disabled:cursor-not-allowed"
            >
              Send
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}