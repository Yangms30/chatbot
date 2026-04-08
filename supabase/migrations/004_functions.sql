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
