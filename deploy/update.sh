#!/bin/sh
# Puts the version that is checked out in production: backup, new version and, if it does not work, the previous one.
#
#   git fetch --tags && git checkout v1.4.0 && sh deploy/update.sh
#
# --without-backup   for an emergency in which the backup cannot be made
#
# .deployed says which version runs. deploy/compose.sh reads it, so every other command uses the same one.
set -eu
cd "$(dirname "$0")/.."

compose() { sh deploy/compose.sh "$@"; }
fail() { echo "$1" >&2; exit 1; }
save() { printf 'APP_VERSION=%s\nALLOW_NEWER_SCHEMA=%s\n' "$1" "$2" > .deployed; }
start() { compose up -d --no-build --wait --wait-timeout 240 app caddy; }

update() {
    backup=yes
    case "${1:-}" in
        "") ;;
        --without-backup) backup=no ;;
        *) sed -n '2,8p' deploy/update.sh; exit 2 ;;
    esac
    [ -z "$(git status --porcelain --untracked-files=no)" ] || fail "There are changes that are not in any version. Nothing was done."
    engine=$(docker version --format '{{.Server.Version}}')
    [ "${engine%%.*}" -ge 28 ] || fail "Docker Engine 28 or newer is needed, and this is $engine. Nothing was done."

    new=$(git rev-parse --short=12 HEAD)
    old=$(sed -n 's/^APP_VERSION=//p' .deployed 2>/dev/null || true)
    # Only a version that was made from an older one needs it: see docs/DEPLOYMENT.md
    newer=${ALLOW_NEWER_SCHEMA:-false}
    export APP_VERSION="$new" ALLOW_NEWER_SCHEMA="$newer"

    compose build --pull app backup
    compose run --rm --no-deps -T caddy caddy validate --config /etc/caddy/Caddyfile >/dev/null

    # The database says if there is something to lose, not the file .deployed, which can be missing.
    [ -n "$(compose ps --status running -q db)" ] || compose up -d --wait db
    if [ "$(compose exec -T db psql -XU postgres -d gastro -Atc "SELECT to_regclass('alembic_version') IS NOT NULL" </dev/null)" = t ]; then
        if [ "$backup" = yes ]; then
            echo "Backup before the change"
            compose run --rm --no-deps -T backup now || fail "Without a backup nothing changes. In an emergency: sh deploy/update.sh --without-backup"
        else
            echo "WARNING: without a backup before the change" >&2
        fi
    fi

    if ! start; then
        echo "Version $new does not work." >&2
        compose logs --tail 60 app >&2
        if [ -z "$old" ] || [ "$old" = "$new" ]; then fail "There is no previous version to go back to."; fi
        go_back
    fi
    save "$new" "$newer"
    echo "Version $new is running"

    if [ -n "$old" ] && [ "$old" != "$new" ]; then
        # The images of the last two versions stay, to be able to go back.
        docker images gastroscheduler --format '{{.Tag}}' | grep -v -x -e "$new" -e "$old" | while read -r tag; do docker rmi "gastroscheduler:$tag" "gastroscheduler-backup:$tag" || true; done >/dev/null 2>&1 || true
    fi
    # Apart, because the site already works. The first time it makes a backup, so it can take a while.
    compose up -d --no-build --wait --wait-timeout 600 backup || fail "The application works, but its BACKUPS DO NOT: sh deploy/compose.sh logs backup"
}

go_back() {
    echo "Going back to $old" >&2
    # Also its settings of the containers: they may be what does not work.
    git checkout --quiet --detach "$old"
    # Migrations only add, so the previous version can use the new tables. It stays written, for the next restarts.
    save "$old" true
    export APP_VERSION="$old" ALLOW_NEWER_SCHEMA=true
    start || fail "Version $old does not work either: see docs/OPERATIONS.md"
    compose up -d --no-build backup
    fail "Version $old is running again, and it is the one that is checked out. $new was not put in production."
}

# In functions, so that all of it is in memory: going back changes this file.
update "$@"
exit
