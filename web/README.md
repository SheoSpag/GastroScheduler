# The interface

Plain ES modules and CSS: no framework, dependencies or build step. FastAPI serves `index.html` at `/` and this folder's `assets/` at `/assets`, with a strict content security policy (no inline scripts or styles). Texts are in Spanish; those that employees see are also in German and English (`i18n.js`).

To work on it, start the application (see the main README), open http://localhost:8000 and reload after each change.

## Screens

| Route | Screen | Module in `assets/js/views/` |
|---|---|---|
| `#/guia` | the guide that sets up a branch: days and hours, areas, who is in charge, busy days, rules, and one summary to confirm. The first time it opens by itself; later, from the panel or the settings | `guide.js`, `guide-steps.js`, `guide-chat.js` |
| `#/panel` | the day or the week at a glance, alerts, labour cost; while something is missing to plan, what it is | `panel.js`, `mini-week.js`, `onboarding.js` |
| `#/semana` | shifts by week (drag and drop: move, copy with Ctrl, or swap by dropping on somebody else's shift), day, month or list; review, publish and versions; print and CSV | `week*.js`, `shift-dialog.js`, `swap-dialog.js` |
| `#/equipo`, `#/equipo/persona` | people, jobs, contract, pay and bonuses, access to the portal | `team.js`, `team-dialogs.js`, `pay-dialogs.js`, `person.js`, `access.js` |
| `#/disponibilidad` | blocked days by month, and what employees ask for | `availability.js`, `requests.js` |
| `#/areas`, `#/areas/detalle` | departments, their hours, minimums, rush hours and jobs | `areas.js`, `area.js`, `area-dialogs.js` |
| `#/analisis` | cost, coverage and hours over 4, 8 or 12 weeks | `analytics.js` |
| `#/planificador`, `#/planificador/demanda` | choose a week, check the data, generate, review; how many people each hour needs | `planner.js`, `week-generate.js`, `rules.js`, `demand.js`, `demand-table.js` |
| `#/ajustes` | company, branches, hours, areas, rules, announcements, alerts, access, activity, the guide and the tour, account | `settings.js`, `company.js`, `branch.js`, `hours-editor.js`, `announcements.js`, `managers.js`, `account.js` |
| `#/mis-turnos`, `#/mis-pedidos`, `#/mis-avisos`, `#/mi-cuenta` | the portal of the employees | `portal*.js` |
| `#/entrar`, `#/crear-cuenta`, `#/verificar`, `#/recuperar`, `#/nueva-clave`, `#/invitacion`, `#/confirmar-email`, `#/cambiar-clave` | login, sign-up and the links of the emails | `auth.js` |

`tour.js` is not a screen: it is a card over the real ones, for who has just set up a branch or has just been invited to run one. `account.tour_pending` says who still has to see it.

## Pieces

| Module in `assets/js/` | What it does |
|---|---|
| `main.js`, `router.js`, `store.js` | start, session guard, hash routes, chosen branch and week |
| `api.js`, `errors.js`, `retry.js` | requests, and the server's errors in Spanish |
| `recent.js` | what was read in the last ten seconds, shared by the screen, the bell and the next screen. Any change empties it |
| `shell.js`, `search.js`, `menu.js`, `theme.js` | sidebar, top bar, search (Ctrl K), menus, light and dark |
| `ui.js`, `forms.js`, `dialogs.js`, `table.js`, `charts.js` | buttons, status, empty/loading/error states, forms, dialogs, sortable tables, SVG charts |
| `data.js`, `hours.js`, `alerts.js`, `pulse.js` | coverage, conflicts, hours, cost and alerts, worked out from what the API returns |
| `demand.js` | the people that an area needs as a table of half hours, and back to its list of peaks |
| `pay.js` | what each shift costs: by the hour, salaries shared out among the shifts of the week, and bonuses |
| `cell-select.js` | a rectangle of cells with the mouse, a finger or the keyboard: the calendar of absences |
| `drag.js`, `csv.js`, `dates.js`, `format.js`, `dom.js` | helpers |

Colours, type and spacing are variables in `assets/css/tokens.css`. `dom.js` creates every element and writes text as text, so data never becomes HTML.

## Loading fast without a build step

The page is the only thing that the browser asks for again each time. The server writes in it the mark of this version (`/assets/v-<mark>/…`), so the files are kept for a year, and announces every module (`modulepreload`), so they arrive together and not one import after another. For that:

- Imports and `url()` are **relative**. An absolute `/assets/…` inside a module or a style sheet works, but is asked for every time.
- `GET /branch/{id}/base` brings areas, jobs, team, hours and absences in one answer. Ask for old absences only where they are shown (`since`).
- Whoever reads through `share()` must not change what it receives: others have the same object.

## Rules worth keeping

- An area is its emoji on its colour (`areaMark` in `ui.js`). `emojiFor` in `area-style.js` takes it from the name, in Spanish, German, English or Italian, until somebody chooses another one (`area.emoji`). Two areas with the same emoji get a number. Where the name is not next to it, it is in the label and the `title` of what contains it.
- Columns are `flex`, not `grid`: some eight nested grids stop Safari.
- A text for employees goes through `t()`, with its translations in `i18n.js`. A test fails if one is missing.
- The server decides. The interface repeats a rule only to warn earlier, and shows the server's answer if they differ.
- Costs come from `costOf(model, shift)` and `metricsOf(model)`, never from the wage: this way every screen and every sheet add up to the same. The salary of who has no shifts that week is *sin asignar*, and a week without any shift costs nothing, because nobody loaded it. It is an estimate to plan, not payroll.
- *Management* is a kind of role (`role.is_management`), and has nothing to do with the `manager` accounts, who use the app. Its area has only roles like it, because its minimum may give way and the others may not. The interface offers to create that area.
- `preferredRole(person, roles)` says which role somebody would rather have: management first unless they are *Sin preferencia*, then the one written in their preferences.
- The level of a day (*tranquilo, normal, intenso*) only proposes numbers. What counts is what is written in the table, which the server keeps as the minimum of the area and its peaks.
- The guide writes a draft on the server after each answer and nothing else. What it proposed without anybody saying it is in `draft.suggested`, and is shown as *Sugerido* until somebody looks at it. It has no fields of its own where another screen already has an editor.
- The chat of the guide only sends text and draws what the server answers: the draft, what is missing, and whether it can go on. While it waits nothing else may change the draft. If it fails, the message goes back to its field, and the questions are always one button away.
- A number that cannot be calculated says so; it is never shown as zero.
- Preferences of one device (theme, sidebar, which alerts to show) live in `localStorage`. Everything else is in the API.

## What there is not

The interface does not imitate any of this: phone and photo of a person, availability by hours, split shifts, reasons for each assignment, push notices, logo, importing employees, payments, and the interface of managers in another language.

## Tests

- `python -m pytest tests/test_interface.py tests/test_web.py`: imports, translations, headers. Without a browser.
- `e2e/restaurant.py`: a whole restaurant in Chrome, Firefox or WebKit. Run it after changing a screen; the start of the file says how.
- What they do not see: look at the changed screens on a wide window and at 390 px, in light and dark.
