# AI Voice Consultation Platform — Build Guide

> Claude Code에게: 이 문서를 읽고 아래 명세대로 구현을 시작해줘.
> 질문이 생기면 구현하면서 TODO 주석으로 남기고 계속 진행해.

---

## 1. 프로젝트 개요

### 무엇을 만드는가

소규모 사업자(파일럿: 공인중개사)가 부재 중에 놓치는 전화를 AI가 대신 받아,
사업자 고유 DB 기반으로 24시간 자동 음성 상담을 제공하는 플랫폼.

**핵심 흐름:**
```
고객 전화 → Twilio 수신 → STT(Deepgram) → AI Agent → TTS(ElevenLabs) → 고객에게 재생
                                                  ↕
                                        비즈니스 DB 조회 (매물 검색 등)
                                                  ↓
                                    통화 종료 → 사업주에게 카카오 알림톡
```

### 구현 범위 (MVP)

- ✅ Twilio WebSocket 전화 수신 서버
- ✅ Deepgram 스트리밍 STT
- ✅ ElevenLabs 스트리밍 TTS
- ✅ AI Agent 연동 (Anthropic Claude API)
- ✅ 비즈니스 DB (Supabase) — 매물 검색 API
- ✅ 멀티테넌트 — 전화번호로 사업자 라우팅
- ✅ 통화 종료 후 카카오 알림톡 발송
- ⬜ 카카오톡 매물 등록 파이프라인 (MVP 이후)
- ⬜ 관리 대시보드 (MVP 이후)

---

## 2. 기술 스택

| 레이어 | 기술 | 비고 |
|---|---|---|
| 백엔드 | **FastAPI** (Python 3.11+) | 비동기 WebSocket 필수 |
| 전화 | **Twilio Media Streams** | WebSocket으로 오디오 스트리밍 |
| STT | **Deepgram** Nova-2 | 스트리밍, 한국어 |
| TTS | **ElevenLabs** | 스트리밍, 한국어 |
| AI Agent | **Anthropic Claude** API | claude-sonnet-4-5 |
| DB | **Supabase** (PostgreSQL + PostGIS) | RLS 필수 |
| 패키지 관리 | **uv** | pip 대신 사용 |

---

## 3. 프로젝트 디렉토리 구조

아래 구조대로 파일을 생성해줘.

```
voice-platform/
├── .env.example
├── .gitignore
├── pyproject.toml
├── README.md
│
├── app/
│   ├── __init__.py
│   ├── main.py                  # FastAPI 앱 진입점
│   ├── config.py                # 환경변수 로딩 (pydantic-settings)
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   ├── twilio_webhook.py    # Twilio 웹훅 엔드포인트
│   │   └── health.py           # 헬스체크
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── call_handler.py      # 통화 메인 로직 (WebSocket 루프)
│   │   ├── stt.py               # Deepgram STT 클라이언트
│   │   ├── tts.py               # ElevenLabs TTS 클라이언트
│   │   └── agent.py             # Claude Agent (tool call 포함)
│   │
│   ├── db/
│   │   ├── __init__.py
│   │   ├── client.py            # Supabase 클라이언트
│   │   ├── tenant.py            # 테넌트 조회 (번호 → tenant_id)
│   │   └── listings.py          # 매물 검색 쿼리
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   ├── notification.py      # 카카오 알림톡 발송
│   │   └── summarizer.py        # 통화 요약 생성
│   │
│   └── models/
│       ├── __init__.py
│       └── schemas.py           # Pydantic 모델
│
├── supabase/
│   └── migrations/
│       ├── 001_create_tables.sql
│       ├── 002_rls_policies.sql
│       ├── 003_indexes.sql
│       └── 004_functions.sql
│
└── tests/
    ├── __init__.py
    ├── test_stt.py
    └── test_listings.py
```

---

## 4. 환경변수 (.env.example)

```bash
# Twilio
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# Deepgram
DEEPGRAM_API_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# ElevenLabs
ELEVENLABS_API_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
ELEVENLABS_VOICE_ID=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx   # 한국어 음성 ID

# Anthropic
ANTHROPIC_API_KEY=sk-ant-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# Supabase
SUPABASE_URL=https://xxxxxxxxxx.supabase.co
SUPABASE_SERVICE_ROLE_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx  # RLS 우회용 (서버 전용)

# Kakao (알림톡)
KAKAO_API_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
KAKAO_SENDER_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
KAKAO_TEMPLATE_CODE=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# App
APP_HOST=0.0.0.0
APP_PORT=8000
BASE_URL=https://your-domain.com   # Twilio 웹훅 URL (ngrok 개발시)
```

