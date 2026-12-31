# Operations

What to look at, and what to do when something fails. All the commands are run in the folder of the project on the server.

## What warns you

| Signal | Who sends it | Means |
|---|---|---|
| `/health` does not answer, or 503 | your uptime monitor | the site is down, or the database is |
| `/health` says `"degraded"` | your uptime monitor, if it looks for `"ok"` | emails are not going out, or the thread of the notices to the telephones is stuck |
| "error in POST /…" | the application, to `OPS_EMAIL` | an unexpected error. It has the number of the request, never data. At most one of each kind every 15 minutes |
| No ping, or `/fail` | healthchecks.io or similar | there was no backup |

Both external ones are necessary: a server that is down, or without email, cannot tell you anything.

## The usual commands

```sh
sh deploy/compose.sh ps                                         what runs, and if it is healthy
sh deploy/compose.sh logs --since 1h app                        what happened
sh deploy/compose.sh logs app | grep <number of the request>    one request: X-Request-ID is in every answer
sh deploy/compose.sh logs app | grep '"level": "ERROR"'
sh deploy/compose.sh exec app python -m app.cli diagnostics     emails that wait or failed, size of the database
sh deploy/compose.sh exec app python -m app.cli companies       customers, size, last use, subscription
```

The log is one JSON line for each request, with the route, the code and the milliseconds. It has no addresses, emails, names nor ids. Slow requests: `grep -E '"ms": [0-9]{4,}'`. Docker keeps 50 MB of each container.

