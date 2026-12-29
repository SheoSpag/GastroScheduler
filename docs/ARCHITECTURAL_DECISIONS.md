# Architectural decisions

Status: PROPOSAL of the lead architect, before review.

Facts that limit every decision: one operator with no on-call team; no customers yet; one FastAPI process (synchronous
SQLAlchemy, not async as the brief assumed); PostgreSQL 17; vanilla JS interface without a build step; 383 tests that must keep passing.

## D1. Draft and published schedules
- **A (proposed). `shift` stays as the working copy; publishing copies the week into immutable `schedule_version` + `published_shift` rows.** Employees only ever read published rows. The diff compares the week with its last version by (employee, day), which is unique because nobody works two shifts in a day. A `schedule_week` row (branch, monday, revision) counts changes; publishing sends the revision that was previewed and fails with 409 if it moved. Shifts also get a `version`, checked when the client sends it.
- B. A `status` column on `shift` and copy-on-write of published ones. Every existing query, rule and the solver would have to choose which copy they mean.
- C. A JSON snapshot per version. Simple, but cannot be queried by employee or cleaned for GDPR easily.

## D2. Employee access
- **A (proposed). A third role `employee` in the existing `account` table**, linked to one employee, activated with a single-use invitation where they choose a password. FK `(employee_id, branch_id)` with ON UPDATE CASCADE keeps the tenant consistent in the database. Every existing private route rejects this role by default; the portal is a separate `/me` router that never takes an employee id. If there is no mail provider the manager gets the link to hand over.
- B. Passwordless links by email on each login. Depends completely on email, which many kitchen staff do not check, and on a delivery that is not proven yet.
- C. A permanent secret link per employee. Rejected: it is a bearer credential that ends in group chats.
- Known limit of A: an email belongs to one account in the whole system, so somebody who works for two customers needs two addresses. A membership table would solve it but touches every query.

## D3. Tokens for password reset, invitation and change of email
- **A (proposed). Signed tokens (the existing JWT helper) that include `token_version` and a purpose.** Using one adds one to `token_version`, so it and any other become invalid: single use with no table. 60 minutes for resets, 7 days for invitations.
- B. A table with hashed random tokens. Independent of SECRET_KEY and revocable one by one; costs a table, cleaning and more code.

## D4. Email and notifications
- **A (proposed). Transactional outbox in PostgreSQL**, sent by a background thread of the same process (`FOR UPDATE SKIP LOCKED`, retries with backoff, content erased once sent). Providers behind one function: SMTP (any EU provider), Maileroo (existing) and `log` for development. In-app `notification` rows are written in the same transaction as the change.
- B. Keep `BackgroundTasks`: messages are lost on a restart or when the provider fails.
- C. Celery/RQ + Redis: two more services to run and back up for a few hundred emails a day.

## D5. Backups
- **A (proposed). A `backup` container: `pg_dump` every 6 hours, checked with `pg_restore --list`, encrypted with a GPG public key (the private one is not on the server), copied off-site with rclone when configured, daily/weekly/monthly retention, and an automatic weekly restore into a temporary database.** Each run is written in `job_run`; the application emails the operator if there has been no good backup for too long.
- B. pgBackRest/WAL-G with point-in-time recovery: RPO of minutes, but much more to operate and test alone. Recommended through a managed PostgreSQL when there are several paying customers.
- C. Only provider snapshots: cheap, but same provider and not tested.

## D6. Platform administration
- **A (proposed). Command line on the server (`python -m app.cli`)**: companies, suspend, subscription, diagnostics, audit, export, deletion. Protected by SSH, separate from every web permission, and adds no attack surface.
- B. A web panel with its own accounts and TOTP. Better when somebody who is not technical gives support.

## D7. Audit trail
- **A (proposed). SQLAlchemy session events write `audit_log` rows** for the audited models, with the actor taken from the session, in the same transaction. Before/after only for shifts; for people and absences only which fields changed, never their values.
- B. Explicit calls in every function: easy to forget one.
- C. Database triggers: cover everything, but do not know the actor and have to be maintained in PL/pgSQL.

## D8. Tenant isolation
- **A (proposed). Keep the single `visible()` gateway**, make it fail closed for unknown roles, composite foreign keys, and a test that attacks every route with the ids of another company.
- B. PostgreSQL row-level security: a second barrier, but needs a session variable on every transaction, a non-owner database role and does not exist in the SQLite tests.

## D9. Scheduling rules
- **A (proposed). Per company, limited to a safe range**: longest shift (<= 10 h), rest (>= 10 h), days per week (<= 6), hours per week for manual shifts, notice before a week starts. Breaks are computed (30 min over 6 h, 45 over 9 h, configurable) and shown. Presence time counts as working time: conservative with respect to the German ArbZG. The product says which rules it checks and never says "legal".
- B. A country rule engine. Too much for the first customers.

## D10. Subscriptions
- **A (proposed). Our own state machine (`trialing, active, past_due, canceled, expired`) in `subscription`, off by default (`BILLING_ENABLED`), with Stripe as an adapter**: signed webhooks, idempotent `billing_event`, hosted checkout and portal, so no card data touches us. An expired company is read-only; its employees can still see what is published. Bank transfer customers are managed with the CLI. No prices or limits are invented: a plan is a row with optional limits.
- B. Merchant of record (Paddle, Lemon Squeezy): handles EU VAT, costs about 5 % + 0.50 EUR.
- C. Nothing until there is a customer.

## D11. Deleting
- Employees can be marked as inactive (kept in history, excluded from planning, access closed); the present delete remains as the permanent erasure. A company is deleted 14 days after its owner asks for it, and it can be cancelled meanwhile.

## D12. Hosting
- **A (proposed). One EU VPS with the existing Docker Compose** (about 5-10 EUR a month) plus an external uptime check and off-site backups.
- B. PaaS + managed PostgreSQL (30-60 EUR a month): point-in-time recovery and less to operate. The next step.

## D13. Time zone
- `company.time_zone` (IANA name) decides "today". Shifts stay in local time without offset. On the two nights a year when the clock changes, a rest is one hour shorter or longer than shown.
