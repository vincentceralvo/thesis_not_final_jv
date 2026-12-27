#!/usr/bin/env bash
# Apply supabase/migrations to DATABASE_URL, once each, in name order. Mirrors `supabase db push`.
set -euo pipefail
: "${DATABASE_URL:?Set DATABASE_URL}"
cd "$(dirname "$0")/../../supabase/migrations"
run() { psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -qAt "$@"; }
run -c "create schema if not exists supabase_migrations; create table if not exists supabase_migrations.schema_migrations (version text primary key, statements text[], name text)" 2>/dev/null
for f in *.sql; do
  version=${f%%_*}; name=${f#*_}; name=${name%.sql}
  [ -n "$(run -c "select 1 from supabase_migrations.schema_migrations where version='$version'")" ] && continue
  echo "applying $f"
  run --single-transaction -f "$f" -c "insert into supabase_migrations.schema_migrations(version,name) values ('$version','$name')"
done
echo "database is up to date"
