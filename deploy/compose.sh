#!/bin/sh
# docker compose with the settings of this server and the version that it runs. Always use it instead of
# "docker compose", which does not know either of them:
#
#   sh deploy/compose.sh ps
#   sh deploy/compose.sh logs --tail 100 app
#   sh deploy/compose.sh exec app python -m app.cli --help
set -eu
cd "$(dirname "$0")/.."
ENV_FILE=${ENV_FILE:-.env.production}
[ -f "$ENV_FILE" ] || { echo "$ENV_FILE is missing: copy .env.production.example and fill it in" >&2; exit 1; }

# Caddy only reads its file when it starts, so a new file has to make a new container.
CADDYFILE_HASH=$(cksum < deploy/Caddyfile | cut -d ' ' -f 1)
export CADDYFILE_HASH

# What is in the environment goes first, then .deployed, then the settings.
if [ -f .deployed ]; then
    exec docker compose --env-file "$ENV_FILE" --env-file .deployed "$@"
fi
exec docker compose --env-file "$ENV_FILE" "$@"
