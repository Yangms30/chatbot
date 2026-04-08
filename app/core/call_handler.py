"""통화 메인 루프 — Twilio WebSocket ↔ STT ↔ Agent ↔ TTS 파이프라인."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from uuid import UUID

from fastapi import WebSocket

from app.core.agent import VoiceAgent
from app.core.stt import DeepgramSTT
from app.core.tts import ElevenLabsTTS
from app.db.tenant import get_tenant_by_twilio_number
from app.models.schemas import CallLogCreate, TenantWithSettings
from app.services.notification import send_notification
from app.services.summarizer import summarize_call

logger = logging.getLogger(__name__)


async def handle_call(websocket: WebSocket) -> None:
    """Twilio Media Streams WebSocket 메인 루프."""

    stream_sid: str | None = None
    call_sid: str | None = None
    tenant_data: TenantWithSettings | None = None
    agent: VoiceAgent | None = None
    tts = ElevenLabsTTS()
    stt: DeepgramSTT | None = None
    transcript_buffer: list[str] = []
    start_time = time.time()

    # Agent 응답 처리 큐
    agent_queue: asyncio.Queue[str] = asyncio.Queue()

    async def on_transcript(text: str, is_final: bool) -> None:
        """STT 콜백 — 발화 완료 시 Agent 큐에 추가."""
        if is_final and text:
            logger.info("STT final: %s", text)
            transcript_buffer.append(f"고객: {text}")
            await agent_queue.put(text)

    async def agent_tts_loop() -> None:
        """Agent 응답 생성 → TTS → Twilio 전송 루프."""
        while True:
            user_text = await agent_queue.get()
            if user_text is None:  # 종료 신호
                break

            if agent is None:
                continue

            try:
                response_text = await agent.respond(user_text)
                logger.info("Agent: %s", response_text)
                transcript_buffer.append(f"AI: {response_text}")

                # TTS → Twilio 전송
                async for audio_chunk in tts.synthesize(response_text):
                    audio_b64 = base64.b64encode(audio_chunk).decode("ascii")
                    media_msg = {
                        "event": "media",
                        "streamSid": stream_sid,
                        "media": {"payload": audio_b64},
                    }
                    await websocket.send_json(media_msg)

                # TTS 재생 완료 마크
                mark_msg = {
                    "event": "mark",
                    "streamSid": stream_sid,
                    "mark": {"name": "response_end"},
                }
                await websocket.send_json(mark_msg)

            except Exception:
                logger.exception("Agent/TTS error")

    # Agent-TTS 루프를 백그라운드 태스크로 시작
    agent_task = asyncio.create_task(agent_tts_loop())

    try:
        async for raw_message in websocket.iter_text():
            message = json.loads(raw_message)
            event = message.get("event")

            if event == "start":
                # 통화 시작 — 메타 정보 추출 + 설정 로드
                start_data = message.get("start", {})
                stream_sid = start_data.get("streamSid")
                call_sid = start_data.get("callSid")
                custom_params = start_data.get("customParameters", {})
                tenant_id = custom_params.get("tenant_id")

                logger.info("Call started: callSid=%s, tenant_id=%s", call_sid, tenant_id)

                if tenant_id:
                    # tenant_id로 직접 조회하지 않고, 이미 webhook에서 조회한 데이터 활용
                    # 여기서는 tenant_id로 DB 재조회 (WebSocket은 별도 연결이므로)
                    from app.db.client import supabase

                    result = (
                        supabase.table("tenants")
                        .select("*, tenant_settings(*)")
                        .eq("id", tenant_id)
                        .eq("is_active", True)
                        .single()
                        .execute()
                    )

                    if result.data:
                        from app.models.schemas import TenantInfo, TenantSettings

                        row = result.data
                        settings_row = row.pop("tenant_settings", None)
                        if isinstance(settings_row, list) and settings_row:
                            settings_row = settings_row[0]
                        if settings_row:
                            tenant_data = TenantWithSettings(
                                tenant=TenantInfo(**row),
                                settings=TenantSettings(**settings_row),
                            )

                if tenant_data:
                    agent = VoiceAgent(
                        tenant_id=tenant_data.tenant.id,
                        tenant_settings=tenant_data.settings,
                        region=tenant_data.settings.region,
                    )

                    # STT 시작
                    stt = DeepgramSTT(on_transcript=on_transcript)
                    await stt.start()

                    # 인사 메시지 전송
                    greeting = f"안녕하세요, {tenant_data.tenant.business_name}입니다. 무엇을 도와드릴까요?"
                    async for audio_chunk in tts.synthesize(greeting):
                        audio_b64 = base64.b64encode(audio_chunk).decode("ascii")
                        media_msg = {
                            "event": "media",
                            "streamSid": stream_sid,
                            "media": {"payload": audio_b64},
                        }
                        await websocket.send_json(media_msg)
                    transcript_buffer.append(f"AI: {greeting}")

            elif event == "media":
                # 오디오 청크 수신 → STT로 전달
                if stt:
                    payload = message.get("media", {}).get("payload", "")
                    audio_bytes = base64.b64decode(payload)
                    await stt.send_audio(audio_bytes)

            elif event == "stop":
                # 통화 종료
                logger.info("Call stopped: callSid=%s", call_sid)
                break

    except Exception:
        logger.exception("WebSocket error")
    finally:
        # 정리
        await agent_queue.put(None)  # Agent 루프 종료 신호
        agent_task.cancel()

        if stt:
            await stt.stop()
        await tts.close()

        # 통화 기록 저장 + 알림 발송
        duration_min = (time.time() - start_time) / 60.0
        if tenant_data and transcript_buffer:
            await _finalize_call(
                tenant_data=tenant_data,
                call_sid=call_sid,
                transcript_buffer=transcript_buffer,
                duration_min=duration_min,
                escalated=agent.escalated if agent else False,
                escalation_reason=agent.escalation_reason if agent else None,
            )


async def _finalize_call(
    tenant_data: TenantWithSettings,
    call_sid: str | None,
    transcript_buffer: list[str],
    duration_min: float,
    escalated: bool,
    escalation_reason: str | None,
) -> None:
    """통화 종료 후 기록 저장 + 카카오 알림톡 발송."""
    try:
        full_transcript = "\n".join(transcript_buffer)
        summary = await summarize_call(full_transcript)

        from app.db.client import supabase

        call_log = CallLogCreate(
            tenant_id=tenant_data.tenant.id,
            twilio_call_sid=call_sid,
            duration_min=round(duration_min, 2),
            transcript=full_transcript,
            summary=summary,
            escalated=escalated,
            escalation_reason=escalation_reason,
        )

        supabase.table("call_logs").insert(
            call_log.model_dump(mode="json")
        ).execute()

        # 카카오 알림톡 발송
        if tenant_data.tenant.kakao_user_id:
            from app.models.schemas import NotificationPayload

            await send_notification(
                kakao_user_id=tenant_data.tenant.kakao_user_id,
                payload=NotificationPayload(
                    caller_phone="비공개",
                    summary=summary or "통화 요약 없음",
                    escalated=escalated,
                    duration_min=round(duration_min, 2),
                ),
            )

    except Exception:
        logger.exception("Failed to finalize call")
