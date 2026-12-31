set -euo pipefail
umask 077
[[ "$PWD" == /work && -f /.dockerenv && ! -e .env && ! -e /var/run/docker.sock ]]
[[ "$(ls /sys/class/net)" == lo ]]
export PGHOST=/work PGUSER=postgres PGDATABASE=postgres
initdb -U postgres -D data --no-locale -E UTF8 -A trust >/dev/null
pg_ctl -D data -l server.log -o "-k /work -c listen_addresses=''" -w start >/dev/null
trap 'pg_ctl -D data -m fast -w stop >/dev/null' EXIT
psql -Xq -v ON_ERROR_STOP=1 -f accounts-init.sql
psql -Xq -v ON_ERROR_STOP=1 <<'SQL'
CREATE TABLE auth.identities (id uuid PRIMARY KEY, user_id uuid NOT NULL REFERENCES auth.users(id), provider text NOT NULL);
CREATE SCHEMA supabase_migrations;
CREATE TABLE supabase_migrations.schema_migrations (version text PRIMARY KEY, statements text[], name text);
SQL
for migration in supabase/migrations/*.sql; do
    psql -Xq -v ON_ERROR_STOP=1 -f "$migration"
    if [[ ! -e review-backup.json ]]; then
        name=${migration##*/}
        version=${name%%_*}
        [[ "$version" =~ ^[0-9]{14}$ ]]
        psql -Xq -v ON_ERROR_STOP=1 -c "INSERT INTO supabase_migrations.schema_migrations (version) VALUES ('$version');"
    fi
done

if [[ -e review-backup.json ]]; then
    python -Bu review_backup.py restore
else
    python -Bu review_backup.py capture
fi