---

## 5. DB 스키마 (Supabase)

### 001_create_tables.sql

```sql
-- PostGIS 확장 활성화
CREATE EXTENSION IF NOT EXISTS postgis;

-- 사업자 계정
CREATE TABLE tenants (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  business_type   TEXT NOT NULL DEFAULT 'realtor',  -- 'realtor'|'hospital'|'salon'
  business_name   TEXT NOT NULL,
  owner_name      TEXT NOT NULL,
  twilio_number   TEXT UNIQUE NOT NULL,   -- 고객이 전화하는 번호 (라우팅 기준)
  contact_phone   TEXT NOT NULL,          -- 사업주 실제 연락처
  kakao_user_id   TEXT,                   -- 알림톡 수신 ID
  plan            TEXT DEFAULT 'basic',   -- 'basic'|'pro'|'enterprise'
  is_active       BOOLEAN DEFAULT TRUE,
  created_at      TIMESTAMPTZ DEFAULT NOW(),
  updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- 사업자별 AI 설정
CREATE TABLE tenant_settings (
  id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id             UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  system_prompt         TEXT NOT NULL,
  tone                  TEXT DEFAULT '친근하고 전문적',
  no_result_message     TEXT DEFAULT '죄송해요, 지금 조건에 맞는 매물이 없어요. 조건을 조금 바꿔볼까요?',
  region                TEXT,                  -- 주요 영업 지역
  available_hours       JSONB DEFAULT '{}',    -- {"mon":"09:00-18:00", "sat":"10:00-15:00"}
  escalation_keywords   TEXT[] DEFAULT ARRAY['계약금','특약','법적','소송'],
  max_retry_count       INT DEFAULT 3,
  created_at            TIMESTAMPTZ DEFAULT NOW(),
  updated_at            TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE (tenant_id)
);

-- 매물 (공인중개사 파일럿)
CREATE TABLE listings (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id       UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  type            TEXT NOT NULL,    -- 'apartment'|'villa'|'officetel'|'commercial'
  deal_type       TEXT NOT NULL,    -- 'jeonse'|'monthly'|'sale'
  status          TEXT DEFAULT 'active',  -- 'active'|'reserved'|'closed'
  deposit         BIGINT,
  monthly_rent    BIGINT,
  sale_price      BIGINT,
  maintenance_fee INT,
  address         TEXT NOT NULL,
  address_detail  TEXT,
  lat             NUMERIC(10, 7),
  lng             NUMERIC(10, 7),
  location        GEOMETRY(Point, 4326),  -- PostGIS (트리거로 자동 생성)
  area_m2         NUMERIC(6, 2),
  floor           INT,
  total_floors    INT,
  available_date  DATE,
  extra_fields    JSONB DEFAULT '{}',
  description     TEXT,
  photos          TEXT[] DEFAULT '{}',
  raw_input       TEXT,             -- 원문 보존
  created_at      TIMESTAMPTZ DEFAULT NOW(),
  updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- 통화 기록
CREATE TABLE call_logs (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id         UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  caller_phone      TEXT,
  twilio_call_sid   TEXT UNIQUE,
  duration_min      NUMERIC(6, 2),
  transcript        TEXT,
  summary           TEXT,
  intent            TEXT,
  slots_extracted   JSONB DEFAULT '{}',
  cost_breakdown    JSONB DEFAULT '{}',
  total_cost_usd    NUMERIC(8, 4),
  escalated         BOOLEAN DEFAULT FALSE,
  escalation_reason TEXT,
  notification_sent BOOLEAN DEFAULT FALSE,
  created_at        TIMESTAMPTZ DEFAULT NOW()
);
```

### 002_rls_policies.sql

