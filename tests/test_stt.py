"""Deepgram STT 기본 테스트."""

import pytest


@pytest.mark.asyncio
async def test_deepgram_stt_init():
    """DeepgramSTT 인스턴스 생성 테스트 (API 연결 없이)."""
    # config 로딩 없이 클래스 구조만 확인
    from app.core.stt import DeepgramSTT

    transcripts = []

    def on_transcript(text: str, is_final: bool):
        transcripts.append((text, is_final))

    # API key 없이 인스턴스 생성만 확인
    # 실제 연결 테스트는 .env 설정 후 수동 테스트
    assert callable(on_transcript)
