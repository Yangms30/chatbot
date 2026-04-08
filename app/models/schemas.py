from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class TenantInfo(BaseModel):
    id: UUID
    business_type: str
    business_name: str
    owner_name: str
    twilio_number: str
    contact_phone: str
    kakao_user_id: str | None = None
    plan: str = "basic"
    is_active: bool = True


class TenantSettings(BaseModel):
    system_prompt: str
    tone: str = "친근하고 전문적"
    no_result_message: str = "죄송해요, 지금 조건에 맞는 매물이 없어요. 조건을 조금 바꿔볼까요?"
    region: str | None = None
    available_hours: dict[str, str] = {}
    escalation_keywords: list[str] = ["계약금", "특약", "법적", "소송"]
    max_retry_count: int = 3


class TenantWithSettings(BaseModel):
    tenant: TenantInfo
    settings: TenantSettings


class ListingResult(BaseModel):
    id: UUID
    address: str
    area_m2: float | None = None
    floor: int | None = None
    deposit: int | None = None
    monthly_rent: int | None = None
    description: str | None = None
    distance_m: float | None = None


class CallLogCreate(BaseModel):
    tenant_id: UUID
    caller_phone: str | None = None
    twilio_call_sid: str | None = None
    duration_min: float | None = None
    transcript: str | None = None
    summary: str | None = None
    intent: str | None = None
    slots_extracted: dict[str, Any] = {}
    cost_breakdown: dict[str, Any] = {}
    total_cost_usd: float | None = None
    escalated: bool = False
    escalation_reason: str | None = None
    notification_sent: bool = False


class NotificationPayload(BaseModel):
    caller_phone: str
    summary: str
    escalated: bool = False
    duration_min: float | None = None
