# Architecture

One Python process and one PostgreSQL. There are no queues nor caches, and the only other service, Claude, is optional: one person operates this, and the size of the first customers does not need them.

```
browser ── HTTPS ── Caddy ── app (FastAPI, one process) ── PostgreSQL 17
                              ├─ requests, in threads          ▲
                              ├─ planner (OR-Tools), 2 at once │
                              ├─ background thread: notices ───┘ ── SMTP, and Google, Apple, Mozilla or Microsoft for those of the phone
                              └─ chat of the guide, with a key ─── API of Anthropic
                    backup (every night) ── PostgreSQL, off-site bucket, external monitor
```

## Layers

| | |
|---|---|
| `main.py`, `app/web.py` | the application, errors, headers, log of requests |
| `app/routes/` | which address does what and who may use it. No logic |
| `app/schemas/` | what is accepted and what is returned |
| `app/crud/` | the rules of each thing, with its transaction |
| `app/auth/` | sessions, links by email, limits of attempts, and `scope.py`: **what each account can see** |
| `services/scheduler.py` | the planner. It knows nothing about the database or the web |
| `services/assistant.py` | the assistant of the guide: instructions, shape of its answer, call to Claude. It knows nothing about the database either |
| `app/utils/shift_rules.py` | the working-time rules, shared by the planner and by manual shifts |
| `app/utils/demand.py` | the first guess of how many people each hour of a day needs |
| `app/utils/setup.py` | the usual areas, roles and hours that the guide suggests |
| `app/worker.py`, `app/mail/`, `app/push.py` | emails, notices on the phone and hourly cleaning |
| `app/cli.py` | administration of the platform, only from the server |
| `web/` | the interface: [its own README](../web/README.md) |

SQLAlchemy is used **synchronously**: the requests run in threads. (The initial brief said asynchronous; it never was, and changing it would bring nothing at this size.)

## Data

`company` → `branch` → `area` → `role` → `shift` ← `employee`, and each `account` belongs to one company.

