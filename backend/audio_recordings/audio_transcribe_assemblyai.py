import assemblyai as aai
import os
from dotenv import load_dotenv

load_dotenv()

# Replace with your AssemblyAI API key
ASSEMBLYAI_KEY = os.getenv("ASSEMBLYAI_KEY")

def transcribe_audio(file_path):
    """
    Transcribe audio file using AssemblyAI.
    
    Args:
        file_path: Path to the audio file
        
    Returns:
        Transcribed text
    """
    if not ASSEMBLYAI_KEY:
        raise ValueError("ASSEMBLYAI_KEY environment variable not set")
    
    aai.settings.api_key = ASSEMBLYAI_KEY
    transcriber = aai.Transcriber()

    # Transcribe the local audio file, AssemblyAI supports webm format
    transcript = transcriber.transcribe(file_path)
    
    if transcript.error:
        raise Exception(f"Transcription failed: {transcript.error}")
    
    print("Transcription result:")
    print(transcript.text)
    return transcript.text

if __name__ == "__main__":
    # Example usage - replace with your audio file path
    import sys
    if len(sys.argv) > 1:
        audio_file_path = sys.argv[1]
        transcribe_audio(audio_file_path)
    else:
        print("Usage: python audio_transcribe_assemblyai.py <audio_file_path>")
        print("Example: python audio_transcribe_assemblyai.py voice_recording.webm")
