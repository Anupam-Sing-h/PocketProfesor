set -euo pipefail
umask 077
[[ "$PWD" == /work && -f /.dockerenv && ! -e .env && ! -e /var/run/docker.sock ]]
[[ "$(ls /sys/class/net)" == lo ]]
export PGHOST=/work PGUSER=postgres PGDATABASE=postgres
initdb -U postgres -D data --no-locale -E UTF8 -A trust >/dev/null
pg_ctl -D data -l server.log -o "-k /work -c listen_addresses=''" -w start >/dev/null
trap 'pg_ctl -D data -m fast -w stop >/dev/null' EXIT
psql -Xq -v ON_ERROR_STOP=1 -f accounts-init.sql
for migration in supabase/migrations/*.sql; do
    if [[ "$migration" == *_review_scheduler.sql ]]; then
        python -Bu reviews.py seed
    fi
    psql -Xq -v ON_ERROR_STOP=1 -f "$migration"
done

export PGRST_SERVER_HOST=127.0.0.1 PGRST_SERVER_PORT=3000 PGRST_DB_ANON_ROLE=anon
export PGRST_DB_URI="postgresql://authenticator@/postgres?host=/work"
PGRST_JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')
export PGRST_JWT_SECRET
postgrest > postgrest.log 2>&1 &
rest_pid=$!
trap 'kill "$rest_pid" 2>/dev/null || true; pg_ctl -D data -m fast -w stop >/dev/null' EXIT
for _ in {1..100}; do
    if (: >/dev/tcp/127.0.0.1/3000) 2>/dev/null; then
        python -Bu reviews.py verify
        exit 0
    fi
    sleep .1
done
exit 1
