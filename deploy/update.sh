#!/bin/sh
# Puts the version that is checked out in production: backup, new version and, if it does not work, the previous one.
#
#   git fetch --tags && git checkout v1.4.0 && sh deploy/update.sh
set -eu
cd "$(dirname "$0")/.."
export ENV_FILE="${ENV_FILE:-.env.production}"
compose() { docker compose --env-file "$ENV_FILE" "$@"; }

[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "There are changes that are not in any version. Nothing was done." >&2; exit 1; }
new=$(git rev-parse --short=12 HEAD)
old=$(cat .deployed 2>/dev/null || true)

APP_VERSION=$new compose build --pull app backup
if [ -n "$old" ]; then
    echo "Backup before the change"
    APP_VERSION=$new compose run --rm --no-deps backup now
fi

if APP_VERSION=$new compose up -d --no-build --wait --wait-timeout 240; then
    echo "$new" > .deployed
    # The images of the last two versions stay, to be able to go back.
    docker images gastroscheduler --format '{{.Tag}}' | grep -v -x -e "$new" -e "${old:-$new}" | while read -r tag; do docker rmi "gastroscheduler:$tag" "gastroscheduler-backup:$tag" || true; done >/dev/null 2>&1
    echo "Version $new is running"
    exit 0
fi

echo "Version $new does not work." >&2
APP_VERSION=$new compose logs --tail 60 app >&2
[ -n "$old" ] || exit 1
# Migrations only add, so the previous version can use the new tables.
echo "Going back to $old" >&2
APP_VERSION=$old ALLOW_NEWER_SCHEMA=true compose up -d --no-build --wait --wait-timeout 240
echo "Version $old is running again" >&2
exit 1
