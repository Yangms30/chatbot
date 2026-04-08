"""카카오 알림톡 발송."""

from __future__ import annotations

import logging

import httpx

from app.config import settings
from app.models.schemas import NotificationPayload

logger = logging.getLogger(__name__)

ALIMTALK_URL = "https://kakaoapi.aligo.in/akv10/alimtalk/send/"


async def send_notification(
    kakao_user_id: str,
    payload: NotificationPayload,
) -> bool:
    """통화 종료 후 사업주에게 카카오 알림톡 발송."""

    if not settings.kakao_api_key:
        logger.info("Kakao not configured, skipping alimtalk")
        return False

    escalation_text = " [긴급 에스컬레이션]" if payload.escalated else ""
    duration_text = f"{payload.duration_min:.1f}분" if payload.duration_min else "알 수 없음"

    body = {
        "apikey": settings.kakao_api_key,
        "userid": settings.kakao_sender_key,
        "senderkey": settings.kakao_sender_key,
        "tpl_code": settings.kakao_template_code,
        "sender": "voice-platform",
        "receiver_1": kakao_user_id,
        "subject_1": f"AI 상담 알림{escalation_text}",
        "message_1": (
            f"📞 AI 상담 알림{escalation_text}\n"
            f"발신: {payload.caller_phone}\n"
            f"통화시간: {duration_text}\n"
            f"\n"
            f"[요약]\n"
            f"{payload.summary}"
        ),
    }

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(ALIMTALK_URL, data=body, timeout=10.0)
            resp.raise_for_status()
            result = resp.json()

        if result.get("code") == 0:
            logger.info("Alimtalk sent successfully to %s", kakao_user_id)
            return True
        else:
            logger.warning("Alimtalk failed: %s", result)
            return False

    except Exception:
        logger.exception("Failed to send alimtalk")
        return False
