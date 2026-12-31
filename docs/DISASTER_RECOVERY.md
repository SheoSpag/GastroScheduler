# Disaster recovery

| | |
|---|---|
| **Recovery point** (what can be lost) | up to **24 hours**: there is one backup every night, and one before each update. Customers have to be told. A manager can print or download the week as CSV at any time |
| **Recovery time** (target, **not measured** on a real server) | 1 hour on the same server, 4 hours on a new one |
| **State** | the backup script was run completely on a local PostgreSQL: dump, trial restore, encryption, copy, failure and decryption. The scripts of the server were tested with a simulated Docker. **A restore on a real server is pending** |

## How the backups work

Every night (`BACKUP_HOUR`, UTC) the container `backup`:

1. makes a `pg_dump` of the whole database, in memory;
2. **restores it in an empty PostgreSQL** of its own and compares the version. A backup that cannot be restored is not stored;
3. encrypts it with a public key. The server cannot read its own backups;
4. copies it to `BACKUP_REMOTE` and checks it there;
5. deletes the local ones older than `BACKUP_KEEP_DAYS`;
6. calls `BACKUP_PING_URL`. If that call does not arrive, or says that it failed, the external service writes to you. It works even if the whole server is gone.

If it fails, it tries again after 10 minutes and after one hour.

What it does **not** have: `.env.production` (keep it in your password manager), Caddy's certificates (they are obtained again) and the private key.

**Why not every few minutes.** Point-in-time recovery (WAL-G, pgBackRest) would lose minutes instead of a day, but it is much more to operate for one person. The step after the first customers is a managed PostgreSQL that includes it. To lose less in the meantime, `sh deploy/compose.sh exec -T backup backup now` can be called from the server's cron at midday too.

## The key

Once, on your computer. **Without the private key the backups are useless, and nobody can recover it.**

```sh
gpg --quick-generate-key "GastroScheduler backups" rsa4096 encr never
gpg --armor --output backup-key.asc     --export "GastroScheduler backups"
gpg --armor --output backup-private.asc --export-secret-keys "GastroScheduler backups"
```

`backup-key.asc` goes to `deploy/` on the server. Store `backup-private.asc` and its passphrase in two different places that are not the server, such as a password manager and a USB drive in a drawer. Then delete the file.

## Restore on the same server

For data that was damaged or deleted by mistake. If only **one company** is wrong, do not do this: everybody would go back to last night. Restore the backup in another place and copy what is missing by hand.

1. Choose the backup and bring it to the computer with the private key:

   ```sh
   ssh server 'cd gastroscheduler && sh deploy/compose.sh exec -T backup ls -lt /backups'
   ssh server 'cd gastroscheduler && sh deploy/compose.sh exec -T backup cat /backups/gastro-20270104T030000Z.dump.gpg' > backup.dump.gpg
   ```
2. Restore it:

   ```sh
   gpg --decrypt backup.dump.gpg | ssh server 'cd gastroscheduler && sh deploy/restore.sh --replace'
   ```

   On Windows use Git Bash: PowerShell damages binary data in `|` and `>`.

The new database is prepared apart. If the file is damaged, the application has not even stopped. The current one is not deleted: it stays as `gastro_before_…`, and the script says how to go back to it.

**Then, always:**

- **Change `SECRET_KEY`** in `.env.production` and `sh deploy/compose.sh up -d --no-build --wait`. Numbers of accounts are used again after a restore, so an old session could fit a new account. Everybody has to log in again.
- **Repeat the deletions** that were done after the backup, because the law requires them. Those of employees and of whole branches, with their team, are in the previous database:

  ```sh
  sh deploy/compose.sh exec db psql -U postgres -d gastro_before_… -c "SELECT created_at, company_id, action, entity_id FROM audit_entry WHERE action IN ('employee.erased', 'branch.deleted') ORDER BY id DESC LIMIT 50"
  ```

  Those of whole companies are in your own list (see [GDPR_AND_LEGAL_READINESS.md](GDPR_AND_LEGAL_READINESS.md)).
- Tell the customers from which hour their changes are missing. Emails that were waiting for more than a day are not sent.
- When everything is right, delete the previous one: `sh deploy/compose.sh exec db psql -U postgres -c 'DROP DATABASE gastro_before_…'`

## The server is lost

1. **First download the last copy** from the off-site bucket, with your own account and not with the key of the server. The new server will soon upload one of its empty database, with a later date.
2. A new server, prepared as in [DEPLOYMENT.md](DEPLOYMENT.md#what-is-needed).
3. Clone the repository and check out **the same version or a newer one** than the backup.
4. Put back `.env.production` from the password manager with a **new** `SECRET_KEY`, and `deploy/backup-key.asc`.
5. Change the DNS records to the new address, so that Caddy can obtain the certificate.
6. `sh deploy/update.sh`. It starts empty.
7. Restore the copy as above. `restore.sh` refuses one without companies.
8. If somebody could have entered the old server, follow *Security incident* in [OPERATIONS.md](OPERATIONS.md#security-incident) too.

## What can happen

| | What saves it | What is lost |
|---|---|---|
| The application stops | it restarts alone | nothing |
| The server restarts | everything starts alone; PostgreSQL recovers what was confirmed | nothing |
| An update is wrong | it goes back alone, or [by hand](DEPLOYMENT.md#go-back-later) | nothing |
| A manager deletes a published week | they restore the published version from the interface | what was not published |
| Somebody deletes a person or a branch | restore in another place and copy by hand | up to 24 h |
| The database is damaged | restore | up to 24 h |
| The server or the provider is lost | new server and the off-site copy | up to 24 h |
| An intruder deletes the server and its copies | the key of the server cannot delete the off-site copies, and Object Lock or the versions of the bucket keep them from being overwritten. **Without either of these, they can be lost** | up to 24 h |
| The private key is lost | **nothing.** Make a new one the same day, and a backup with it | every old backup |

## Rehearsal

Before the first customer, and then every three months, because the nightly trial does not test the private key nor the off-site copy:

1. Download the last copy **from the off-site bucket**.
2. Decrypt it with the private key **from where it is stored**, not the one of your computer.
3. Restore it on a staging server, open the application and look at one week.
4. Write down the date and how long it took. Delete the server: it has data of real people.

| Date | From | Time | Result |
|---|---|---|---|
| *pending* | | | |
