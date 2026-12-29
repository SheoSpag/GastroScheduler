# The interface

Plain ES modules and CSS: no framework, dependencies or build step. FastAPI serves `index.html` at `/` and this folder's `assets/` at `/assets`, with a strict content security policy (no inline scripts or styles). Texts are in Spanish.

To work on it, start the application (see the main README), open http://localhost:8000 and reload after each change.

## Screens

| Route | Screen | Module in `assets/js/views/` |
|---|---|---|
| `#/panel` | the day or the week at a glance, alerts, labour cost | `panel.js`, `mini-week.js` |
| `#/semana` | shifts by week (drag and drop), day, month or list; print and CSV | `week*.js`, `shift-dialog.js` |
| `#/equipo`, `#/equipo/persona` | people, jobs, contract, hourly wage | `team.js`, `team-dialogs.js`, `person.js` |
| `#/disponibilidad` | blocked days by month | `availability.js` |
| `#/areas`, `#/areas/detalle` | departments, their hours, minimums and jobs | `areas.js`, `area.js`, `area-dialogs.js` |
| `#/analisis` | cost, coverage and hours over 4, 8 or 12 weeks | `analytics.js` |
| `#/planificador` | choose a week, check the data, generate, review | `planner.js`, `week-generate.js`, `rules.js` |
| `#/ajustes` | company, branches, hours, areas, rules, alerts, access, account | `settings.js`, `branch.js`, `managers.js`, `account.js` |
| `#/entrar`, `#/crear-cuenta`, `#/verificar`, `#/cambiar-clave` | login, sign-up, email check, first password | `auth.js`, `onboarding.js` |

## Pieces

| Module in `assets/js/` | What it does |
|---|---|
| `main.js`, `router.js`, `store.js` | start, session guard, hash routes, chosen branch and week |
| `api.js`, `errors.js`, `retry.js` | requests, and the server's errors in Spanish |
| `shell.js`, `search.js`, `menu.js`, `theme.js` | sidebar, top bar, search (Ctrl K), menus, light and dark |
| `ui.js`, `forms.js`, `dialogs.js`, `table.js`, `charts.js` | buttons, status, empty/loading/error states, forms, dialogs, sortable tables, SVG charts |
| `data.js`, `hours.js`, `alerts.js`, `pulse.js` | coverage, conflicts, hours, cost and alerts, worked out from what the API returns |
| `drag.js`, `csv.js`, `dates.js`, `format.js`, `dom.js` | helpers |

Colours, type and spacing are variables in `assets/css/tokens.css`. `dom.js` creates every element and writes text as text, so data never becomes HTML.

## Rules worth keeping

- The server decides. The interface repeats a rule only to warn earlier, and shows the server's answer if they differ.
- A number that cannot be calculated says so; it is never shown as zero.
- Preferences of one device (theme, sidebar, which alerts to show) live in `localStorage`. Everything else is in the API.

## What the API does not offer yet

The interface does not imitate any of this:

| Missing | What the interface does meanwhile |
|---|---|
| Email, phone, photo, start date and active/inactive state of an employee | shows initials; people are only added, edited or removed |
| Draft and published weeks | every change is saved at once; it is shared by printing or CSV |
| Breaks, notes and a stored state for a shift | the state (scheduled, in progress, finished, conflict) comes from the time and the data |
| Availability by hours, preferences, and requests to approve | absences are for whole days and the manager records them |
| Description of a department, name and contact of a branch | name, colour and code; the address names the branch |
| Rules or priorities of the planner that each company can change | shows the fixed rules, read-only |
| Trying a plan before saving it, and reasons for each assignment | the result is saved and can be discarded or corrected; it explains which hours cannot be covered |
| Notifications from the server, time zone, language, logo | alerts are calculated on screen; Spanish and the server's date |
| Recovering a password by email | managers ask the owner; owners use `python -m app.cli reset-password` |
| Integrations, subscription, importing employees | CSV export only, and it is said so in Settings |

## Tests

`python -m pytest tests/test_web.py` checks how the files are served and the security headers. There are no automatic browser tests in the repository: try the changed screens on a wide window and at 390 px.
