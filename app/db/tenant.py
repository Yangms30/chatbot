"""전화번호 → tenant + settings 조회."""

from __future__ import annotations

import logging

from app.db.client import supabase
from app.models.schemas import TenantInfo, TenantSettings, TenantWithSettings

logger = logging.getLogger(__name__)


async def get_tenant_by_twilio_number(twilio_number: str) -> TenantWithSettings | None:
    """Twilio 번호로 tenant 정보 + AI 설정을 한 번에 조회."""
    result = (
        supabase.table("tenants")
        .select("*, tenant_settings(*)")
        .eq("twilio_number", twilio_number)
        .eq("is_active", True)
        .single()
        .execute()
    )

    if not result.data:
        logger.warning("Tenant not found for number: %s", twilio_number)
        return None

    row = result.data
    settings_row = row.pop("tenant_settings", None)

    if not settings_row:
        logger.warning("Tenant settings not found for: %s", twilio_number)
        return None

    # tenant_settings는 1:1 관계이므로 리스트면 첫 번째 요소 사용
    if isinstance(settings_row, list):
        settings_row = settings_row[0] if settings_row else None
        if not settings_row:
            return None

    return TenantWithSettings(
        tenant=TenantInfo(**row),
        settings=TenantSettings(**settings_row),
    )
