# import os
# import base64
# import requests

# from dotenv import load_dotenv

# load_dotenv()

# def transcribe_audio_file(file_path):
#     api_key = os.getenv("OPENROUTER_API_KEY")
#     if not api_key:
#         raise Exception("Please set the OPENROUTER_API_KEY environment variable.")

#     # Read audio file and encode it to base64 (prefix with webm mime type)
#     with open(file_path, "rb") as f:
#         audio_data = f.read()
#     encoded_audio = "data:audio/webm;base64," + base64.b64encode(audio_data).decode("utf-8")

#     # Prepare request payload for OpenRouter Gemini 2.5 Flash Lite preview
#     url = "https://openrouter.ai/v1/chat/completions"
#     headers = {
#         "Authorization": f"Bearer {api_key}",
#         "Content-Type": "application/json"
#     }
#     payload = {
#         "model": "google/gemini-2.5-flash-lite-preview-06-17",
#         "messages": [
#             {   
#                 "role": "user",
#                 "content": [
#                     {"type": "text", "text": "Please transcribe the audio file."},
#                     {"type": "file", "file": {"file_data": encoded_audio}}
#                 ]
#             }
#         ]
#     }

#     # Send POST request
#     # response = requests.post(url, json=payload, headers=headers)
#     # response.raise_for_status()
#     # result = response.json()

#     response = requests.post(url, json=payload, headers=headers)
#     print(f"Status code: {response.status_code}")
#     print(f"Response text: {response.text}")
#     response.raise_for_status()  # Throws if status != 2xx
#     result = response.json()  # parse JSON only if above succeeds



#     # Extract the transcription text from the response
#     transcription = result['choices'][0]['message']['content']
#     return transcription

# if __name__ == "__main__":
#     audio_file_path = "/Users/malaya.mohapatra/POC/KiroeComChatbot/backend/audio_recordings/voice_20250909_150952_62db8acc.webm"  # update filename for webm
#     text = transcribe_audio_file(audio_file_path)
#     print("Transcription result:")
#     print(text)


# transcribe_openrouter_webm.py
# import os
# import base64
# import json
# import requests

# from dotenv import load_dotenv

# load_dotenv()

# OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY")  # Ensure this is set
# print("", OPENROUTER_KEY)
# API_URL = "https://openrouter.ai/api/v1/chat/completions"
# MODEL_NAME = "google/gemini-2.5-flash-lite-preview-06-17"

# def encode_audio_to_base64(path):
#     with open(path, "rb") as f:
#         return base64.b64encode(f.read()).decode("utf-8")

# def transcribe_webm(audio_path):
#     b64 = encode_audio_to_base64(audio_path)
#     # Use audio/webm as mime_type for WebM files
#     data_uri = f"data:audio/webm;base64,{b64}"

#     headers = {
#         "Authorization": f"Bearer {OPENROUTER_KEY}",
#         "Content-Type": "application/json",
#     }

#     body = {
#         "model": MODEL_NAME,
#         "messages": [
#             {
#                 "role": "user",
#                 "content": [
#                     {"type": "text", "text": "Please transcribe this WebM audio file."},
#                     {
#                         "type": "input_audio",
#                         "input_audio": {
#                             "data": data_uri,
#                             "mime_type": "audio/webm"
#                         },
#                     },
#                 ],
#             }
#         ],
#         "temperature": 0.0,
#     }

#     response = requests.post(API_URL, headers=headers, json=body, timeout=120)
#     response.raise_for_status()
#     result = response.json()
#     print(json.dumps(result, indent=2, ensure_ascii=False))

# if __name__ == "__main__":
#     audio_file = "/Users/malaya.mohapatra/POC/KiroeComChatbot/backend/audio_recordings/voice_20250909_150952_62db8acc.webm"
#     transcribe_webm(audio_file)

# transcribe_openrouter_webm_fixed.py
import os
import base64
import json
import requests

from dotenv import load_dotenv

load_dotenv()

OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY")

print("", OPENROUTER_KEY)

API_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL_NAME = "google/gemini-2.5-flash-lite-preview-06-17"

def encode_file_to_data_uri(path, mime="audio/webm"):
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return f"data:{mime};base64,{b64}"

def transcribe_webm(audio_path):
    data_uri = encode_file_to_data_uri(audio_path, mime="audio/webm")

#  print(data_uri)

    headers = {
        "Authorization": f"Bearer {OPENROUTER_KEY}",
        "Content-Type": "application/json",
    }

    body = {
        "model": MODEL_NAME,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Please transcribe the following audio (WebM)."},
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": data_uri,
                            "mime_type": "audio/webm"
                        }
                    }
                ]
            }
        ],
        "temperature": 0.0
    }

    r = requests.post(API_URL, headers=headers, json=body, timeout=120)
    r.raise_for_status()
    print(json.dumps(r.json(), indent=2, ensure_ascii=False))

if __name__ == "__main__":
    transcribe_webm("/Users/malaya.mohapatra/POC/KiroeComChatbot/backend/audio_recordings/voice_20250909_150952_62db8acc.webm")
