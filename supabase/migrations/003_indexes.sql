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
