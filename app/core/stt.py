"""Deepgram 스트리밍 STT 클라이언트 (SDK v6)."""

from __future__ import annotations

import asyncio
import logging
from typing import Callable

from deepgram import AsyncDeepgramClient
from deepgram.core.events import EventType

from app.config import settings

logger = logging.getLogger(__name__)


class DeepgramSTT:
    """Deepgram WebSocket 스트리밍 STT.

    사용법:
        stt = DeepgramSTT(on_transcript=callback)
        await stt.start()
        await stt.send_audio(audio_bytes)  # mulaw 8kHz 청크
        await stt.stop()
    """

    def __init__(self, on_transcript: Callable[[str, bool], None]) -> None:
        """
        Args:
            on_transcript: 콜백(text, is_final). is_final=True일 때 발화 완료.
        """
        self._client = AsyncDeepgramClient(api_key=settings.deepgram_api_key)
        self._on_transcript = on_transcript
        self._ws = None
        self._listen_task: asyncio.Task | None = None

    async def start(self) -> None:
        self._ws = await self._client.listen.v1.connect(
            model="nova-2",
            language="ko",
            encoding="mulaw",
            sample_rate=8000,
            interim_results=True,
            endpointing="300ms",
            punctuate=True,
        ).__aenter__()

        self._ws.on(EventType.MESSAGE, self._handle_message)
        self._ws.on(EventType.ERROR, self._handle_error)

        self._listen_task = asyncio.create_task(self._ws.start_listening())
        logger.info("Deepgram STT started")

    def _handle_message(self, data) -> None:
        # ListenV1Results has channel.alternatives[].transcript and is_final
        if not hasattr(data, "channel"):
            return

        alternatives = data.channel.alternatives
        if not alternatives:
            return

        transcript = alternatives[0].transcript.strip()
        if not transcript:
            return

        is_final = getattr(data, "is_final", False)
        self._on_transcript(transcript, is_final)

    def _handle_error(self, data) -> None:
        logger.error("Deepgram error: %s", data)

    async def send_audio(self, audio_bytes: bytes) -> None:
        if self._ws:
            await self._ws.send_media(audio_bytes)

    async def stop(self) -> None:
        if self._ws:
            try:
                await self._ws.send_close_stream()
                await self._ws.__aexit__(None, None, None)
            except Exception:
                logger.debug("Deepgram close error (ignored)")
            if self._listen_task:
                self._listen_task.cancel()
            logger.info("Deepgram STT stopped")
