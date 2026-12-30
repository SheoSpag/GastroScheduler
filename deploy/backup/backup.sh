#!/bin/sh
# backup now | loop | check
#
# Dumps the database, restores the dump in an empty PostgreSQL to know that it works, encrypts it with a public
# key and copies it to another place. This server cannot read its own backups: the private key is not here.
# If anything fails nothing is replaced, and whoever watches BACKUP_PING_URL finds out: from the message, or
# because there is none.
set -eu
umask 077

DIR=${BACKUP_DIR:-/backups}
WORK=${BACKUP_WORK:-/work}
KEY=${BACKUP_KEY:-/key.asc}
KEEP_DAYS=${BACKUP_KEEP_DAYS:-30}
PORT=${BACKUP_SCRATCH_PORT:-5499}
LAST="$DIR/last-success"
# Written on purpose by whoever does not want them.
[ "${BACKUP_REMOTE:-}" != none ] || BACKUP_REMOTE=
[ "${BACKUP_PING_URL:-}" != none ] || BACKUP_PING_URL=

say() { printf '{"time":"%s","level":"%s","logger":"backup","message":"%s"}\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" "$2"; }

# Never with data: only that it worked, or that it did not.
sign_of_life() {
    [ -n "${BACKUP_PING_URL:-}" ] || return 0
    wget -q -T 20 -O /dev/null "$BACKUP_PING_URL$1" || say ERROR "The monitor of the backups did not answer"
}

# The server that is made for the trial. Without the variables of the real one, so that nothing can be mixed up.
scratch() { env -u PGPASSWORD PGHOST=127.0.0.1 PGPORT="$PORT" PGUSER=scratch PGDATABASE="${SCRATCH_DB:-gastro}" "$@"; }

clean_up() {
    [ ! -f "$run/pg/postmaster.pid" ] || pg_ctl -D "$run/pg" -m immediate -w stop >/dev/null 2>&1 || true
    rm -rf "$run"
}

now() {
    [ -s "$KEY" ] || { say ERROR "The public key is missing, and without it nothing is stored"; exit 1; }
    run=$(mktemp -d "$WORK/run.XXXXXX")
    trap clean_up EXIT
    trap 'exit 1' INT TERM
    name="gastro-$(date -u +%Y%m%dT%H%M%SZ).dump"

    version=$(psql -XAtc "SELECT version_num FROM alembic_version")
    pg_dump --format=custom --no-owner --no-privileges --file="$run/db.dump"

    initdb -D "$run/pg" -U scratch -A trust -E UTF8 --locale=C >/dev/null
    pg_ctl -D "$run/pg" -w -l "$run/log" -o "-p $PORT -c listen_addresses=127.0.0.1 -c unix_socket_directories= -c fsync=off -c shared_buffers=16MB" start >/dev/null
    SCRATCH_DB=postgres scratch psql -Xqc "CREATE DATABASE gastro"
    scratch pg_restore --exit-on-error --no-owner --dbname=gastro "$run/db.dump"
    restored=$(scratch psql -XAtc "SELECT version_num FROM alembic_version")
    [ "$restored" = "$version" ] || { say ERROR "The restored database is of version '$restored' instead of '$version'"; exit 1; }
    counts=$(scratch psql -XAtc "SELECT format('%s companies, %s employees, %s shifts', (SELECT count(*) FROM company), (SELECT count(*) FROM employee), (SELECT count(*) FROM shift))")

    mkdir "$run/gpg"
    gpg --homedir "$run/gpg" --batch --quiet --trust-model always --recipient-file "$KEY" --output "$run/$name.gpg" --encrypt "$run/db.dump"
    cp "$run/$name.gpg" "$DIR/$name.gpg.part"
    mv "$DIR/$name.gpg.part" "$DIR/$name.gpg"

    where="only on this server"
    if [ -n "${BACKUP_REMOTE:-}" ]; then
        # It is checked at the destination. What is there is deleted by its own rules: this server is not allowed to.
        rclone copyto --config "$run/rclone.conf" --immutable --s3-no-check-bucket --retries 5 "$DIR/$name.gpg" "$BACKUP_REMOTE/$name.gpg"
        where="also in another place"
    fi
    find "$DIR" -name 'gastro-*.dump.gpg' -mtime +"$KEEP_DAYS" -exec rm -f {} +
    find "$DIR" -name '*.part' -mtime +1 -exec rm -f {} +
    date +%s > "$LAST"
    say INFO "$name was restored for a trial and stored, $where: version $version, $counts"
}

age() { echo $(($(date +%s) - $(cat "$LAST" 2>/dev/null || echo 0))); }

# Each one in a process of its own, where any command that fails ends it.
attempt() {
    if sh "$0" now; then sign_of_life ""; return 0; fi
    say ERROR "The backup failed"
    sign_of_life "/fail"
    return 1
}

# What fails because of a restart or of the network works a bit later.
insist() {
    attempt || { sleep 600; attempt; } || { sleep 3600; attempt; } || true
}

loop() {
    hour=${BACKUP_HOUR:-3}
    case "$hour" in 0[0-9]) hour=${hour#0} ;; esac  # with the zero it would be octal
    case "$hour" in [0-9]|1[0-9]|2[0-3]) ;; *) say WARNING "BACKUP_HOUR is not an hour from 0 to 23: 3 is used"; hour=3 ;; esac
    [ -n "${BACKUP_REMOTE:-}" ] || say WARNING "BACKUP_REMOTE is none: if this server is lost, so are its backups"
    [ -n "${BACKUP_PING_URL:-}" ] || say WARNING "BACKUP_PING_URL is none: nobody will know if the backups stop"
    [ "$(age)" -lt 86400 ] || insist
    while :; do
        time=$(date +%s)
        next=$((time / 86400 * 86400 + hour * 3600))
        [ "$next" -gt "$time" ] || next=$((next + 86400))
        sleep $((next - time))
        insist
    done
}

case "${1:-}" in
    now) now ;;
    loop) loop ;;
    check) [ "$(age)" -lt 100000 ] ;;  # a day and almost four hours
    *) echo "Usage: backup now | loop | check" >&2; exit 2 ;;
esac
