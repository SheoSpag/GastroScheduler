# Deployment

One server with Docker: Caddy (HTTPS) → application → PostgreSQL, plus a container that makes the backups. Only Caddy is reachable from outside.

**State:** the scripts were tested with a simulated `docker` command (`tests/test_deploy_scripts.py`) and the CI job `deployment` does the whole cycle on a real Docker. **That job has not run yet, and nothing has been installed on a real server.** Do the [rehearsal](#rehearsal-before-the-first-customer) before the first customer.

## Environments

| | Where | Database | Email | Settings |
|---|---|---|---|---|
| Development | your computer, `iniciar.cmd` | local PostgreSQL | `MAIL_PROVIDER=log`: links are written in the log | `.env` |
| Testing | `pytest` and GitHub Actions | created for each run and emptied | none | in the tests and the workflow |
| Staging | **another** server, another domain | its own, with invented data | an account of its own | its own `.env.production` |
| Production | the server of the customers | its own | the real one | its own `.env.production` |

Never copy passwords, keys or data between them. Staging runs exactly the same files as production: only its values change. It can be a small server that exists only for the hours of a rehearsal. Do not put both on one machine: they would share names, ports and backups.

## What is needed

| | Requirement |
|---|---|
| Server | Debian or Ubuntu LTS in the EU, 2 processors, **4 GB** of memory, 40 GB of disk. The containers are limited to about 3.8 GB together, and the usual use is far below that |
| Docker | Engine **28 or newer** with the Compose plugin, from Docker's own repository. `update.sh` refuses older ones |
| Domain | an A record, and an AAAA one only if the server has IPv6 |
| Email | an SMTP account of an EU provider, with SPF, DKIM and DMARC set up for the domain |
| Off-site copies | an S3 bucket at **another provider**, with a key that can write but not delete, **Object Lock or versions turned on** (a key that writes can also overwrite), and a rule that deletes objects after the chosen days |
| Watching | a free account at a service like healthchecks.io (backups) and an uptime monitor |

Protect the server first: SSH only with keys, automatic security updates, and the provider's firewall open for 22, 80 and 443 only.

## First deployment

1. **The key of the backups**, on your own computer and never on the server: see [DISASTER_RECOVERY.md](DISASTER_RECOVERY.md#the-key). Copy only `backup-key.asc` to `deploy/` on the server.
2. On the server:

   ```sh
   git clone <repository> gastroscheduler && cd gastroscheduler
   git checkout v1.0.0
   cp .env.production.example .env.production && chmod 600 .env.production
   nano .env.production
   sh deploy/update.sh
   ```

   Each random value has to be different: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`. Compose and the application refuse to start if something mandatory is missing or weak, and say which one.
3. Keep a copy of `.env.production` in your password manager. It is **not** in the backups.
4. The first customer:

   ```sh
   sh deploy/compose.sh exec app python -m app.cli create-owner --company-name "La Esquina"
   ```
5. Check it from your computer: `python scripts/smoke.py https://turnos.example.com --only-public`
6. Ask for a new password with your own address and confirm that the email **arrives** and is not in the spam folder.
7. The uptime monitor must open `https://turnos.example.com/health` every minute and look for the text `"ok"`. It answers 200 with `"degraded"` when the site works but emails do not go out, so looking only at the code is not enough.

From here on, use `sh deploy/compose.sh …` instead of `docker compose …`. It knows the settings and the version that runs; plain `docker compose` would start a different one.

## Update

Only a version whose checks are green in GitHub Actions. Protect the branch `main` in the repository settings, requiring `code`, `tests`, `browsers` and `deployment`, so that nothing else can arrive there.

```sh
git fetch --tags && git checkout v1.1.0 && sh deploy/update.sh
```

It does this. If something fails before step 4, the old version keeps running and is checked out again, and it says how to repeat the update.

1. Refuses files that were changed by hand and old versions of Docker.
2. Builds the images and checks Caddy's file. The old version keeps running.
3. If the database has tables, makes a backup, restores it on trial and encrypts it. **Without a backup, or if the database does not answer, nothing changes.** In an emergency: `--without-backup`.
4. Starts the new version, which updates the database in a single transaction.
5. If it is not healthy within four minutes, **goes back by itself**: checks out the previous version, starts it and writes it in `.deployed`.
6. Starts the backups again, and keeps the images of the last two versions.

The site is unavailable for some seconds while the container changes.

## Go back later

The new version started but has a mistake:

```sh
git checkout v1.0.0 && ALLOW_NEWER_SCHEMA=true sh deploy/update.sh
```

`ALLOW_NEWER_SCHEMA=true` lets the older code use tables that a newer version made. It is written in `.deployed`, so restarts keep it, and disappears with the next update to another version.

- This only works while migrations add things. A migration that removes or renames must be split in two releases: stop using it, and remove it in the next one.
- **It works from this release onwards.** The versions before migration `0003` cannot use its tables, so there is no way back to them without restoring a backup.
- Each migration can be undone (`alembic downgrade`), and the tests do it, but only to develop: in production it would delete what customers wrote since the update.

## Migrations

`python -m app.db.migrate` runs each time the application starts. It is one transaction with a lock, so it is done completely or not at all, and two processes cannot do it at once. A database from before there were migrations is compared with the first one, and refused if it is different.

Before writing one: make the model and the migration together (a test compares them), only add, give new mandatory columns a default in the database, and try it on a copy with a lot of data if it rewrites a large table.

## Settings

`.env.production.example` explains all of them. The ones that decide something:

| | |
|---|---|
| `ALLOW_SIGNUP` | leave it `false` during the pilot: you create each company |
| `TRIAL_DAYS` | only for whoever signs up alone; 0 is without a limit |
| `BACKUP_REMOTE`, `BACKUP_PING_URL` | mandatory. `none` is accepted, and means backups that are lost with the server and failures that nobody sees |
| `OPS_EMAIL` | who gets the alerts |
| `ANTHROPIC_API_KEY` | the chat of the guide. Leave it empty until you have read [what it means](GDPR_AND_LEGAL_READINESS.md#the-assistant-of-the-guide). The server needs to reach `api.anthropic.com` |
| `VAPID_PRIVATE_KEY` | the notices on the phone. `python -m app.cli push-key` makes it. Empty, nobody is offered them. Keep a copy with the other keys |
| `ASSISTANT_COMPANY_LIMIT_USD`, `ASSISTANT_TOTAL_LIMIT_USD` | the most that the chat can cost in 30 days. Put a limit of spending in Claude Console too |
| `PRIVACY_URL`, `IMPRINT_URL` | the application starts without them, but they are needed before a customer in Germany |

After changing `.env.production`: `sh deploy/compose.sh up -d --no-build --wait`. Changing `SECRET_KEY` closes every session and cancels every link that was sent.

Changing `DB_PASSWORD` in the file is not enough, because the database keeps the old one. First:
`sh deploy/compose.sh exec db psql -U postgres -c '\password gastro'`

## Rehearsal before the first customer

On a staging server. Tick each one in [PRODUCTION_READINESS_CHECKLIST.md](PRODUCTION_READINESS_CHECKLIST.md) with its date.

1. First deployment, and `scripts/smoke.py` with `--login`.
2. An update to another commit. The data is still there.
3. An update that is broken on purpose. The previous version comes back alone.
4. A restore from the copy that is **off-site**, with the private key: [DISASTER_RECOVERY.md](DISASTER_RECOVERY.md#rehearsal).
5. Turn the server off and on. Everything starts by itself.
6. Stop the application for five minutes. The monitor tells you.
7. A real email arrives in Gmail, Outlook and GMX. A notice arrives on a real Android, and on an iPhone with the application on its home screen.
8. Somebody marks their hours at the branch, by location and by the network, and is refused from another street. **Behind Caddy, *Ajustes → Fichaje* must show the public address of your connection and not one that starts with 172, 10 or 192.168.**
9. The planner with the largest team you expect, and at the same time another person using the site.
