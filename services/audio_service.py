# services/audio_service.py
from gtts import gTTS
import os

def text_to_audio(summary: str):
    """Converts the medical summary into an audio (MP3) file."""
    os.makedirs("summaries", exist_ok=True)
    audio_file = "summaries/summary.mp3"
    tts = gTTS(summary)
    tts.save(audio_file)
    return audio_file