- `shift` is the **working copy** that managers edit. `schedule_version` and `published_shift` are what employees see: copies that are never changed. See [D1](ARCHITECTURAL_DECISIONS.md#d1-draft-and-published-weeks).
- `account.role` is `owner` (whole company), `manager` (one branch) or `employee` (their own shifts). Constraints in the database keep each one with the data it needs.
- `lock` is an absence (wish, holiday or sick), `time_off_request` what an employee asks for, `area_peak` the hours that need another number of people than the minimum of the area. `day_settings` keeps how busy each day is, which only serves to propose those numbers.
- `time_entry` and `time_break` are what each person really worked. What was planned is copied there, because it can change later. `lock.missed_minutes` are the hours that somebody was going to work and did not.
- `cover_request` and `cover_answer`: a shift that somebody cannot work, who was asked and what they said.
- `push_subscription` is a browser that wants notices, and `push` their queue.
- `mail` is the queue of emails, `notification` the ones of the portal, `audit_entry` who did what.
- Shifts are kept in the local time of the restaurant, without offset, and the company has a time zone. The rest is in UTC.

## How a request is protected

1. **Limits**: body of 1 MB, known host names, attempts by address and account.
2. **CSRF**: every change needs a header and an origin that other sites cannot send.
3. **Session**: signed cookie, compared with `token_version` in the database, so closing a session works at once.
4. **Role**: `get_account` refuses employees, and `get_employee_account` everyone else. All the private routes are in one router that demands it.
5. **Company**: every query starts in `visible()`, which only returns what belongs to the company, or to the branch for a manager. An unknown role gets nothing. What belongs to somebody else answers 404, like what does not exist.
6. **Subscription**: when it ends, only a short list of routes may write.

A test goes through **every** route as nobody, employee, manager and owner of another company, and fails if a new route is not in its list.

## Two people at once

- Whoever generates or publishes holds the branch alone (`FOR NO KEY UPDATE`), and whoever edits holds it together with others (`FOR SHARE`). Nobody waits: they get a 409 at once.
- Publishing sends the mark of what was reviewed: the shifts, their breaks and every error. If one of them has changed, 409 and it is reviewed again. A new *warning*, such as an hour with too few people, does not stop it.
- A shift has a version, which the interface always sends: whoever saves over another person's change gets a 409.
- Swapping two shifts (`app/crud/swap.py`) is one operation with both versions: the rules are checked on how the two end up, and either both change, together with the roles that were missing, or nothing does. Rows are always locked in the same order.
- Absences of several days and people (`app/crud/absence.py`, `PUT /branch/{id}/absences`) are one operation too. The request says which absence and which shifts it knew of on those days: if there is another one, it answers 409 and saves nothing, so nothing is ever covered without having been seen. The answer carries the request that undoes it, with the reason, the note and the request of the employee that each absence came from.
- The guide of a branch (`app/crud/guide.py`) keeps its answers in a draft with a version, so two tabs do not overwrite each other. The draft configures nothing. Confirming it holds the branch alone and creates hours, areas, roles, peaks and rules in one transaction, with the same functions as the forms; what the branch already has is left as it is.

## The time clock

To start or leave, somebody has to be at the branch. The server knows it by the public address of the network, if it is one of those of the branch, or by where the telephone says it is. **The place is compared and forgotten**: only *location*, *network*, *nothing* or *manager* is kept. It is not a proof: whoever wants to can make their telephone lie. If neither works, they ask for it, the hour is noted and a manager approves it.

- 50 metres by default, from 25 to 1000. Up to 30 more count in favour, according to the accuracy that the telephone itself declares; if it does not know where it is within 200 metres, it is not accepted.
- An owner or a manager can only add the network that they are using at that moment. In many connections that address changes, so the location is the way that lasts.
- Somebody has one running entry at most (a unique index). After 16 hours it is closed without an end, and a manager completes it. The times are kept in UTC: the minutes are the real ones also on the nights when the clocks change.

## When somebody does not come

`POST /shift/{id}/cover` blocks that day for who is missing and asks the others. The candidates pass the same rules as a manual shift (`find_problems`), and those who would go over their contract or the weekly limit are shown with a warning. The notice says area, day and times, **never who is missing nor why**. Whoever answers yes does not get the shift yet: the manager chooses, and then in one transaction the shift changes hands in the working copy and in a new published version, the hours of who is missing are noted apart, and the others are told that it is solved. If anything that was seen changed meanwhile, 409.

## The assistant of the guide

It is a second way of filling in the same draft, on top of the questions, never instead of them.

- **It cannot do anything.** It has no tools. It answers with a fixed structure (what changes in the days, areas, management and rules, what it did not understand, and its reply), and `app/crud/assistant.py` checks each change with the limits of the forms. What does not fit is not saved: it goes to the list of what is still to be asked. Only the owner sets up the branch, by confirming the summary.
- **What it is sent**: the instructions, that chat, and the draft of that branch with the names of its areas. Never people, wages, absences or other companies. What the app knows goes in a separate message of the system, so nobody can write in its place.
- **What it can cost**: 40 messages of 1,000 characters for each guide, 10 a minute for each company, and a limit in dollars for each company and for all of them in 30 days. The most that an answer can cost is counted *before* asking for it, and corrected afterwards, so several at once cannot go over the limit. If there is no answer in time, the highest cost stays: it may have been charged.
- **While it thinks** it holds no row, no transaction and no connection, and at most eight wait at once. If somebody changed the guide meanwhile, 409. An answer takes some seconds and up to 40; if Claude is busy it is tried once more.
- The log says that it failed and with which code, never what was written.

## Emails

The change and its email are written in the same transaction, so there is not one without the other. The queue has the kind and the account, **never the link**, which is signed when sending. The thread takes them with `SKIP LOCKED`, sends them outside the transaction, and tries again for some eight hours. A crash can repeat one, never lose it. The notices on the phone go the same way, in their own queue; they are encrypted for each browser, the server only writes to the four known services, and a browser that no longer wants them is forgotten.

## Limits of this design

| | When it matters | What to do |
|---|---|---|
| One process: the limits of attempts and the turns of the planner are in its memory | when one server is not enough | Redis or a table, and then several processes |
| Two plans at once in the whole server | dozens of customers planning on the same Sunday night | a queue and a separate process |
| Isolation only in the application | many customers or a security certification | PostgreSQL row-level security, as a second barrier |
| Some seconds without service in each update | contracts with a guaranteed availability | two processes behind Caddy |
| Some rules are written twice: Python decides and JavaScript warns earlier (`hours.js`) | when a rule changes | change both. If they differ, the server's answer wins |

Measured with 60 people, 52 weeks and 15,600 shifts: [TESTING_REPORT.md](TESTING_REPORT.md#speed). How the interface loads fast without a build step: [its README](../web/README.md#loading-fast-without-a-build-step).
