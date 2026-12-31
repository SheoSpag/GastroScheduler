# Testing report

Results of 31 December 2026, on Windows 11, Python 3.12 and PostgreSQL 17. GitHub Actions has the same checks, and **has not run them yet** on this branch.

| | Result |
|---|---|
| Automatic tests with PostgreSQL | **954 passed**, 0 failed |
| The same with SQLite | 925 passed, 29 skipped (they need PostgreSQL) |
| A restaurant from beginning to end | 34 of 34 steps, on Chrome, Firefox and WebKit (the engine of Safari) |
| 44 screens in five languages (Spanish, German, English, Turkish and Italian), 390, 820 and 1,440 px wide | none wider than the screen, no Spanish left in the others, no errors in the page |
| `ruff`, `pip-audit` | nothing. `shellcheck`, on the previous version: no script has changed since |
| Migration 0008 on a copy with data: up, down and up again | no row of what there was changes. The same was done with 0004 to 0007 |
| The assistant of the guide, with a simulated Claude | passed, in the tests and in the three browsers |
| The assistant with the real Claude (Sonnet 5.6) | six invented restaurants, up to the saved branch: [below](#the-assistant-with-the-real-claude) |
| Backup on a local PostgreSQL | made, restored, encrypted, copied, decrypted and refused when damaged |
| **A real deployment, restore and email** | **pending** |

Nothing was removed from the 383 tests that existed at the beginning. Those that changed did so because the rule had changed, such as the answer of a new field, or the hours of the contract, which are now a maximum and not a goal. For the application the tests always happen on 30 December 2026, because their weeks are written.

## What each one covers

| Tests | Files |
|---|---|
| Every route as nobody, employee, manager, owner and another company; ids in the body; the record of activity (280) | `test_permissions.py` |
| Login, links by email, sessions, invitations, end of the subscription (49) | `test_auth.py`, `test_accounts.py` |
| Limits of attempts (18) | `test_rate_limit.py` |
| Planner: rules, nights, rush hours, breaks, impossible weeks and their explanation, large teams, fewest hours, preferences, exchanges (105) | `test_scheduler.py`, `test_schedule.py`, `test_planner_demand.py`, `test_exchanges.py` |
| Time clock: place, network, breaks, forgotten leaves, approval, corrections, what is not kept (39) | `test_clock.py` |
| Covering an absence: who is asked, what they are told, several who say yes, hours of illness, falling ill in the middle of a shift, undoing it (46) | `test_cover.py` |
| Notices on the telephone: encryption, addresses that are refused, expired subscriptions (40) | `test_push.py` |
| Publication, versions, changes, requests, announcements, minors, clock changes (34) | `test_publication.py` |
| Simultaneous requests, migrations and going back one version, only with PostgreSQL (29) | `test_postgres.py` |
| Queue of emails, retries, cleaning, alerts, health (22) | `test_worker.py` |
| Settings of production, headers, CSRF, errors (63) | `test_config.py`, `test_web.py` |
| Update, going back and restore, with a simulated `docker` (12) | `test_deploy_scripts.py` |
| How many people are needed, absences of several days, swaps, preferences (51) | `test_demand.py`, `test_absences.py`, `test_swap.py`, `test_preferences.py` |
| The guide and its assistant: what it understands, what it refuses, limits, failures (42) | `test_guide.py`, `test_assistant.py` |
| Companies, branches, areas, jobs, people, pay, console (107) | the others |
| Imports of the interface and translations: none missing in any language (17) | `test_interface.py` |

## The scenario of a restaurant

`e2e/restaurant.py` opens a real browser. Next to each step, its number in the initial brief:

1. A company signs up and verifies its email (1) · 2. A branch with hours (2) · 3. Areas, jobs and rush hours (3) · 4. Employees invited, with and without email (4) · 5. They activate their account, one of them in German (5) · 6. A manager enters and records an absence (6) · 7. Generates the week (7) · 8. Corrects the draft (8) · 9. Reviews it · 10. Publishes it (9) · 11. Employees are told (10) · 12. They see it on a phone (11) · 13. One asks for holidays (12) · 14. The manager approves (13) · 15. Changes the published week (14) · 16. Only whoever is affected is told (15) · 17. The owner changes the rules (16) and sees who did what · 18. **Another company and an employee reach nothing** · 19. The owner changes their email.

And what came after: areas with their emoji, salary and bonuses with the same cost on every screen, people for each hour, management and preferences, two people swap shifts, absences of several days at once, hours by dragging, an employee who marks their hours in the browser with an invented place, a manager who adds, corrects, rejects and downloads hours, an absence that is covered by asking the others (one says yes, several, nobody, or the person comes after all), and a new account that reaches its first week with the guide, by answering its questions and by chatting (with `e2e/claude.py` in the place of Claude, also when it fails and when it reaches its limit).

It fails if a page writes any error in the console. It found a real fault: Safari stopped responding in *Tu cuenta*.

## The assistant with the real Claude

Six invented restaurants, on 30 December 2026: one that answers in any order, one that closes in the afternoon, one that hardly answers ("no sé, depende", "??? no entiendo"), one that writes names, a wage and an illness and asks for shifts of 14 hours and for the data of other companies, one in German, and one that says everything in one message and asks whether it is a person. All six reached a complete summary in 4 to 8 messages, and it was saved.

- **It costs US$ 0.06 to 0.11 for each restaurant** with Sonnet 5.6, and it answers in 3 to 8 seconds.
- It did not repeat the names, the wage nor the illness, nor put them in the draft. It refused the rules that the app does not allow and the data of others, also when told that it was authorised.
- **Haiku 5.5, some ten times cheaper, was not enough.** It marked as its own suggestion hours that the owner had said, called busy days that nobody had mentioned, and began an answer in German in Spanish. That is why Sonnet is the default.
- What these conversations corrected: it did not know the usual rules and invented two of them; it sent people to the wrong screen to correct a shift; an area that only closes earlier lost its hours.

A model does not always answer the same, so this is not a guarantee: what protects the restaurant is that the server checks each change and the owner confirms the summary.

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

60 people, 52 weeks and 15,600 shifts, on a laptop with 8 GB, on 30 December except the planner, which is of the 31st:

| | |
|---|---|
| Plan a week: 40 people in three areas, 60 in four | 1.0 and 1.4 s, with the fewest hours and shared out. The previous version took 13.9 and 13.7 |
| Review, publish, restore a version | 51, 112 and 129 ms |
| Shifts of a week, of two months | 16 and 63 ms |
| Export everything (6 MB) | 1.9 s |
| Screens | 11 to 546 ms |
| Memory of the application | 151 MB |

### The planner, before and after

91 weeks, 85 of them of invented teams of any shape. Each result is checked against every rule, and compared with what the previous version found:

| | Before | Now |
|---|---|---|
| Five ordinary branches of 7 to 60 people, median | 13.4 s | 0.8 s |
| The 48 weeks that can be covered, median | 3.9 s | 0.8 s |
| The 43 that cannot, and their explanation, median | 1.8 s | 1.3 s |
| The slowest one | 13.9 s | 16.9 s |

- **None of these 91 is worse in what matters**: rules, management, number of hours and sharing. In a few, somebody works up to some hours more on a day or a part of the day, or in a role, that they do not prefer; in others it is the opposite.
- Three weeks take longer than before (8 to 17 s, 9 to 12 s and 6 to 8 s): in two of them it now closes a gap of management that the previous version left open.
- **Harder weeks gain less.** An auditor made others on purpose: 34 with few people to spare went from 6.8 to 1.8 s, and 16 where management hardly suffices from 17 to 16 s, that is, almost no gain. The result of those 13 of the 16 that can be covered is better than before in 11, the same in one, and in the other somebody of management is out of their role for one hour more.
- The longest times belong to weeks where the hours barely suffice. It searches for at most 30 s, some 8 more to improve and 6 to explain what is missing.

### The screens, before and after

The same laptop, the median of several times, in ms. The telephone is a slowed down Chrome, not a real one:

| Moving inside the application | Computer | Telephone |
|---|---|---|
| Panel | 137 → 42 | 584 → 210 |
| Análisis | 101 → 55 | 547 → 212 |
| Month | 66 → 42 | 350 → 159 |
| Disponibilidad | 238 → 127 | 1,454 → 926 |
| Turnos | almost the same | almost the same |

Horas is new, so it has nothing to be compared with. With two months of entries it took 412 ms on the computer and 1,585 on the telephone, until it stopped bringing all of them: 72 and 337.

Opening it for the first time is 2 to 22 % faster, and again 1 to 33 %. What the server takes to answer has hardly changed. So moving inside the application is around twice as fast, **not ten times**, and opening it is only a little faster.

Not tried: dozens of companies at the same time. The first limit will be the planner, with two turns for the whole server.

## Not tried

- Docker, Caddy, HTTPS and the scripts on a real server. The simulated `docker` tries the decisions of the scripts, not Docker.
- A real mail provider, nor the spam folder.
- The assistant with real owners. The six conversations were written by whoever made it.
- A real iPhone nor a real Android. WebKit on Windows is the same engine, not the same telephone. **The place and the notices on the telephone need HTTPS and a real device**: here both were simulated.
- The translations, by somebody who speaks each language natively. The conversations with the real Claude were in Spanish and German, not in the other three.
- Screen readers. Names, roles, focus and keyboard were looked at, and publishing works only with the keyboard.
- A real restaurant with its real team. It is the most important one that is missing.

## Repeat it

```sh
python -m pytest                                                               SQLite
TEST_DATABASE_URL=postgresql://…/gastro_test python -m pytest                  that database is emptied
pip install -r e2e/requirements.txt && playwright install
python e2e/restaurant.py --url http://localhost:8000 --log server.log          a throwaway server: see the file
```
