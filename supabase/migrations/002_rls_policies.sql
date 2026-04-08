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
