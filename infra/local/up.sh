#!/usr/bin/env bash
# Start the local Supabase services and apply migrations.
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || python3 make_env.py
docker compose up -d --wait db
docker compose up -d
set -a; . ./.env; set +a
export DATABASE_URL="postgresql://postgres:$POSTGRES_PASSWORD@127.0.0.1:54322/postgres"
# Auth and Storage create their own tables on first start.
for _ in $(seq 60); do
  [ "$(psql "$DATABASE_URL" -qAt -c "select (to_regclass('auth.identities') is not null and exists (select 1 from information_schema.columns where table_schema='storage' and table_name='buckets' and column_name='allowed_mime_types'))" 2>/dev/null)" = t ] \
    && curl -fs http://127.0.0.1:54321/auth/v1/health >/dev/null && curl -fs http://127.0.0.1:54321/storage/v1/status >/dev/null && break
  sleep 1
done
./migrate.sh