**Every week:** `diagnostics`, disk (`df -h`), and the pull requests of Dependabot. **Every three months:** the [rehearsal of a restore](DISASTER_RECOVERY.md#rehearsal).

## The site is down

1. `sh deploy/compose.sh ps`. If the server does not answer, look at the provider's panel and its status page.
2. A container is restarting: `logs --tail 100` of that one. The application says which setting is wrong in its last line.
3. `caddy` with certificate errors: the domain does not point to this server, or port 80 is closed.
4. After an update: [go back](DEPLOYMENT.md#go-back-later).
5. Everything is healthy but it does not open: DNS or the provider's firewall.
6. If it lasts more than half an hour, tell the managers by phone. They need this week's shifts: `app.cli export` works while the database does.

## The database fails

- **503 with "The service is not available".** `logs db`, and `df -h` first: a full disk is the usual cause.
- It restarts again and again because of memory: `docker stats --no-stream`, and a larger server.
- **It says that data is corrupt:** do not restart it more. Stop the application (`sh deploy/compose.sh stop app`), make a copy of the volume or a snapshot at the provider, and [restore the last backup](DISASTER_RECOVERY.md#restore-on-the-same-server).
- "The schedule is being generated or published" for many minutes: `sh deploy/compose.sh restart app` frees the locks.

## The disk is full

```sh
docker system df
docker image prune -a --filter "until=720h"     images of old versions that nothing uses
docker builder prune -f
```

It also deletes the image of the previous version if it is older than 30 days, so going back would have to build it. Never `docker volume prune` nor `down -v`: **the volumes are the data**. If the backups are what grows, lower `BACKUP_KEEP_DAYS`, having checked first that the off-site copies are there.

## A backup failed

1. `sh deploy/compose.sh logs --since 26h backup`
2. The usual causes: the bucket (key, endpoint, its limit), the disk, or a database that no longer fits in the 768 MB of `/work` in `docker-compose.yml`.
3. Try again: `sh deploy/compose.sh exec backup backup now`
4. Do not update the application until one works. `update.sh` does not let you either.

## Emails do not arrive

1. `app.cli diagnostics` shows how many wait or failed, and `logs app | grep "was not sent"` the answer of the provider.
2. Failures of the provider are tried again for about eight hours: after 1, 5 and 30 minutes, 2 and 6 hours.
3. Key or password: correct `.env.production` and `sh deploy/compose.sh up -d --no-build --wait`.
4. They leave but do not arrive: SPF, DKIM and DMARC of the domain, and the list of blocked addresses at the provider.
5. **Nobody is stuck meanwhile.** Managers see "No le llega el correo" next to the person and can hand over a link themselves. Published shifts are in the portal without any email. For an owner: `app.cli reset-password`.

## Notices do not arrive on the phone

1. They need `VAPID_PRIVATE_KEY` and `https://`. `diagnostics` shows how many wait.
2. The person has to turn them on in that telephone, in *Cuenta* or in *Ajustes → Avisos*. On an iPhone, first *Compartir → Agregar a inicio*, and open it from there.
3. The telephone can silence them: its settings of notices, or the saving of battery.
4. The server needs to reach `fcm.googleapis.com`, `*.push.apple.com`, `*.push.services.mozilla.com` and `*.notify.windows.com`.
5. Nobody is stuck: the same notice is in the application, and by email if the person has one.

If `VAPID_PRIVATE_KEY` is lost or changed, everybody has to turn them on again.

## Somebody cannot mark their hours

1. "Estás a unos … metros": the point of the branch is wrong, or the telephone is inside a building where it does not know well. *Ajustes → Fichaje* shows the point on a map; raise the distance if it fails for everybody.
2. With the wifi of the work it stopped working: the address of the connection changed. Add it again from there.
3. Meanwhile, **Pedir aprobación**: the hour is noted and a manager approves it. Or the manager writes it in *Horas*.

## The assistant of the guide does not answer

Nobody is stuck: the screen offers the questions, which end in the same summary.

1. `logs app | grep "The assistant"`. 401: the key is wrong or was revoked. 429: the limit of the account at Claude Console, or no credit left. 5xx or "did not answer": Anthropic, look at its status page.
2. "Por ahora no se puede seguir charlando": that company, or all of them, reached `ASSISTANT_*_LIMIT_USD` in the last 30 days. `diagnostics` shows how much was spent.
3. To switch it off, leave `ANTHROPIC_API_KEY` empty and `sh deploy/compose.sh up -d --no-build --wait`.

## Security incident

Somebody has seen or changed what they should not, or it seems so.

1. **Write down the time.** If personal data is involved, the restaurants must be told without delay, and they have **72 hours** to tell their authority (GDPR, article 33). See [GDPR_AND_LEGAL_READINESS.md](GDPR_AND_LEGAL_READINESS.md#a-breach).
2. **Stop it, without destroying the evidence:**
   - one account: its owner or manager disables it, or change its password. All its sessions end at once;
   - one company: `app.cli suspend --company-id N`;
   - everything: `sh deploy/compose.sh stop caddy`.
3. **Keep the evidence:** a snapshot at the provider, `logs --no-color > incident.log` for every container, and `app.cli activity --company-id N --limit 1000`.
4. **Change what could be known.** `SECRET_KEY` closes every session. If somebody entered the server: also `DB_PASSWORD`, `DB_ADMIN_PASSWORD`, SMTP, bucket and Anthropic keys, and a **new server**, because the old one cannot be trusted.
5. Correct the cause, with a test that fails without the correction.
6. Tell the customers what happened, which data, what you did and what they have to do. Write everything down, even if nobody had to be notified.

## An update failed

`update.sh` already went back, and the version that runs is the one that is checked out. Look at the last lines it printed. Its number is in `.deployed`.

- **"Version … does not work either":** the cause is probably not the code. Look at the disk, the settings and `logs db`.
- **"its BACKUPS DO NOT":** the site works. See *A backup failed*, today.
- Repeat the update on staging before trying again on production.

## Customers

```sh
sh deploy/compose.sh exec app python -m app.cli create-owner --company-name "La Esquina"
sh deploy/compose.sh exec app python -m app.cli reset-password
sh deploy/compose.sh exec app python -m app.cli subscription --company-id 3 --status active --paid-until 2027-01-31
sh deploy/compose.sh exec app python -m app.cli suspend --company-id 3
sh deploy/compose.sh exec -T app python -m app.cli export --company-id 3 > company-3.json
sh deploy/compose.sh exec app python -m app.cli delete-company --company-id 3
```

- After `--paid-until` the company can read, export and delete people, but not plan. Employees still see their shifts. `suspend` closes the door for everyone.
- What is done to a company from here, also reading its activity or exporting it, appears to its owner as "support". Deleting a company leaves nothing, so **write it in your own list**: it is needed after a restore.
- Before giving a new password to somebody, call them at a number that you already had. It is the easiest way in for an impostor.
- `export` has the data of real people. Do not leave the file on the server.
