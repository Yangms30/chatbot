import logging

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response

from app.config import settings
from app.core.call_handler import handle_call
from app.db.tenant import get_tenant_by_twilio_number

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/voice")
async def twilio_voice_webhook(request: Request):
    """Twilio 전화 수신 시 TwiML 반환 — WebSocket 스트리밍 지시."""
    form = await request.form()
    to_number = form.get("To", "")

    tenant_data = await get_tenant_by_twilio_number(to_number)

    if tenant_data is None:
        logger.warning("Unknown Twilio number: %s", to_number)
        twiml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<Response>"
            "<Say language=\"ko-KR\">죄송합니다. 현재 서비스를 이용할 수 없습니다.</Say>"
            "</Response>"
        )
        return Response(content=twiml, media_type="application/xml")

    tenant_id = str(tenant_data.tenant.id)
    stream_url = f"wss://{settings.base_url.replace('https://', '').replace('http://', '')}/twilio/stream"

    twiml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        "<Connect>"
        f'<Stream url="{stream_url}">'
        f'<Parameter name="tenant_id" value="{tenant_id}"/>'
        "</Stream>"
        "</Connect>"
        "</Response>"
    )
    return Response(content=twiml, media_type="application/xml")


@router.websocket("/stream")
async def twilio_stream(websocket: WebSocket):
    """Twilio Media Streams WebSocket — 오디오 스트리밍 처리."""
    await websocket.accept()
    try:
        await handle_call(websocket)
    except WebSocketDisconnect:
        logger.info("Twilio WebSocket disconnected")
    except Exception:
        logger.exception("Error in Twilio stream")
