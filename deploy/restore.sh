#!/bin/sh
# Puts a backup in the place of the database. The backup arrives already decrypted, because the private key is
# never on the server. From the computer that has the key:
#
#   gpg --decrypt gastro-….dump.gpg | ssh server 'cd gastroscheduler && sh deploy/restore.sh --replace'
#
# The current database is not deleted: it stays with another name, and this says how to go back to it.
set -eu
cd "$(dirname "$0")/.."
[ "${1:-}" = "--replace" ] || { sed -n '2,8p' "$0"; exit 2; }

compose() { sh deploy/compose.sh "$@"; }
admin() { compose exec -T db psql -XqAt -v ON_ERROR_STOP=1 -U postgres "$@" </dev/null; }
before="gastro_before_$(date -u +%Y%m%d%H%M%S)"

# On a new server the application has to be there first: sh deploy/update.sh
version=$(sed -n 's/^APP_VERSION=//p' .deployed 2>/dev/null || true)
if [ -z "$version" ] || ! docker image inspect "gastroscheduler:$version" "gastroscheduler-backup:$version" >/dev/null; then
    echo "The version that should run after restoring (${version:-none}) is not on this server. Run deploy/update.sh first. Nothing was done." >&2
    exit 1
fi

admin -d postgres -c "DROP DATABASE IF EXISTS gastro_restoring" -c "CREATE DATABASE gastro_restoring OWNER gastro" -c "REVOKE CONNECT ON DATABASE gastro_restoring FROM PUBLIC"
# From the standard input, as the user of the application: a file can bring code, and that user can do nothing else.
# If it fails, the application has not even stopped.
compose exec -T db pg_restore --exit-on-error --single-transaction --no-owner --no-privileges -U gastro -d gastro_restoring
companies=$(admin -d gastro_restoring -c "SELECT count(*) FROM company")
# A new server makes a backup of its empty database the first day: it is newer than the one that is wanted.
[ "$companies" -gt 0 ] || { echo "That backup is empty: look for an older one. Nothing was done." >&2; exit 1; }
echo "The backup has $companies companies and shifts until $(admin -d gastro_restoring -c "SELECT coalesce(max(date)::text, 'never') FROM shift")."

compose stop app backup
# Both names or none
if ! admin -d postgres -c "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity WHERE datname IN ('gastro', 'gastro_restoring')" >/dev/null ||
    ! admin -1 -d postgres -c "ALTER DATABASE gastro RENAME TO $before" -c "ALTER DATABASE gastro_restoring RENAME TO gastro"; then
    echo "The database could not be changed. Starting the application again with the one it had." >&2
    compose up -d --no-build --wait --wait-timeout 240 || echo "It DOES NOT start: see docs/OPERATIONS.md" >&2
    exit 1
fi
status=0
if ! compose up -d --no-build --wait --wait-timeout 240 app caddy; then
    echo "The application does not start with the backup: sh deploy/compose.sh logs app" >&2
    status=1
fi
compose up -d --no-build backup || status=1
cat <<TEXT

The previous database is now $before. To go back to it:
  sh deploy/compose.sh stop app backup
  sh deploy/compose.sh exec db psql -1 -U postgres -c 'ALTER DATABASE gastro RENAME TO gastro_discarded' -c 'ALTER DATABASE $before RENAME TO gastro'
  sh deploy/compose.sh up -d --no-build --wait

Still to do, from docs/DISASTER_RECOVERY.md: change SECRET_KEY, repeat the deletions that were asked for after
the backup, and delete $before when it is not needed.
TEXT
exit "$status"