```sql
-- listings RLS
ALTER TABLE listings ENABLE ROW LEVEL SECURITY;
ALTER TABLE listings FORCE ROW LEVEL SECURITY;

CREATE POLICY listings_select ON listings FOR SELECT
  USING (tenant_id = current_setting('app.tenant_id', TRUE)::UUID);

CREATE POLICY listings_insert ON listings FOR INSERT
  WITH CHECK (tenant_id = current_setting('app.tenant_id', TRUE)::UUID);

CREATE POLICY listings_update ON listings FOR UPDATE
  USING (tenant_id = current_setting('app.tenant_id', TRUE)::UUID)
  WITH CHECK (tenant_id = current_setting('app.tenant_id', TRUE)::UUID);

CREATE POLICY listings_delete ON listings FOR DELETE
  USING (tenant_id = current_setting('app.tenant_id', TRUE)::UUID);

-- call_logs RLS
ALTER TABLE call_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE call_logs FORCE ROW LEVEL SECURITY;

CREATE POLICY call_logs_select ON call_logs FOR SELECT
  USING (tenant_id = current_setting('app.tenant_id', TRUE)::UUID);

CREATE POLICY call_logs_insert ON call_logs FOR INSERT
  WITH CHECK (tenant_id = current_setting('app.tenant_id', TRUE)::UUID);
-- UPDATE/DELETE 금지 (통화 기록은 불변)

-- tenant_settings RLS
ALTER TABLE tenant_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_settings FORCE ROW LEVEL SECURITY;

CREATE POLICY settings_select ON tenant_settings FOR SELECT
  USING (tenant_id = current_setting('app.tenant_id', TRUE)::UUID);

CREATE POLICY settings_update ON tenant_settings FOR UPDATE
  USING (tenant_id = current_setting('app.tenant_id', TRUE)::UUID);
```

### 003_indexes.sql

```sql
-- listings 검색 성능
CREATE INDEX idx_listings_tenant_status
  ON listings(tenant_id, status);

CREATE INDEX idx_listings_deal_type
  ON listings(tenant_id, deal_type, status);

CREATE INDEX idx_listings_location
  ON listings USING GIST(location);

CREATE INDEX idx_listings_extra
  ON listings USING GIN(extra_fields);

-- call_logs 조회
CREATE INDEX idx_call_logs_tenant_created
  ON call_logs(tenant_id, created_at DESC);
```

### 004_functions.sql

```sql
-- lat/lng → PostGIS location 자동 동기화 트리거
CREATE OR REPLACE FUNCTION sync_location()
RETURNS TRIGGER AS $$
BEGIN
  IF NEW.lat IS NOT NULL AND NEW.lng IS NOT NULL THEN
    NEW.location := ST_SetSRID(ST_MakePoint(NEW.lng, NEW.lat), 4326);
  END IF;
  NEW.updated_at := NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_sync_location
  BEFORE INSERT OR UPDATE ON listings
  FOR EACH ROW EXECUTE FUNCTION sync_location();

-- 매물 반경 검색 RPC 함수 (Agent tool call에서 사용)
CREATE OR REPLACE FUNCTION search_listings_geo(
  p_tenant_id   UUID,
  p_lng         FLOAT,
  p_lat         FLOAT,
  p_radius_m    INT,
  p_deal_type   TEXT DEFAULT NULL,
  p_deposit_max BIGINT DEFAULT NULL,
  p_area_min    FLOAT DEFAULT NULL
)
RETURNS TABLE(
  id          UUID,
  address     TEXT,
  area_m2     NUMERIC,
  floor       INT,
  deposit     BIGINT,
  monthly_rent BIGINT,
  description TEXT,
  distance_m  FLOAT
)
LANGUAGE sql SECURITY DEFINER AS $$
  SELECT
    id, address, area_m2, floor, deposit, monthly_rent, description,
    ST_Distance(
      location::GEOGRAPHY,
      ST_SetSRID(ST_MakePoint(p_lng, p_lat), 4326)::GEOGRAPHY
    ) AS distance_m
  FROM listings
  WHERE
    tenant_id = p_tenant_id
    AND status = 'active'
    AND ST_DWithin(
      location::GEOGRAPHY,
      ST_SetSRID(ST_MakePoint(p_lng, p_lat), 4326)::GEOGRAPHY,
      p_radius_m
    )
    AND (p_deal_type IS NULL OR deal_type = p_deal_type)
    AND (p_deposit_max IS NULL OR deposit <= p_deposit_max)
    AND (p_area_min IS NULL OR area_m2 >= p_area_min)
  ORDER BY distance_m ASC
  LIMIT 5;
$$;
```

