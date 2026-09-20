from __future__ import annotations

import os
from pathlib import Path

import httpx


class OpenAITurkishTTS:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = "gpt-4o-mini-tts",
        voice: str = "marin",
        timeout_seconds: float = 120.0,
    ):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY is required for narration TTS.")
        self.model = model
        self.voice = voice
        self.timeout_seconds = timeout_seconds

    def synthesize(self, text: str, output_path: Path) -> Path:
        cleaned = " ".join(text.split())
        if not cleaned:
            raise ValueError("Narration text is empty.")
        if len(cleaned) > 4096:
            raise ValueError(
                "Narration exceeds the speech API's 4096-character input limit."
            )

        payload = {
            "model": self.model,
            "voice": self.voice,
            "input": cleaned,
            "instructions": (
                "Türkçe konuş. Doğal, güven veren ve merak uyandıran kısa belgesel "
                "anlatımı kullan. Hızlı ama anlaşılır konuş; aşırı reklam tonu, yapay "
                "coşku veya dramatik abartı kullanma."
            ),
            "response_format": "wav",
            "speed": 1.03,
        }

        with httpx.Client(timeout=self.timeout_seconds) as client:
            response = client.post(
                "https://api.openai.com/v1/audio/speech",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                raise RuntimeError(
                    f"OpenAI TTS failed with HTTP {response.status_code}: "
                    f"{response.text[:1000]}"
                ) from exc

        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(response.content)
        if output_path.stat().st_size == 0:
            raise RuntimeError("OpenAI TTS returned an empty audio file.")
        return output_path
