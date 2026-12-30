# Production audit

What was wrong when this work started (commit `cf30dea`), what the audits of the new version found (`67504f0`), and what happened with each thing. **No finding of P0 or P1 is open in the code.** What is open is at the [end](#open).

**Method.** Three rounds. In the first, the lead architect went through the whole repository while an independent reviewer, a security engineer and a product analyst did it separately. In the second, with the work done, three other independent audits (architecture, QA and security) tried to break it, on PostgreSQL 17, with a browser and a simulated mail server. In a third one, two more reviewed the corrections. The findings that say *reproduced* were executed, not only read.

Severity: **P0** security or data loss that is critical · **P1** essential for production · **P2** important · **P3** improvement.

## What was already good

The planner, the isolation between companies (every query passes through one function, and a test attacks every route), the sessions that close at once, the protection against CSRF and XSS, and the migrations in a single transaction. None of it was rewritten.

## First round: what was missing

| Id | Sev. | Finding | Evidence | Where | Solution | Verified by |
|---|---|---|---|---|---|---|
| A1 | P1 | Every change was visible at once. There was no draft nor publishing | `shift` was the only copy | `app/crud/shift.py`, `schedule.py` | versions that are never changed ([D1](ARCHITECTURAL_DECISIONS.md#d1-draft-and-published-weeks)) | `test_publication.py`, end-to-end 9–17 |
| A2 | P1 | Employees had no access: the week was printed | there was no such role | whole application | portal under `/me` ([D2](ARCHITECTURAL_DECISIONS.md#d2-access-of-employees)) | `test_accounts.py`, `test_permissions.py`, end-to-end 5, 11–13 |
| A3 | P1 | An owner who forgot the password depended on the console | `app/cli.py` | accounts | link that works once and lasts 60 minutes | `test_accounts.py` |
| A4 | P1 | Emails were lost on a restart or if the provider failed | `BackgroundTasks` | `auth_routes.py` | queue in the database, with retries ([D4](ARCHITECTURAL_DECISIONS.md#d4-emails-and-notices)) | `test_worker.py` |
| A5 | P1 | Backups were a command in the README | — | deployment | every night, tried and encrypted ([D5](ARCHITECTURAL_DECISIONS.md#d5-backups)) | local rehearsal; on a server, pending |
| A6 | P1 | **Somebody could register another person's address** and keep the account once they opened the link (reproduced) | `crud/account.py:45` | sign-up | the password is asked for on opening it, and unverified accounts expire after 48 h | `test_accounts.py`, `test_worker.py` |
| A7 | P1 | **One company could stop the planner for all** (reproduced: 429 for another one; 180 s and 536 MB with 150 areas) | `crud/schedule.py:15`, `scheduler.py` | planner | one turn for each company, a real deadline, limits of size | `test_schedule.py`, `test_scheduler.py` |
| A8 | P1 | An unknown role was treated as a manager (it would have shown wages with the new role) | `auth/scope.py:40` | permissions | an unknown role gets nothing | `test_permissions.py` |
| A9 | P1 | The same minimum of staff for Tuesday noon and Friday night | `services/scheduler.py` | planner | rush hours by day and time | `test_publication.py` |
| A10 | P1 | Planning again deleted what had been arranged by hand | `crud/schedule.py:58` | planner | pinned shifts | `test_publication.py` |
| A11 | P1 | Pesos and the time of Buenos Aires, fixed | `format.js`, `docker-compose.yml:40` | everything | currency and time zone of each company | `test_accounts.py`, `test_postgres.py` |
| A12 | P2 | The application was superuser of the database | `docker-compose.yml:10` | deployment | a user of its own | CI (pending) |
| A13 | P2 | No limits of memory nor of logs | `docker-compose.yml` | deployment | limits in each container | configuration only |
| A14 | P2 | Deleting an area or a job deleted its shifts without a warning (reproduced) | `role.py:33`, `area.py:42` | rules | the interface warns, the record says how many, and what was published stays | `test_publication.py` |
| A15 | P2 | Working hours could not be changed, and there were no breaks nor minors | `shift_rules.py` | rules | rules of each company, breaks, people of 16 or 17 | `test_publication.py`, `test_scheduler.py` |
| A16 | P2 | Visitors with IPv6 would have shared the limit of attempts | `rate_limit.py:122` | security | IPv6 in the network, counted by /64 | `test_rate_limit.py` |
| A17 | P2 | No record of who did what | — | everything | `audit_entry` ([D7](ARCHITECTURAL_DECISIONS.md#d7-record-of-activity)) | `test_permissions.py` tries every route |
| A18 | P2 | Packages without fixed versions of what they need, movable images | `requirements.txt` | supply chain | lock files with hashes, digests, `pip-audit`, Dependabot | CI `code` |
| A19 | P2 | Nobody was told when something failed | — | operation | JSON log, `/health`, alerts, external monitor | `test_worker.py`, `test_web.py` |
| A20 | P2 | No export nor real erasure, nor keeping for a limited time | — | GDPR | export by person and company, retention | `test_resources.py`, `test_worker.py` |
| A21 | P3 | A formula inside a name could be executed by a spreadsheet | `csv.js:5` | export | made harmless also after separators | by the security audit, with 12 formulas |
| A22 | P3 | `NUL` characters in a user name gave a 500 | login | validation | 401 | `test_auth.py` |

## Second round: mistakes in the new version

| Id | Sev. | Finding | Solution | Verified by |
|---|---|---|---|---|
| B1 | **P0** | The first deployment could not finish: the backup ran before there were tables | it waits for the application, and tries again after a failure | `test_deploy_scripts.py`, CI (pending) |
| B2 | **P0** | A restore left the site down: it did not know which version to start | `.deployed` and `compose.sh`, and it checks before stopping anything | the same |
| B3 | P1 | An update without `.deployed` made no backup | the database decides, not the file | the same |
| B4 | P1 | Going back lost its settings, and the older code could not add accounts to the new tables | they are written down, and the database has the default. The code before this release cannot be used ([limit](DEPLOYMENT.md#go-back-later)) | the same; the default, with `test_postgres.py` |
| B5 | P1 | The breaks of minors were those of adults | 30 minutes over 4.5 h and 60 over 6 | `test_publication.py` |
| B6 | P1 | "Cumple todas las reglas" promised more than what is checked | a list of what is **not** checked, in the interface | by eye |
| B7 | P1 | The planner ignored that breaks were not paid | it plans paid hours | `test_scheduler.py` |
| B8 | P1 | An email with a rare character stopped the emails of **everyone** (reproduced) | each one apart, and those characters are refused | `test_worker.py`, `test_resources.py` |
| B9 | P1 | An employee could download drafts and the notes of managers (reproduced) | not in their own export | `test_publication.py` |
| B10 | P1 | The documents that the scripts mention did not exist | these ones | — |
| B11 | P2 | Accepting one error on publishing accepted new ones | the errors are part of what was reviewed | `test_publication.py` |
| B12 | P2 | Past shifts were judged by today's data | not the state of the person | `test_publication.py` |
| B13 | P2 | The rest on the nights when the clock changes was wrong | real time | `test_publication.py` |
| B14 | P2 | Rejecting on an old screen cancelled an approval | 409 | `test_publication.py` |
| B15 | P2 | Announcements without a limit (900 in 13 s) | 20 an hour, and emails of accounts go first | `test_publication.py`, `test_worker.py` |
| B16 | P2 | A manager could take the account of an employee by inviting another address, without them knowing | the old address is told, and it is recorded | `test_accounts.py` |
| B17 | P2 | Confirming a change of email did not ask for anything | it asks for the password | `test_accounts.py`, end-to-end 19 |
| B18 | P2 | Nobody knew that an invitation had not arrived | it is shown to the manager | `test_worker.py` |
| B19 | P2 | An invitation kept an address for ever | deleted when it expires | `test_worker.py` |
| B20 | P2 | The portal did not show a week published while it was open | it is read again | by hand |
| B21 | P2 | **Safari stopped responding in "Tu cuenta"** (found by the end-to-end test on WebKit) | CSS columns | end-to-end on WebKit |
| B22 | P2 | Backups could be only on the server without anyone deciding it | mandatory, or `none` written on purpose | `docker-compose.yml` |
| B23 | P3 | Restoring ran the file as administrator | as the application | CI (pending) |
| B24 | P3 | Others: pinning a shift with a problem, publishing without changes, a person who worked today, texts without translation, actions of the CI without a fixed version | corrected | tests of each one |

## Third round: the review of the corrections

Two reviewers who had not taken part looked for mistakes in the corrections, by executing them, and then checked these ones. Infrastructure and security: **approved**. Publication and documents: approved with the condition of C14, which is now corrected with its test. What it asked for on a real server is O1.

| Id | Sev. | Finding | Solution | Verified by |
|---|---|---|---|---|
| C1 | **P1** | If the database was still starting, the update took it for an empty one and made no backup | not answering stops the update | `test_deploy_scripts.py` |
| C2 | P2 | Repeating the version to which it went back left the site down | it remembers that it needs the newer tables | the same |
| C3 | P2 | On a new server, "the last copy" was soon the one of the empty database | order of the steps, and an empty copy is refused | the same, and [recovery](DISASTER_RECOVERY.md#the-server-is-lost) |
| C4 | P2 | A key that cannot delete can overwrite | Object Lock or versions, as a requirement | when it is contracted |
| C5 | P2 | A change of tables of more than 90 s would always have been undone | four minutes, as `update.sh` waits | configuration only |
| C6 | P2 | A shift that ended today became an error if that person left today, and going back to what was published deleted it | the moment counts, and not the day | `test_publication.py` |
| C7 | P2 | A shift with one accepted error hid the next one | all of them are shown | the same |
| C8 | P2 | Marking somebody as a minor did not publish their new break | the break is part of what is published | the same |
| C9 | P3 | The list and the panel marked past shifts of whoever left, and not those of a minor out of hours | the same rules as the server | by hand |
| C10 | P3 | The hours of somebody who left could not be corrected | yes, those that were already worked | `test_publication.py` |
| C11 | P3 | A manager could take the account of an employee in two steps without them knowing | removing the access is told to them | `test_accounts.py` |
| C12 | P3 | An email that could not be made was not shown to the manager | it is | `test_worker.py` |
| C13 | P3 | A failed update left the new version checked out; a restore could leave the site stopped; `BACKUP_HOUR=08` | corrected | `test_deploy_scripts.py`; the hour, by hand |
| C14 | P2 | Publishing again recorded today's break in shifts that were already worked, without showing it | they keep the one they had | `test_publication.py` |
| C15 | P3 | Those hours could not be corrected on the screen; one shift with two errors was counted as two; messages of the scripts | corrected | by hand, `test_deploy_scripts.py` |

## Open

Known, and accepted for a pilot:

| Id | Sev. | | When to solve it |
|---|---|---|---|
| O1 | P1 (operation) | **Nothing has run on a real server.** Neither the CI of this branch, nor Docker, nor a restore, nor a real email | before the first customer: the [rehearsal](DEPLOYMENT.md#rehearsal-before-the-first-customer) |
| O2 | P1 (business) | Legal texts and contract, language of managers, split shifts | [checklist](PRODUCTION_READINESS_CHECKLIST.md) |
| O3 | P2 | One shift a day for each person: split shifts (*Teildienst*) cannot be written | ask the first restaurant **before** selling. If they use them, it is the next work |
| O4 | P2 | Up to 24 hours can be lost | managed PostgreSQL, after the pilot |
| O5 | P2 | An address belongs to one account in the platform | when a person with two employers appears |
| O6 | P3 | The sign-up says if an address is registered | before `ALLOW_SIGNUP=true` |
| O7 | P3 | Two companies can use both turns of the planner | before `ALLOW_SIGNUP=true` |
| O8 | P3 | 100 failed attempts block an account from devices that it never used, for half an hour | if somebody abuses it. The usual device keeps working |
| O9 | P3 | Temporary passwords of managers do not expire until they are used | before many customers |
| O10 | P3 | The bell does not warn of changes that were not published in a week that was. The week itself does | later |
| O11 | P3 | An old `SECRET_KEY` and a test database are in the history of git | [SECURITY_AUDIT.md](SECURITY_AUDIT.md#what-remains) |