---

## 6. 핵심 구현 상세

### app/config.py

pydantic-settings로 환경변수 로딩. `.env` 파일 자동 읽기.

```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # Twilio
    twilio_account_sid: str
    twilio_auth_token: str
    # Deepgram
    deepgram_api_key: str
    # ElevenLabs
    elevenlabs_api_key: str
    elevenlabs_voice_id: str
    # Anthropic
    anthropic_api_key: str
    # Supabase
    supabase_url: str
    supabase_service_role_key: str
    # Kakao
    kakao_api_key: str
    kakao_sender_key: str
    kakao_template_code: str
    # App
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    base_url: str

    class Config:
        env_file = ".env"

settings = Settings()
```

### app/main.py

FastAPI 앱 설정. `/twilio/voice` 웹훅과 `/twilio/stream` WebSocket 엔드포인트 등록.

```python
from fastapi import FastAPI
from app.api import twilio_webhook, health

app = FastAPI(title="Voice AI Platform")
app.include_router(twilio_webhook.router, prefix="/twilio")
app.include_router(health.router)
```

### app/api/twilio_webhook.py

**중요**: Twilio는 전화가 오면 POST 웹훅을 먼저 때리고, 거기서 반환한 TwiML에 따라 WebSocket을 연다.

```python
# POST /twilio/voice  → TwiML 반환 (WebSocket으로 스트리밍 지시)
# WS  /twilio/stream  → 실제 오디오 스트리밍 처리

# TwiML 예시:
# <Response>
#   <Connect>
#     <Stream url="wss://your-domain.com/twilio/stream">
#       <Parameter name="tenant_id" value="uuid-here"/>
#     </Stream>
#   </Connect>
# </Response>

# POST 핸들러에서:
# 1. request.form()으로 'To' 번호 추출
# 2. DB에서 twilio_number로 tenant 조회
# 3. tenant_id를 Stream Parameter로 넘김
```

### app/core/call_handler.py

WebSocket 연결 후 메인 루프. 가장 복잡한 부분.

```python
# WebSocket 메시지 타입:
# - "start"   : 통화 시작, callSid 등 메타 정보
# - "media"   : 오디오 청크 (base64 mulaw 8kHz)
# - "stop"    : 통화 종료

# 처리 흐름:
# 1. "start" 수신 → tenant_id로 설정 로드
# 2. "media" 수신 → base64 디코딩 → Deepgram으로 스트리밍
# 3. Deepgram transcript 완성 → Claude Agent 호출
# 4. Claude 응답 → ElevenLabs TTS → base64 인코딩 → Twilio로 전송
# 5. "stop" 수신 → 통화 요약 → call_logs 저장 → 카카오 알림톡
```

**오디오 포맷 주의:**
- Twilio → 서버: mulaw 8kHz (base64)
- 서버 → Twilio: mulaw 8kHz (base64)
- Deepgram 입력: mulaw 또는 linear16
- ElevenLabs 출력: mp3 또는 pcm → mulaw 변환 필요

### app/core/stt.py

Deepgram WebSocket 스트리밍 클라이언트.

```python
# deepgram-sdk 사용
# 설정:
# - model: "nova-2"
# - language: "ko"
# - encoding: "mulaw"
# - sample_rate: 8000
# - interim_results: True  (중간 결과도 받아서 레이턴시 최소화)
# - endpointing: 300  (300ms 침묵 = 발화 완료)
```

### app/core/tts.py

ElevenLabs 스트리밍 TTS.

```python
# elevenlabs SDK 사용
# - voice_id: settings.elevenlabs_voice_id
# - model: "eleven_turbo_v2_5"  (레이턴시 최소화 모델)
# - output_format: "ulaw_8000"  (Twilio 포맷에 맞춤, 변환 불필요)
# 스트리밍으로 받아서 청크 단위로 Twilio에 전송
```

### app/core/agent.py

Claude를 이용한 AI Agent. tool_use로 DB 조회.

