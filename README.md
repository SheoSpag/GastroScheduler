# GastroScheduler

Weekly shift planning for restaurants. The owner or the manager of a branch describes who works there, in which jobs and when each area is open, and the application plans the whole week with a constraint solver. The plan follows the rules that were set, and when a week is impossible it says which hours cannot be covered and how many people are missing. The manager corrects the draft, publishes it, and each employee sees their shifts on their phone.

- **Planner:** OR-Tools CP-SAT, no AI model involved. The same data always meets the same rules.
- **API:** FastAPI, SQLAlchemy 2, PostgreSQL, Alembic.
- **Interface:** plain ES modules and CSS, without dependencies or a build step. It works on phones, has light and dark themes, and prints the week. In Spanish, German, English, Turkish and Italian.
- **Accounts:** owners see their whole company, managers only their branch, employees only their own published shifts.
- **Time clock:** employees mark when they start, rest and leave, only at the branch: by its network or by where their phone is, which is compared and never saved.
- **Cover:** when somebody does not come, one button asks whoever is free and may work it. The manager chooses, and the shift passes to that person.
- **Publication:** drafts, versions, notices only to whoever is affected, and a record of who did what.

State: ready for an assisted pilot once the pending conditions are met. What is verified and what is not: [docs/PRODUCTION_READINESS_CHECKLIST.md](docs/PRODUCTION_READINESS_CHECKLIST.md).

## Run it on Windows

It needs Python 3.12 and PostgreSQL with an empty database.

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env
iniciar.cmd
```

Fill in `.env` before the last step. `iniciar.cmd` creates or updates the tables and starts the server on http://localhost:8000. The API documentation is at `/docs`: its **Authorize** button takes the email and the password of an account.

On other systems: `python -m app.db.migrate`, then `python -m uvicorn main:app --no-proxy-headers --reload`.

## Accounts

In development anyone can create a company from the login page. A new owner starts with a guide: it asks how the restaurant works, proposes what they do not know, and saves everything at the end, once they confirm it.

With an `ANTHROPIC_API_KEY` (of [Claude Console](https://platform.claude.com), never of a subscription) the guide can also be a chat with an assistant that fills in the same draft. Without it, or if it fails or reaches its limits, there are the questions. `.env.example` has its settings: the model, and the most that it can cost in 30 days.

From the console:

```
python -m app.cli create-owner --company-name "La Esquina"    a new company and its owner
python -m app.cli create-owner --company-id 1                 the owner of a company that has none
python -m app.cli reset-password                              for an owner who forgot it
```

They ask for the email and the password, so neither is left in the history of the console. `python -m app.cli --help` has the rest: customers, subscriptions, exports and deletions.

Owners create the accounts of their managers with a temporary password that is shown once and must be changed. Employees are invited from their page, by email or with a link that the manager hands over, and choose their own password.

Without a mail provider everything works except what needs email: verifying addresses, recovering a password alone and notices by email. In development, `MAIL_PROVIDER=log` writes the emails in the log.

Notices on a phone with the application closed are free and need one key: `python -m app.cli push-key` makes it, and it goes in `VAPID_PRIVATE_KEY`. Without it nobody is offered them. They, and the location of the time clock, only work on `https://` or on `localhost`; on an iPhone, only after adding the application to the home screen.

## Put it in production

A server with Docker 28 or newer, a domain, and an email account:

```
cp .env.production.example .env.production      and fill it in
sh deploy/update.sh                             installs it, and later updates it
```

It makes a backup before each update and goes back by itself if the new version does not work. Read [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) first: the backups need a key that is made on another computer.

In production the application refuses to start with a weak `SECRET_KEY` or without HTTPS, and `/docs` is disabled.

## How a week is planned

`POST /branch/{branch_id}/schedule/generate`

```json
{"week_start": "2027-01-04", "replace_existing": false}
```

`week_start` must be a Monday and defaults to the next one. Every schedule meets these rules. The limits are those of each company (*Ajustes → Reglas de turnos*), and these are the initial ones:

- The staff that each area needs at every hour it is open (its minimum, or that of the rush hours of each day), and never more than its maximum. Only the minimum of *management* may stay uncovered.
- Roles, blocked days, and one shift per employee per day.
- Pinned shifts stay as they are, and the rest is planned around them.
- Shifts of 4 to 8 hours (10 at most), 11 hours of rest between shifts, and at most 6 working days per week. An area that opens for less than 4 hours gets shifts as long as its opening.
- Never more than the contracted hours (`monthly_hours * 12 / 52` per week). If breaks are not paid, they do not count.
- A shift belongs to the calendar day on which it starts, also for blocked days. Shifts start from Monday to Sunday of that week, so an area with minimum staff cannot stay open from Sunday until 08:00 or later on Monday.
- The rest is counted with the times on the clock. On the night of March when the clocks go forward it is really one hour less: the review before publishing warns of it.

Among the schedules that meet them, it looks for these, in this order:

