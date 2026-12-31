BEGIN;

-- Provision a separate login outside the migration and grant it only this role.
CREATE ROLE study_meter NOLOGIN NOINHERIT;
CREATE SCHEMA study_usage;
REVOKE ALL ON SCHEMA study_usage FROM PUBLIC, anon, authenticated, service_role;
GRANT USAGE ON SCHEMA study_usage TO study_meter;

CREATE TABLE study_usage.work (
    owner text NOT NULL CHECK (owner <> ''),
    path text NOT NULL,
    request_id text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('import', 'generation')),
    fingerprint text,
    expires_at double precision NOT NULL,
    lease text NOT NULL,
    completed boolean NOT NULL DEFAULT false,
    PRIMARY KEY (owner, path, request_id)
);
CREATE INDEX work_active ON study_usage.work (kind, expires_at, owner) WHERE expires_at > 0;

CREATE TABLE study_usage.daily_usage (
    day date NOT NULL,
    owner text NOT NULL,
    jobs bigint NOT NULL CHECK (jobs >= 0),
    requests bigint NOT NULL CHECK (requests >= 0),
    tokens bigint NOT NULL CHECK (tokens >= 0),
    upload_bytes bigint NOT NULL CHECK (upload_bytes >= 0),
    PRIMARY KEY (day, owner)
);

REVOKE ALL ON ALL TABLES IN SCHEMA study_usage FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA study_usage TO study_meter;
ALTER TABLE study_usage.work ENABLE ROW LEVEL SECURITY;
ALTER TABLE study_usage.daily_usage ENABLE ROW LEVEL SECURITY;
CREATE POLICY account_work ON study_usage.work TO study_meter USING (true) WITH CHECK (true);
CREATE POLICY account_usage ON study_usage.daily_usage TO study_meter USING (true) WITH CHECK (true);

COMMIT;