```python
# Tool 목록:
# 1. search_listings(deal_type, deposit_max, monthly_max, area_min_m2, location_hint)
#    → listings DB 조회 후 결과 반환
# 2. create_visit_appointment(date, time, name, phone)
#    → 방문 예약 생성 (MVP에서는 call_logs에 메모로 저장)

# 시스템 프롬프트 구조:
# - tenant_settings.system_prompt (사업자 설정)
# - + 공통 지시사항 (법적 표현 금지, 에스컬레이션 기준 등)
# - + 현재 날짜/시간

# 멀티턴: 대화 이력을 messages 배열로 유지하면서 호출
# 에스컬레이션 감지: 응답에 [ESCALATE] 태그 포함 시 에스컬레이션 처리
```

**시스템 프롬프트 템플릿:**

```
당신은 {business_name}의 AI 상담사입니다.
담당: {owner_name} 공인중개사
영업 지역: {region}
응대 스타일: {tone}

[절대 하면 안 되는 말]
- 집값 상승/수익 보장 관련 표현
- 계약 조건에 대한 단정적 발언
- 법률 해석이나 법적 조언

[에스컬레이션 기준]
다음 상황에서는 반드시 [ESCALATE] 태그를 응답 앞에 붙이세요:
- 계약금, 특약사항, 법적 문제 질문
- {escalation_keywords} 키워드 포함
- 동일한 질문을 {max_retry_count}회 이상 반복

[매물 없을 때]
"{no_result_message}"

지금은 전화 통화 중입니다. 응답은 짧고 자연스럽게, 한 번에 2~3개 정보만 전달하세요.
숫자는 "2억 8천", "45만원" 처럼 말하기 쉽게 표현하세요.
```

### app/db/tenant.py

```python
# 전화번호로 tenant + settings 한 번에 조회
# SELECT t.*, ts.*
# FROM tenants t
# JOIN tenant_settings ts ON ts.tenant_id = t.id
# WHERE t.twilio_number = $1 AND t.is_active = TRUE
```

### app/db/listings.py

```python
# search_listings(tenant_id, filters) 함수
# - 기본 검색: deal_type, deposit_max, monthly_max, area_min 조건 필터
# - Geo 검색: location_hint가 있으면 Kakao API로 좌표 변환 후 search_listings_geo RPC 호출
# - 결과를 Agent가 읽기 좋은 dict 형태로 반환

# Kakao Local API (위치 힌트 처리):
# GET https://dapi.kakao.com/v2/local/search/keyword.json
# ?query={region} {poi_keyword}&radius=2000
# Header: Authorization: KakaoAK {kakao_api_key}

# 위치 힌트 분류:
# "역세권" → query="지하철역", radius=500
# "학세권" → query="초등학교", radius=300
# "병원 근처" → query="병원", radius=500
# 그 외 → Kakao 주소 검색으로 중심 좌표 추출
```

### app/services/notification.py

```python
# 통화 종료 후 카카오 알림톡 발송
# 알림 내용:
# - 발신 번호
# - 통화 요약 (2~3줄)
# - 에스컬레이션 여부
# - 통화 시간

# 카카오 알림톡 API:
# POST https://kakaoapi.aligo.in/akv10/alimtalk/send/
```

---

## 7. pyproject.toml

