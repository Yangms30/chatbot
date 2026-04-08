"""Claude로 통화 요약 생성."""

from __future__ import annotations

import logging

import anthropic

from app.config import settings

logger = logging.getLogger(__name__)

SUMMARY_PROMPT = """아래 통화 녹취록을 2~3줄로 요약해주세요.
포함할 내용: 고객 요구사항, 검색한 매물 조건, 주요 결과, 후속 조치 필요 여부.

녹취록:
{transcript}
"""


async def summarize_call(transcript: str) -> str | None:
    """통화 녹취록을 Claude로 요약."""
    if not transcript.strip():
        return None

    try:
        client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        response = await client.messages.create(
            model="claude-sonnet-4-5-20250514",
            max_tokens=200,
            messages=[
                {
                    "role": "user",
                    "content": SUMMARY_PROMPT.format(transcript=transcript),
                }
            ],
        )
        return response.content[0].text
    except Exception:
        logger.exception("Failed to summarize call")
        return None
