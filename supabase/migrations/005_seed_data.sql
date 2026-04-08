-- 테스트용 중개사
INSERT INTO tenants (business_name, owner_name, twilio_number, contact_phone)
VALUES ('테스트 부동산', '홍길동', '+17405610188', '+821098765432');

-- 테스트용 AI 설정
INSERT INTO tenant_settings (tenant_id, system_prompt, region)
SELECT
  id,
  '당신은 테스트 부동산의 AI 상담사입니다. 담당: 홍길동 공인중개사. 영업 지역: 서울 강남구. 친근하고 전문적인 응대를 해주세요.',
  '서울 강남구'
FROM tenants
WHERE twilio_number = '+17405610188';

-- 테스트용 매물 데이터
INSERT INTO listings (tenant_id, type, deal_type, deposit, monthly_rent, address, area_m2, floor, total_floors, description, lat, lng)
SELECT
  id,
  'apartment', 'monthly', 50000000, 1500000,
  '서울 강남구 역삼동 123-45', 59.50, 8, 20,
  '역삼역 도보 5분, 남향, 풀옵션',
  37.5000000, 127.0360000
FROM tenants WHERE twilio_number = '+17405610188';

INSERT INTO listings (tenant_id, type, deal_type, deposit, address, area_m2, floor, total_floors, description, lat, lng)
SELECT
  id,
  'apartment', 'jeonse', 400000000,
  '서울 강남구 삼성동 67-89', 84.90, 12, 25,
  '삼성역 도보 3분, 동향, 학군 우수',
  37.5090000, 127.0630000
FROM tenants WHERE twilio_number = '+17405610188';

INSERT INTO listings (tenant_id, type, deal_type, deposit, monthly_rent, address, area_m2, floor, total_floors, description, lat, lng)
SELECT
  id,
  'officetel', 'monthly', 10000000, 800000,
  '서울 강남구 대치동 45-12', 33.00, 5, 15,
  '대치역 도보 7분, 1인 가구 적합, 풀옵션',
  37.4940000, 127.0580000
FROM tenants WHERE twilio_number = '+17405610188';
