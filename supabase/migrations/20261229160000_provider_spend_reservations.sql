BEGIN;

CREATE TABLE study_usage.provider_spend_reservations (
    id uuid PRIMARY KEY,
    reserved_at timestamptz NOT NULL,
    owner text NOT NULL CHECK (owner <> ''),
    path text NOT NULL,
    request_id text NOT NULL,
    model text NOT NULL,
    usd_nanos bigint NOT NULL CHECK (usd_nanos > 0)
);

REVOKE ALL ON study_usage.provider_spend_reservations FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT, INSERT ON study_usage.provider_spend_reservations TO study_meter;
ALTER TABLE study_usage.provider_spend_reservations ENABLE ROW LEVEL SECURITY;
CREATE POLICY meter_read_provider_spend ON study_usage.provider_spend_reservations FOR SELECT TO study_meter USING (true);
CREATE POLICY meter_append_provider_spend ON study_usage.provider_spend_reservations FOR INSERT TO study_meter WITH CHECK (true);

COMMIT;
