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
