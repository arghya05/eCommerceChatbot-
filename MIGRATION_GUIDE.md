# Migration Guide: OpenRouter STT to AssemblyAI

This document outlines the changes made to migrate speech-to-text functionality from OpenRouter to AssemblyAI.

## Overview

The speech-to-text (STT) functionality has been migrated from OpenRouter's Google Gemini model to AssemblyAI for improved reliability and accuracy.

## Changes Made

### 1. Environment Variables

**Added:**
- `ASSEMBLYAI_KEY` - Your AssemblyAI API key

**Updated:**
- `.env.template` now includes AssemblyAI configuration
- OpenRouter is now used only for LLM functionality

### 2. New Service

**Created:**
- `backend/services/assemblyai_service.py` - New AssemblyAI service with retry logic
- `backend/tests/test_assemblyai_service.py` - Comprehensive test suite

### 3. Updated Files

**Backend Services:**
- `backend/routers/voice.py` - Updated to use AssemblyAI service
- `backend/services/__init__.py` - Added AssemblyAI service exports
- `backend/requirements.txt` - Added `assemblyai>=0.33.0` dependency

**Tests:**
- `backend/tests/test_voice_to_text.py` - Updated all tests to use AssemblyAI
- All test mocks now use AssemblyAI service and exceptions

**Documentation:**
- `README.md` - Updated AI services description
- `.kiro/specs/ecommerce-chatbot/requirements.md` - Updated STT requirements
- `.kiro/specs/ecommerce-chatbot/design.md` - Updated architecture diagrams
- `.kiro/specs/ecommerce-chatbot/tasks.md` - Updated task descriptions

### 4. Deprecated Features

**OpenRouter Service:**
- STT functionality marked as deprecated with warnings
- `speech_to_text` method still available but shows deprecation warning
- Recommended to use AssemblyAI service instead

## Migration Steps

### For New Installations

1. Add your AssemblyAI API key to `.env`:
   ```
   ASSEMBLYAI_KEY=your_assemblyai_api_key_here
   ```

2. Install dependencies:
   ```bash
   pip install -r backend/requirements.txt
   ```

3. The system will automatically use AssemblyAI for speech-to-text

### For Existing Installations

1. Update your `.env` file to include AssemblyAI key:
   ```
   ASSEMBLYAI_KEY=your_assemblyai_api_key_here
   ```

2. Update dependencies:
   ```bash
   pip install assemblyai>=0.33.0
   ```

3. Restart your application

## API Changes

### Voice-to-Text Endpoint

The `/api/voice-to-text` endpoint remains the same but now uses AssemblyAI internally:

- **URL:** `POST /api/voice-to-text`
- **Input:** Audio file (webm, mp3, wav, m4a, ogg, flac)
- **Output:** JSON with transcript
- **Behavior:** Improved accuracy and reliability with AssemblyAI

### Health Check

The health check endpoint now reports AssemblyAI status:

- **URL:** `GET /api/voice-to-text/health`
- **Output:** Includes `assemblyai_status` instead of `openrouter_status`

## Benefits of Migration

1. **Improved Accuracy:** AssemblyAI provides better speech recognition accuracy
2. **Better Format Support:** Native support for various audio formats
3. **Specialized Service:** Dedicated STT service vs. general-purpose LLM
4. **Reliability:** More stable and consistent transcription results
5. **Cost Efficiency:** Optimized pricing for speech-to-text workloads

## Backward Compatibility

- OpenRouter STT methods are deprecated but still functional
- Existing code will show deprecation warnings
- No breaking changes to public APIs
- Gradual migration path available

## Troubleshooting

### Common Issues

1. **Missing API Key:**
   - Error: "ASSEMBLYAI_KEY not configured"
   - Solution: Add your AssemblyAI API key to `.env`

2. **Service Not Available:**
   - Error: "AssemblyAI service not initialized"
   - Solution: Check API key and restart application

3. **Audio Format Issues:**
   - AssemblyAI supports: webm, mp3, wav, m4a, ogg, flac
   - Ensure your audio is in a supported format

### Getting AssemblyAI API Key

1. Sign up at [AssemblyAI](https://www.assemblyai.com/)
2. Navigate to your dashboard
3. Copy your API key
4. Add it to your `.env` file

## Testing

Run the test suite to verify the migration:

```bash
# Test AssemblyAI service
pytest backend/tests/test_assemblyai_service.py -v

# Test voice-to-text endpoint
pytest backend/tests/test_voice_to_text.py -v

# Test integration
pytest backend/tests/test_error_integration.py -v
```

## Support

If you encounter issues during migration:

1. Check the logs for detailed error messages
2. Verify your AssemblyAI API key is valid
3. Ensure all dependencies are installed
4. Review the test suite for examples

The migration maintains full backward compatibility while providing improved STT functionality through AssemblyAI.