1. Who works *only* or *rather* in management leaves it only if some area cannot reach its minimum without them.
2. Management has the people that were asked for.
3. **The fewest hours in total.** The contract is a maximum: nobody gets a shift only to complete theirs. The review before publishing says who is below their contract and by how much.
4. Those hours go first to who has the larger contract, among people with the same roles and availability, and in equal parts among equal contracts.
5. Each one in the role they prefer, and then on the days and in the part of the day they prefer.
6. A staff that goes up and down with what is needed, without an hour with too many people where two shifts overlap.

They are defined in `app/utils/shift_rules.py`, and the order in `services/scheduler.py`. People who are 16 or 17 are not planned: their shifts are written by hand, with their own limits. If the minimum staff cannot be covered, not even with shifts that start or end every half hour, nothing is saved and the response (422) lists the uncovered hours. `replace_existing` deletes the shifts of the branch in that week, except the pinned ones. What employees see does not change until it is published.

How many people are needed is written in *Planificador → Cuánta gente hace falta*, by area, day and hour. Saying whether a day is quiet, normal or busy only proposes numbers (`POST /branch/{id}/demand/proposal`): what is saved (`PUT /branch/{id}/demand`) is what is on screen, and it is what the planner uses.

A usual week takes from less than one second to a few; one where the people barely suffice can take up to a minute. `status` is `optimal` when it is proven that nobody can cover the same with fewer hours, and `feasible` when there was no time to prove it. If the contracted hours barely reach the hours to cover, especially with a large team, the solver may be unable to decide in time; it then answers 503 and saves nothing, instead of guessing.

The minimum staff is per area, not per role: a job that must always be covered, such as a cook, needs its own area.

An area works during its own hours, limited by the branch's hours for that day (`week_day` 0 is Monday). Equal opening and closing times mean "no restriction", a closing time earlier than the opening one means the next day, and `is_closed` closes the branch that day.

Manual shifts follow the same rules, except the staffing, minimum length, weekly days and contracted hours limits. Before publishing there is a warning if there are too few people, too many days or more hours than the contract; not if a shift is very short or if there are more people than the maximum.

**It does not guarantee that a week is legal.** What is not checked is listed in the interface and in [docs/GDPR_AND_LEGAL_READINESS.md](docs/GDPR_AND_LEGAL_READINESS.md#working-time). The hours really worked are apart, in *Horas*: what each person marked, next to what was planned.

## Security

- The browser keeps the session in an `HttpOnly` cookie, so a script cannot read it. Every change also needs a header and an origin that other sites cannot send. API clients use `POST /auth/token` and `Authorization: Bearer`.
- Logging out, changing the password or disabling an account ends all its sessions at once.
- Every route needs an account unless it is in the short public list; a test goes through all of them. What belongs to someone else answers exactly like what does not exist.
- Attempts to log in are limited, without letting a stranger lock an account out of its usual devices.
- What was tried and what remains: [docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md).

## Where things are

| | |
|---|---|
| `services/scheduler.py` | the planner: it knows nothing about the database or the web |
| `services/assistant.py` | the assistant of the guide: its instructions and the call to Claude. It only proposes; `app/crud/assistant.py` checks and limits it |
| `app/auth/` | sessions, limits of attempts, and `scope.py`, what each account can see |
| `app/crud/`, `app/routes/`, `app/schemas/` | rules, endpoints and validation of each resource |
| `migrations/` | versions of the database |
| `web/` | the interface; its [README](web/README.md) lists screens, modules and what is missing |
| `app/worker.py`, `app/mail/`, `app/push.py` | emails, notices on the phone, retries and cleaning |
| `deploy/` | update, restore and backups of the server |
| `e2e/restaurant.py` | a restaurant from its sign-up to a change in a published week, in a real browser. `e2e/claude.py` takes the place of Claude |
| `scripts/smoke.py`, `.github/workflows/ci.yml` | checks of a complete deployment |
| `docs/` | [architecture](docs/ARCHITECTURE.md), [decisions](docs/ARCHITECTURAL_DECISIONS.md), [operation](docs/OPERATIONS.md), [recovery](docs/DISASTER_RECOVERY.md), [tests](docs/TESTING_REPORT.md), [legal](docs/GDPR_AND_LEGAL_READINESS.md), [business](docs/SAAS_READINESS.md), [audit](docs/PRODUCTION_AUDIT.md) |

## Tests

```
python -m pytest
```

They use a temporary SQLite database. With `TEST_DATABASE_URL` they use PostgreSQL and also try migrations and simultaneous requests; **that database is emptied**, and its name must contain `test`. GitHub Actions runs both, the scenario of a restaurant on three browsers, and a whole deployment with an update, a failed update and a restore.

## Known limits

- One process: the limits of attempts and of simultaneous generations are kept in its memory.
- One shift a day for each person. Split shifts cannot be entered.
- Two people cannot share one shift, nor can half of a shift be covered by somebody else.
- The translations were not read by native speakers.
- An email address belongs to one account in the whole platform.
- Existing shifts are not removed when a day is blocked or closed later: the review before publishing shows them.
