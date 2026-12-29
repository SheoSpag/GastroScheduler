# GastroScheduler

Weekly shift planning for restaurants. The owner or the manager of a branch describes who works there, in which jobs and when each area is open, and the application plans the whole week with a constraint solver. No shift breaks a rule, and when a week is impossible it says exactly which hours cannot be covered and how many people are missing.

- **Planner:** OR-Tools CP-SAT, no AI model involved. The same data always meets the same rules.
- **API:** FastAPI, SQLAlchemy 2, PostgreSQL, Alembic.
- **Interface:** plain ES modules and CSS, in Spanish, without dependencies or a build step. It works on phones, has light and dark themes, and prints the week on one A4 page for a normal-sized team.
- **Accounts:** owners see their whole company, managers only their branch.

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

In development anyone can create a company from the login page. From the console:

```
python -m app.cli create-owner --company-name "La Esquina"    a new company and its owner
python -m app.cli create-owner --company-id 1                 the owner of a company that has none
python -m app.cli reset-password                              for an owner who forgot it
```

They ask for the email and the password, so neither is left in the history of the console. Owners create the accounts of their managers from the interface, with a temporary password that is shown once and must be changed.

Email verification is only required if a mail provider (Maileroo) is configured.

## Put it in production

It needs a server with Docker and a domain that points to it.

```
cp .env.production.example .env.production      and fill it in
docker compose --env-file .env.production up -d --build --wait
docker compose --env-file .env.production exec app python -m app.cli create-owner --company-name "La Esquina"
```

Caddy gets the HTTPS certificate and is the only service reachable from outside. The database is updated each time the application starts. To update, get the new version and repeat the second command.

Back up the database before every update, and regularly:

```
docker compose --env-file .env.production exec -T db pg_dump -U gastro -Fc gastro > backup.dump
```

In production the application refuses to start with a weak `SECRET_KEY` or without HTTPS, and `/docs` is disabled.

`python scripts/smoke.py https://your-domain` tries a whole deployment. It creates a test company, so use it on a test server with `ALLOW_SIGNUP=true`.

## How a week is planned

`POST /branch/{branch_id}/schedule/generate`

```json
{"week_start": "2027-01-04", "replace_existing": false}
```

`week_start` must be a Monday and defaults to the next one. Every schedule meets these rules:

- The minimum and maximum staff of each area, at every hour it is open.
- Roles, blocked days, and one shift per employee per day.
- Shifts of 4 to 8 hours, 11 hours of rest between shifts, and at most 6 working days per week. An area that opens for less than 4 hours gets shifts as long as its opening.
- Never more than the contracted hours (`monthly_hours * 12 / 52` per week). It gets as close to them as it can, in whole-hour steps.
- A shift belongs to the calendar day on which it starts, also for blocked days. Shifts start from Monday to Sunday of that week, so an area with minimum staff cannot stay open from Sunday until 08:00 or later on Monday.

The limits are defined in `app/utils/shift_rules.py`. If the minimum staff cannot be covered, not even with shifts that start or end every half hour, nothing is saved and the response (422) lists the uncovered hours. `replace_existing` deletes every shift of the branch in that week, including manual ones.

A small restaurant takes about a second; a branch with dozens of employees or open around the clock can take up to a minute. If the contracted hours barely reach the hours to cover, especially with a large team, the solver may be unable to decide in time; it then answers 503 and saves nothing, instead of guessing.

The minimum staff is per area, not per role: a job that must always be covered, such as a cook, needs its own area.

An area works during its own hours, limited by the branch's hours for that day (`week_day` 0 is Monday). Equal opening and closing times mean "no restriction", a closing time earlier than the opening one means the next day, and `is_closed` closes the branch that day.

Manual shifts follow the same rules, except the staffing, minimum length, weekly days and contracted hours limits.

## Security

- The browser keeps the session in an `HttpOnly` cookie, so a script cannot read it. Every change also needs a header and an origin that other sites cannot send. API clients use `POST /auth/token` and `Authorization: Bearer`.
- Logging out, changing the password or disabling an account ends all its sessions at once.
- Every route needs an account unless it is in the short public list; a test goes through all of them. What belongs to someone else answers exactly like what does not exist.
- Attempts to log in are limited, without letting a stranger lock an account out.

## Where things are

| | |
|---|---|
| `services/scheduler.py` | the planner: it knows nothing about the database or the web |
| `app/auth/` | sessions, limits of attempts, and `scope.py`, what each account can see |
| `app/crud/`, `app/routes/`, `app/schemas/` | rules, endpoints and validation of each resource |
| `migrations/` | versions of the database |
| `web/` | the interface; its [README](web/README.md) lists screens, modules and what the API lacks |
| `scripts/smoke.py`, `.github/workflows/ci.yml` | checks of a complete deployment |

## Tests

```
python -m pytest
```

They use a temporary SQLite database. With `TEST_DATABASE_URL` they use PostgreSQL and also try migrations and simultaneous requests; **that database is emptied**, and its name must contain `test`. GitHub Actions runs both, builds the production deployment and plans a week over HTTPS.

## Known limits

- The application runs in one process: the limits of attempts and of simultaneous generations are kept in its memory.
- "Today" is the date of the server. Docker uses Argentina's time zone unless `TZ` says otherwise.
- Existing shifts are not removed when a day is blocked or closed later: the interface shows the conflict.
