"""ElevenLabs 스트리밍 TTS 클라이언트."""

from __future__ import annotations

import logging
from typing import AsyncIterator

from elevenlabs import AsyncElevenLabs

from app.config import settings

logger = logging.getLogger(__name__)


class ElevenLabsTTS:
    """ElevenLabs 스트리밍 TTS.

    output_format="ulaw_8000" → Twilio mulaw 8kHz에 직접 대응, 변환 불필요.
    """

    def __init__(self) -> None:
        self._client = AsyncElevenLabs(api_key=settings.elevenlabs_api_key)

    async def synthesize(self, text: str) -> AsyncIterator[bytes]:
        """텍스트 → mulaw 8kHz 오디오 청크 스트리밍.

        Yields:
            bytes: mulaw 8kHz 오디오 청크 (base64 인코딩 전 raw bytes)
        """
        audio_stream = self._client.text_to_speech.convert_as_stream(
            voice_id=settings.elevenlabs_voice_id,
            text=text,
            model_id="eleven_turbo_v2_5",
            output_format="ulaw_8000",
        )

        async for chunk in audio_stream:
            if chunk:
                yield chunk

    async def close(self) -> None:
        await self._client.close()
