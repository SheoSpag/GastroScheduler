#!/bin/sh
# Runs once, when there is no database yet. The application owns its database and nothing else.
set -eu
psql -v ON_ERROR_STOP=1 -v password="$APP_DB_PASSWORD" -U "$POSTGRES_USER" -d postgres <<'SQL'
CREATE ROLE gastro LOGIN PASSWORD :'password';
CREATE DATABASE gastro OWNER gastro;
REVOKE CONNECT ON DATABASE gastro FROM PUBLIC;
SQL
