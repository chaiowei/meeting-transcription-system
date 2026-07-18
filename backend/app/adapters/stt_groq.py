from pathlib import Path

from groq import Groq

from app.adapters.stt_base import SttAdapter, SttSegment
from app.services.retry_utils import call_with_retry


class GroqSttAdapter(SttAdapter):
    def __init__(self, api_key: str):
        self.client = Groq(api_key=api_key)

    def transcribe(self, audio_path: Path, context_prompt: str = "") -> list[SttSegment]:
        with open(audio_path, "rb") as f:
            audio_bytes = f.read()
        result = call_with_retry(
            self.client.audio.transcriptions.create,
            file=(audio_path.name, audio_bytes),
            model="whisper-large-v3",
            response_format="verbose_json",
            prompt=context_prompt or None,
        )

        segments: list[SttSegment] = []
        for seg in result.segments:
            segments.append({
                "start": seg["start"],
                "end": seg["end"],
                "text": seg["text"].strip(),
            })
        return segments
