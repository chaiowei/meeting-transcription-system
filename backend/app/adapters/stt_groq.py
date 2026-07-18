from pathlib import Path

from groq import Groq

from app.adapters.stt_base import SttAdapter, SttSegment


class GroqSttAdapter(SttAdapter):
    def __init__(self, api_key: str):
        self.client = Groq(api_key=api_key)

    def transcribe(self, audio_path: Path, context_prompt: str = "") -> list[SttSegment]:
        with open(audio_path, "rb") as f:
            result = self.client.audio.transcriptions.create(
                file=(audio_path.name, f.read()),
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
