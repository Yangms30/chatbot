"""Claude AI Agent — tool_use로 DB 조회, 에스컬레이션 감지."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from uuid import UUID

import anthropic

from app.config import settings
from app.db.listings import search_listings
from app.models.schemas import TenantSettings

logger = logging.getLogger(__name__)

TOOLS = [
    {
        "name": "search_listings",
        "description": (
            "매물을 검색합니다. 고객이 원하는 조건(거래유형, 보증금, 월세, 면적, 위치)으로 "
            "매물 목록을 조회합니다."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "deal_type": {
                    "type": "string",
                    "enum": ["jeonse", "monthly", "sale"],
                    "description": "거래 유형: jeonse(전세), monthly(월세), sale(매매)",
                },
                "deposit_max": {
                    "type": "integer",
                    "description": "최대 보증금 (원 단위, 예: 5천만원 = 50000000)",
                },
                "monthly_max": {
                    "type": "integer",
                    "description": "최대 월세 (원 단위, 예: 150만원 = 1500000)",
                },
                "area_min_m2": {
                    "type": "number",
                    "description": "최소 면적 (m², 예: 33평 ≈ 109m²)",
                },
                "location_hint": {
                    "type": "string",
                    "description": "위치 힌트 (예: '역세권', '학세권', '강남역 근처')",
                },
            },
            "required": [],
        },
    },
    {
        "name": "create_visit_appointment",
        "description": "매물 방문 예약을 생성합니다. 고객이 방문을 원할 때 사용합니다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "방문 희망 날짜 (예: '2024-03-15')",
                },
                "time": {
                    "type": "string",
                    "description": "방문 희망 시간 (예: '14:00')",
                },
                "name": {
                    "type": "string",
                    "description": "고객 이름",
                },
                "phone": {
                    "type": "string",
                    "description": "고객 연락처",
                },
            },
            "required": ["date", "time"],
        },
    },
]

COMMON_INSTRUCTIONS = """
[절대 하면 안 되는 말]
- 집값 상승/수익 보장 관련 표현
- 계약 조건에 대한 단정적 발언
- 법률 해석이나 법적 조언

[에스컬레이션 기준]
다음 상황에서는 반드시 [ESCALATE] 태그를 응답 앞에 붙이세요:
- 계약금, 특약사항, 법적 문제 질문
- 에스컬레이션 키워드 포함
- 동일한 질문을 반복

지금은 전화 통화 중입니다. 응답은 짧고 자연스럽게, 한 번에 2~3개 정보만 전달하세요.
숫자는 "2억 8천", "45만원" 처럼 말하기 쉽게 표현하세요.
"""


def _build_system_prompt(tenant_settings: TenantSettings) -> str:
    now = datetime.now().strftime("%Y년 %m월 %d일 %H:%M")
    keywords_str = ", ".join(tenant_settings.escalation_keywords)

    return f"""{tenant_settings.system_prompt}

응대 스타일: {tenant_settings.tone}

{COMMON_INSTRUCTIONS}

에스컬레이션 키워드: {keywords_str}
최대 반복 횟수: {tenant_settings.max_retry_count}회

[매물 없을 때]
"{tenant_settings.no_result_message}"

현재 시각: {now}
"""


class VoiceAgent:
    """전화 통화용 Claude AI Agent."""

    def __init__(
        self,
        tenant_id: UUID,
        tenant_settings: TenantSettings,
        region: str | None = None,
    ) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        self._tenant_id = tenant_id
        self._region = region
        self._system_prompt = _build_system_prompt(tenant_settings)
        self._messages: list[dict] = []
        self._escalated = False
        self._escalation_reason: str | None = None

    @property
    def escalated(self) -> bool:
        return self._escalated

    @property
    def escalation_reason(self) -> str | None:
        return self._escalation_reason

    @property
    def messages(self) -> list[dict]:
        return self._messages

    async def respond(self, user_text: str) -> str:
        """사용자 발화에 대한 AI 응답 생성. tool_use 자동 처리."""
        self._messages.append({"role": "user", "content": user_text})

        response = await self._client.messages.create(
            model="claude-sonnet-4-5-20250514",
            max_tokens=300,
            system=self._system_prompt,
            tools=TOOLS,
            messages=self._messages,
        )

        # tool_use 루프 처리
        while response.stop_reason == "tool_use":
            assistant_content = response.content
            self._messages.append({"role": "assistant", "content": assistant_content})

            tool_results = []
            for block in assistant_content:
                if block.type == "tool_use":
                    result = await self._execute_tool(block.name, block.input)
                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps(result, ensure_ascii=False),
                        }
                    )

            self._messages.append({"role": "user", "content": tool_results})

            response = await self._client.messages.create(
                model="claude-sonnet-4-5-20250514",
                max_tokens=300,
                system=self._system_prompt,
                tools=TOOLS,
                messages=self._messages,
            )

        # 최종 텍스트 응답 추출
        assistant_text = ""
        for block in response.content:
            if hasattr(block, "text"):
                assistant_text += block.text

        self._messages.append({"role": "assistant", "content": response.content})

        # 에스컬레이션 감지
        if "[ESCALATE]" in assistant_text:
            self._escalated = True
            self._escalation_reason = assistant_text
            assistant_text = assistant_text.replace("[ESCALATE]", "").strip()

        return assistant_text

    async def _execute_tool(self, tool_name: str, tool_input: dict) -> dict:
        """Agent tool call 실행."""
        if tool_name == "search_listings":
            results = await search_listings(
                tenant_id=self._tenant_id,
                deal_type=tool_input.get("deal_type"),
                deposit_max=tool_input.get("deposit_max"),
                monthly_max=tool_input.get("monthly_max"),
                area_min_m2=tool_input.get("area_min_m2"),
                location_hint=tool_input.get("location_hint"),
                region=self._region,
            )
            if not results:
                return {"results": [], "message": "조건에 맞는 매물이 없습니다."}
            return {
                "results": [r.model_dump(mode="json") for r in results],
                "count": len(results),
            }

        elif tool_name == "create_visit_appointment":
            # TODO: MVP에서는 call_logs에 메모로 저장
            return {
                "success": True,
                "message": f"방문 예약이 접수되었습니다: {tool_input.get('date')} {tool_input.get('time')}",
            }

        return {"error": f"Unknown tool: {tool_name}"}
