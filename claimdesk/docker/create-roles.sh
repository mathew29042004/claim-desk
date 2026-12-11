#!/bin/sh
# Runs once, when the database volume is empty.
set -e
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -v migrator_password="$MIGRATOR_PASSWORD" -v app_password="$APP_PASSWORD" <<'SQL'
-- CREATEDB is for the test database
CREATE ROLE claim_owner LOGIN CREATEDB PASSWORD :'migrator_password';
CREATE ROLE claim_api LOGIN PASSWORD :'app_password';
ALTER ROLE claim_api SET statement_timeout = '4s';
ALTER ROLE claim_api SET lock_timeout = '3s';
ALTER ROLE claim_api SET idle_in_transaction_session_timeout = '20s';
ALTER DATABASE claimdesk OWNER TO claim_owner;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO claim_owner;
GRANT USAGE ON SCHEMA public TO claim_api;
SQL
