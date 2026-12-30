# Testing report

Results of 30 December 2026, on Windows 11, Python 3.12 and PostgreSQL 17. GitHub Actions has the same checks, and **has not run them yet** on this branch.

| | Result |
|---|---|
| Automatic tests with PostgreSQL | **612 passed**, 0 failed |
| The same with SQLite | 591 passed, 21 skipped (they need PostgreSQL) |
| A restaurant from beginning to end | 19 of 19 steps, on Chrome, Firefox and WebKit (the engine of Safari) |
| 29 screens, on a computer and a telephone | none wider than the screen, no errors in the page |
| `ruff`, `shellcheck`, `pip-audit` | nothing |
| Backup on a local PostgreSQL | made, restored, encrypted, copied, decrypted and refused when damaged |
| **A real deployment, restore and email** | **pending** |

Nothing was removed from the 383 tests that existed. Those that changed did so because the rule had changed, such as the answer of a new field.

## What each one covers

| Tests | Files |
|---|---|
| Every route as nobody, employee, manager, owner and another company; ids in the body; the record of activity (218) | `test_permissions.py` |
| Login, links by email, sessions, invitations, end of the subscription (48) | `test_auth.py`, `test_accounts.py` |
| Limits of attempts (18) | `test_rate_limit.py` |
| Planner: rules, nights, rush hours, breaks, impossible weeks and their explanation, large teams (70) | `test_scheduler.py`, `test_schedule.py` |
| Publication, versions, changes, requests, announcements, minors, clock changes (31) | `test_publication.py` |
| Simultaneous requests, migrations and going back one version, only with PostgreSQL (21) | `test_postgres.py` |
| Queue of emails, retries, cleaning, alerts, health (22) | `test_worker.py` |
| Settings of production, headers, CSRF, errors (55) | `test_config.py`, `test_web.py` |
| Update, going back and restore, with a simulated `docker` (10) | `test_deploy_scripts.py` |
| Companies, branches, areas, jobs, people, absences, console (103) | the others |
| Imports of the interface and translations (16) | `test_interface.py` |

## The scenario of a restaurant

`e2e/restaurant.py` opens a real browser. Next to each step, its number in the initial brief:

1. A company signs up and verifies its email (1) · 2. A branch with hours (2) · 3. Areas, jobs and rush hours (3) · 4. Employees invited, with and without email (4) · 5. They activate their account, one of them in German (5) · 6. A manager enters and records an absence (6) · 7. Generates the week (7) · 8. Corrects the draft (8) · 9. Reviews it · 10. Publishes it (9) · 11. Employees are told (10) · 12. They see it on a phone (11) · 13. One asks for holidays (12) · 14. The manager approves (13) · 15. Changes the published week (14) · 16. Only whoever is affected is told (15) · 17. The owner changes the rules (16) and sees who did what · 18. **Another company and an employee reach nothing** · 19. The owner changes their email.

It fails if a page writes any error in the console. It found a real fault: Safari stopped responding in *Tu cuenta*.

## Several at once

| | Result |
|---|---|
| Two people publish the same week | 201 and 409. There is one version |
| Editing while somebody publishes | nothing is lost, nor published without being seen |
| A link opened several times at once | works once |
| Five equal requests of an employee | one is saved |
| Two threads sending emails | each email goes out once |
| Two employees' shifts at once, planning while editing | the rules are respected |

## Failures caused on purpose

| | Result |
|---|---|
| The database is closed | 503 in 35 to 45 ms, and it recovers alone |
| Connections cut while planning | nothing half done |
| The mail server does not answer | publishing takes 54 ms all the same; the emails wait |
| An email that cannot be made | the others go out |
| A damaged backup | refused, before stopping anything |
| A new version that does not start (simulated) | the previous one comes back |

## Speed

60 people, 52 weeks and 15,600 shifts, on a laptop with 8 GB:

| | |
|---|---|
| Plan a week (300 shifts) | 436 ms |
| Review, publish, restore a version | 51, 112 and 129 ms |
| Shifts of a week, of two months | 16 and 63 ms |
| Export everything (6 MB) | 1.9 s |
| Screens | 11 to 546 ms |
| Memory of the application | 151 MB |

The worst cases of the planner (everybody can work everywhere and the hours barely suffice): 40 people in 3 areas that need two each hour, 4 s, and 21 s with unpaid breaks; 60 in 4 areas, 6 and 22 s; 60 in 5 areas that need three, it gives up after some 27 s and says so, without saving anything.

Not tried: dozens of companies at the same time. The first limit will be the planner, with two turns for the whole server.

## Not tried

- Docker, Caddy, HTTPS and the scripts on a real server. The simulated `docker` tries the decisions of the scripts, not Docker.
- A real mail provider, nor the spam folder.
- A real iPhone. WebKit on Windows is the same engine, not the same telephone.
- Screen readers. Names, roles, focus and keyboard were looked at, and publishing works only with the keyboard.
- A real restaurant with its real team. It is the most important one that is missing.

## Repeat it

```sh
python -m pytest                                                               SQLite
TEST_DATABASE_URL=postgresql://…/gastro_test python -m pytest                  that database is emptied
pip install -r e2e/requirements.txt && playwright install
python e2e/restaurant.py --url http://localhost:8000 --log server.log          a throwaway server: see the file
```
