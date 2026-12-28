🧠 GastroScheduler

🎯 Project Goal

This project aims to automate weekly shift scheduling for businesses with multiple employees. The main objective is to reduce the time and effort supervisors spend organizing shifts by implementing a base strategy that meets employer-defined requirements.

The system will generate weekly shift plans that:

- Ensure each employee fulfills their contracted weekly hours.
- Respect manually blocked days for specific employees.
- Detect and prioritize days that may require additional staff, either manually or based on favorable weather conditions.

This will allow businesses to optimize human resources with minimal manual input, improve efficiency, and eliminate common scheduling errors.

📅 Weekly schedule generation

`POST /branch/{branch_id}/schedule/generate` plans a week with a constraint solver (OR-Tools CP-SAT) and saves the shifts:

```json
{"week_start": "2027-01-04", "replace_existing": false}
```

`week_start` must be a Monday and defaults to the next one. Every schedule meets these rules:

- The minimum and maximum staff of each area, at every hour it is open.
- Roles, blocked days, and one shift per employee per day.
- Shifts of 4 to 8 hours, 11 hours of rest between shifts, and at most 6 working days per week. An area that opens for less than 4 hours gets shifts as long as its opening.
- Never more than the contracted hours (`monthly_hours * 12 / 52` per week). It gets as close to them as it can, in whole-hour steps.
- A shift belongs to the calendar day on which it starts, also for blocked days. Shifts start from Monday to Sunday of that week, so an area with minimum staff cannot stay open from Sunday until 08:00 or later on Monday.

The limits are defined in `app/utils/shift_rules.py`. If the minimum staff cannot be covered, not even with shifts that start or end every half hour, nothing is saved and the response (422) lists the uncovered hours. `replace_existing` deletes every shift of the branch in that week, including manual ones. A small restaurant takes about a second; a branch with dozens of employees or open around the clock can take up to a minute. If the contracted hours barely reach the hours to cover, especially with a large team, the solver may be unable to decide in time; it then answers 503 and saves nothing, instead of guessing.

The minimum staff is per area, not per role: a job that must always be covered, such as a cook, needs its own area.

An area works during its own hours, limited by the branch's hours for that day (`week_day` 0 is Monday). A day without branch hours does not limit it. Equal opening and closing times mean "no restriction", and a closing time earlier than the opening one means the next day.

Manual shifts follow the same rules, except the staffing, minimum length, weekly days and contracted hours limits.

🌐 Type of Application

Web application, with a backend-focused architecture.  
Frontend will be minimal, using Bootstrap to simplify the UI without requiring advanced design skills.
