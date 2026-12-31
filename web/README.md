# The interface

Plain ES modules and CSS: no framework, dependencies or build step. FastAPI serves `index.html` at `/` and this folder's `assets/` at `/assets`, with a strict content security policy: no inline styles, and no inline scripts except the two that the server itself writes in the page, allowed by their hash. Texts are in Spanish, and translated into German, English, Turkish and Italian (`i18n.js`, `lang/`).

To work on it, start the application (see the main README), open http://localhost:8000 and reload after each change.

## Screens

| Route | Screen | Module in `assets/js/views/` |
|---|---|---|
| `#/guia` | the guide that sets up a branch: days and hours, areas, who is in charge, busy days, rules, and one summary to confirm. The first time it opens by itself; later, from the panel or the settings | `guide.js`, `guide-steps.js`, `guide-chat.js` |
| `#/panel` | the day or the week at a glance, alerts, labour cost; while something is missing to plan, what it is | `panel.js`, `mini-week.js`, `onboarding.js` |
| `#/semana` | in two tabs. *Horarios*: shifts by week (drag and drop: move, copy with Ctrl, or swap by dropping on somebody else's shift), day, month or list; review, publish and versions; print and CSV. *Cobertura*: how many people there are and are needed at each hour | `week*.js`, `shift-dialog.js`, `swap-dialog.js` |
| over `#/semana` and `#/panel` | somebody does not come: who can cover, what they answer, and choosing | `cover.js` |
| `#/equipo`, `#/equipo/persona` | people, jobs, contract, pay and bonuses, access to the portal | `team.js`, `team-dialogs.js`, `pay-dialogs.js`, `person.js`, `access.js` |
| `#/disponibilidad` | blocked days by month, and what employees ask for | `availability.js`, `requests.js` |
| `#/horas` | what each person really worked next to what was planned; what a manager has to approve; corrections and CSV | `time.js` |
| `#/areas`, `#/areas/detalle` | departments, their hours, minimums, rush hours and jobs | `areas.js`, `area.js`, `area-dialogs.js` |
| `#/analisis` | cost, coverage and hours over 4, 8 or 12 weeks | `analytics.js` |
| `#/planificador`, `#/planificador/demanda` | choose a week, check the data, generate, review; how many people each hour needs | `planner.js`, `week-generate.js`, `rules.js`, `demand.js`, `demand-table.js` |
| `#/ajustes` | company, branches, hours, areas, rules, time clock, announcements, alerts, access, activity, the guide and the tour, account | `settings.js`, `company.js`, `branch.js`, `hours-editor.js`, `rules.js`, `clock-settings.js`, `announcements.js`, `managers.js`, `account.js` |
| `#/mis-turnos`, `#/mis-horas`, `#/mis-pedidos`, `#/mis-avisos`, `#/mi-cuenta` | the portal of the employees, with the buttons of the time clock and the shifts that they are asked to cover | `portal*.js` |
| `#/entrar`, `#/crear-cuenta`, `#/verificar`, `#/recuperar`, `#/nueva-clave`, `#/invitacion`, `#/confirmar-email`, `#/cambiar-clave` | login, sign-up and the links of the emails | `auth.js` |

`tour.js` is not a screen: it is a card over the real ones, for who has just set up a branch or has just been invited to run one. `account.tour_pending` says who still has to see it. What it is not explaining is out of focus.

## Pieces

| Module in `assets/js/` | What it does |
|---|---|
| `first.js` | before anything else: asks for what this browser is going to need |
| `main.js`, `router.js`, `store.js` | start, session guard, hash routes, chosen branch and week |
| `api.js`, `errors.js`, `retry.js` | requests, and the server's errors in the language of the reader |
| `i18n.js`, `lang/` | the texts in the other languages, dates and numbers |
| `location.js`, `push.js`, `web/sw.js` | where the phone is, and notices with the application closed |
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

The page is the only thing that the browser asks for again each time. The server writes in it the mark of this version (`/assets/v-<mark>/…`), so the files are kept for a year, and announces the modules (`modulepreload`), so they arrive together and not one import after another. Those of whoever plans and those of employees are apart (`views/for-managers.js`, `views/for-employees.js`): an employee downloads a quarter of the interface.

`first.js` and `theme.js` go inside the page. The first one remembers in this browser, in `gs-first`, **which addresses** the last screens asked for, never an answer, and asks for them again before the modules arrive. It is forgotten when the session ends. For all that:

- Imports and `url()` are **relative**. An absolute `/assets/…` inside a module or a style sheet works, but is asked for every time.
- A module that only one kind of account uses must not be imported from `main.js` nor from what it imports: `tests/test_web.py` looks at it.
- `GET /branch/{id}/base` brings areas, jobs, team, hours and absences in one answer. Ask for old absences only where they are shown (`since`).
- Whoever reads through `share()` must not change what it receives: others have the same object.

## Rules worth keeping

- An area is its emoji on its colour (`areaMark` in `ui.js`). `emojiFor` in `area-style.js` takes it from the name, in Spanish, German, English, Turkish or Italian, until somebody chooses another one (`area.emoji`). Two areas with the same emoji get a number. Where the name is not next to it, it is in the label and the `title` of what contains it.
- Columns are `flex`, not `grid`: some eight nested grids stop Safari.
- **Every text goes through `t()`**, or `tn()` if it depends on a number, written there in Spanish and with its data in `{braces}`. Its translations are in `lang/`. A test fails if one is missing, or if a text is left out.
- German is a third longer: what has a fixed width must be able to wrap or shrink. Changing the language opens the page again.
- The server decides. The interface repeats a rule only to warn earlier, and shows the server's answer if they differ.
- Costs come from `costOf(model, shift)` and `metricsOf(model)`, never from the wage: this way every screen and every sheet add up to the same. The salary of who has no shifts that week is *sin asignar*, and a week without any shift costs nothing, because nobody loaded it. It is an estimate to plan, not payroll.
- *Management* is a kind of role (`role.is_management`), and has nothing to do with the `manager` accounts, who use the app. Its area has only roles like it, because its minimum may give way and the others may not. The interface offers to create that area.
- `preferredRole(person, roles)` says which role somebody would rather have: management first unless they are *Sin preferencia*, then the one written in their preferences.
- The level of a day (*tranquilo, normal, intenso*) only proposes numbers. What counts is what is written in the table, which the server keeps as the minimum of the area and its peaks.
- The guide writes a draft on the server after each answer and nothing else. What it proposed without anybody saying it is in `draft.suggested`, and is shown as *Sugerido* until somebody looks at it. It has no fields of its own where another screen already has an editor.
- The chat of the guide only sends text and draws what the server answers: the draft, what is missing, and whether it can go on. While it waits nothing else may change the draft. If it fails, the message goes back to its field, and the questions are always one button away.
- A number that cannot be calculated says so; it is never shown as zero.
- Preferences of one device live in the browser. Everything else is in the API.

## What stays in the browser

Besides the cookie of the session, which scripts cannot read. Never a name, an answer of the server nor a password.

| `localStorage` | What it is | Until |
|---|---|---|
| `gs-theme`, `gs-lang`, `gs-side`, `gs-alerts-off` | theme, language, sidebar, which alerts to show | it is changed |
| `gs-first` | which addresses the first screen asked for, with ids and dates, to ask for them sooner the next time. Never a link with a key | leaving, or the end of the session |
| `gs-alerts-seen-*` | which alerts were already seen, with ids of people and how many hours they say | leaving, or the next time that it is opened without a session |
| `gs-branch-*`, `gs-tour-*` | the last branch that was open, the step of the tour | it is overwritten; the tour, when it ends |
| `gs-covers-seen` | ids of the shifts to cover that were put away | only the last 50. They say nothing without an account |
| `gs-push` | the number of the account whose notices this browser gets, to turn them on again when that person comes back. After leaving, none arrives | they are turned off, or somebody else enters |

And in `sessionStorage`, until the tab is closed: `gs-lang-chosen` and `gs-reloaded`, `gs-link`: the key of the link that was opened, until it is used or somebody gets in, and `gs-typed-email`: the address that was being typed, only while the page opens in another language.

## What there is not

The interface does not imitate any of this: phone and photo of a person, availability by hours, split shifts, reasons for each assignment, logo, importing employees, and payments.

## Tests

- `python -m pytest tests/test_interface.py tests/test_web.py`: imports, translations, headers. Without a browser.
- `e2e/restaurant.py`: a whole restaurant in Chrome, Firefox or WebKit. Run it after changing a screen; the start of the file says how.
- What they do not see: look at the changed screens on a wide window and at 390 px, in light and dark, and in German.