```toml
[project]
name = "voice-platform"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.30.0",
    "websockets>=12.0",
    "pydantic-settings>=2.0.0",
    "httpx>=0.27.0",
    "python-multipart>=0.0.9",
    "supabase>=2.5.0",
    "deepgram-sdk>=3.0.0",
    "elevenlabs>=1.0.0",
    "anthropic>=0.34.0",
    "twilio>=9.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.23.0",
    "python-dotenv>=1.0.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

---

## 8. 구현 순서 (Priority)

Claude Code는 아래 순서대로 구현해줘. 각 단계가 완료되면 다음으로 넘어가.

### Step 1 — 프로젝트 세팅
- [ ] 디렉토리 구조 생성
- [ ] pyproject.toml 작성
- [ ] .env.example 작성
- [ ] .gitignore 작성 (.env 포함)
- [ ] app/config.py 구현

### Step 2 — DB 마이그레이션
- [ ] supabase/migrations/ 안에 SQL 파일 4개 생성
- [ ] 테스트용 더미 tenant 데이터 INSERT SQL 작성
  ```sql
  -- 테스트용 중개사
  INSERT INTO tenants (business_name, owner_name, twilio_number, contact_phone)
  VALUES ('테스트 부동산', '홍길동', '+821012345678', '+821098765432');
  ```

### Step 3 — Twilio 웹훅 서버
- [ ] app/main.py
- [ ] app/api/health.py (`GET /health` → `{"status": "ok"}`)
- [ ] app/api/twilio_webhook.py
  - `POST /twilio/voice` → TwiML 반환 (tenant_id 포함)
  - `WebSocket /twilio/stream` → call_handler.handle() 호출

### Step 4 — STT/TTS 클라이언트
- [ ] app/core/stt.py — Deepgram 스트리밍
- [ ] app/core/tts.py — ElevenLabs 스트리밍

### Step 5 — DB 레이어
- [ ] app/db/client.py — Supabase 클라이언트 (service role key 사용)
- [ ] app/db/tenant.py — 전화번호 → tenant 조회
- [ ] app/db/listings.py — 매물 검색 (기본 + Geo)

### Step 6 — AI Agent
- [ ] app/core/agent.py — Claude tool_use 구현
  - search_listings tool
  - create_visit_appointment tool
  - 에스컬레이션 감지 로직

### Step 7 — 통화 메인 루프
- [ ] app/core/call_handler.py
  - WebSocket 메시지 파싱
  - STT → Agent → TTS 파이프라인
  - 통화 종료 처리

### Step 8 — 알림 및 로깅
- [ ] app/services/summarizer.py — Claude로 통화 요약 생성
- [ ] app/services/notification.py — 카카오 알림톡 발송
- [ ] call_logs INSERT 로직

---

## 9. 개발 환경 실행

```bash
# 의존성 설치
uv sync

# 개발 서버 실행
uv run uvicorn app.main:app --reload --port 8000

# ngrok으로 Twilio 웹훅 테스트 (개발 시)
ngrok http 8000
# → Twilio 콘솔에서 웹훅 URL을 ngrok URL로 설정
```

---

## 10. 주요 주의사항

### 오디오 포맷
- Twilio는 **mulaw 8kHz** 포맷으로 오디오를 전송/수신
- ElevenLabs에서 `output_format="ulaw_8000"` 설정하면 변환 없이 바로 사용 가능
- Deepgram에 mulaw 스트리밍 시 `encoding="mulaw"`, `sample_rate=8000` 명시 필수

### 레이턴시
- Deepgram `endpointing=300` → 300ms 침묵 감지 시 발화 완료로 판단
- ElevenLabs `eleven_turbo_v2_5` 모델 사용 (가장 낮은 레이턴시)
- Claude 응답은 스트리밍으로 받아서 TTS에 청크 단위로 넘기기

### RLS
- service role key는 RLS를 우회하므로 서버 내부에서만 사용
- 사업자별 데이터 격리는 쿼리에 `tenant_id` 조건을 명시적으로 추가하는 방식으로 보장
- (Supabase Python SDK는 set_config RPC 방식보다 명시적 필터링이 더 안정적)

### 에러 핸들링
- Twilio WebSocket이 끊기면 통화 기록은 반드시 저장
- Deepgram/ElevenLabs API 실패 시 "잠시만요" TTS 후 재시도
- Claude API 실패 시 에스컬레이션으로 처리

### 보안
- `.env`는 절대 커밋 금지
- Twilio 웹훅 서명 검증 (`twilio.request_validator`) 필수
- service role key는 서버 사이드에서만 사용

---

## 11. 테스트 방법

```bash
# 1. Supabase에 마이그레이션 적용
# Supabase 대시보드 > SQL Editor에서 migrations/ 파일 순서대로 실행

# 2. 테스트 tenant 데이터 삽입

# 3. ngrok 실행
ngrok http 8000

# 4. Twilio 콘솔 설정
# - 번호 구매
# - Voice Configuration > Webhook: https://xxxx.ngrok.io/twilio/voice

# 5. 전화 걸어서 테스트
# 로컬 번호로 구매한 Twilio 번호에 전화
```

---

이 파일을 기반으로 구현을 시작해줘.
궁금한 사항은 TODO 주석으로 남기고 계속 진행해줘.
