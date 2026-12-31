// A month at a glance: how many people and hours each day has, and which ones are short. A day opens its week.
import { DAYS, DAYS_SHORT, addDays, dayNumber, fullDate, mondayOf, lastOfMonth, monthOf } from "../dates.js";
import { buildModel } from "../data.js";
import { h } from "../dom.js";
import { hours } from "../format.js";
import { t, tn } from "../i18n.js";
import { icon } from "../icons.js";
import { areaMark } from "../ui.js";
import { timeRange } from "./week-parts.js";

export function renderMonth({ model: base, month, filter, openWeek }) {
  const { data } = base;
  const weeks = [];
  for (let monday = mondayOf(`${month}-01`); monday <= lastOfMonth(month); monday = addDays(monday, 7)) weeks.push(buildModel(monday, data, filter));
  const byName = filter.query.trim() !== "";

  return h("div", null, h("p", { class: "month-key muted small", "aria-hidden": "true" }, t("Cada día: cuántas personas trabajan y, en rojo, las horas que faltan.")), h("div", { class: "grid-box" }, h("table", { class: "month" },
    h("caption", { class: "sr-only" }, t("Turnos del mes. Cada día abre su semana.")),
    h("thead", null, h("tr", null, DAYS.map((day, i) => h("th", { scope: "col" }, h("abbr", { title: day, "aria-label": day }, DAYS_SHORT[i]))))),
    h("tbody", null, weeks.map((model) => {
      const shown = new Set(model.people.map((person) => person.id));
      return h("tr", null, DAYS.map((_, day) => {
        const date = addDays(model.monday, day);
        const items = model.placed.filter((item) => item.day === day && model.matches(item) && shown.has(item.shift.employee_id));
        const people = new Set(items.map((item) => item.shift.employee_id)).size;
        const worked = items.reduce((sum, item) => sum + (item.end - item.start) / 60, 0);
        const missing = model.areas.reduce((sum, area) => sum + model.coverage.get(area.id)[day].missing, 0);
        const conflict = items.some((item) => model.problems.has(item.shift.id));
        const closed = model.isClosed(day);
        const short = !model.isEmpty && !byName && missing > 0;
        const text = closed && people === 0 ? t("cerrado") : people === 0 ? t("sin turnos") : `${tn(people, "{n} persona", "{n} personas")}, ${hours(worked)}`;
        return h("td", { class: date === model.today && "is-today" }, h("button", { type: "button", class: ["month-day", monthOf(date) !== month && "is-out"], data: { focusKey: `m-${date}` }, "aria-label": (short ? (conflict ? t("{full_date}: {text}, faltan {hours}, con conflictos. Abrir la semana", { full_date: fullDate(date), text, hours: hours(missing) }) : t("{full_date}: {text}, faltan {hours}. Abrir la semana", { full_date: fullDate(date), text, hours: hours(missing) })) : (conflict ? t("{full_date}: {text}, con conflictos. Abrir la semana", { full_date: fullDate(date), text }) : t("{full_date}: {text}. Abrir la semana", { full_date: fullDate(date), text }))), on: { click: () => openWeek(date) } },
          h("span", { class: "month-num" }, h("b", null, dayNumber(date)), (short || conflict) && h("span", { class: "text-bad" }, icon("alert", 16))),
          closed && people === 0 ? h("span", { class: "month-line" }, t("Cerrado")) : people > 0 && [
            h("span", { class: "month-line" }, people, h("span", { class: "wide-only" }, people === 1 ? ` ${t("persona, {hours}", { hours: hours(worked) })}` : ` ${t("personas, {hours}", { hours: hours(worked) })}`)),
            byName ? items.slice(0, 3).map((item) => h("span", { class: ["month-shift", model.styleOf(item.areaId).tone] }, `${timeRange(item)} ${model.employees.get(item.shift.employee_id).name}`))
              : h("span", { class: "month-areas" }, model.areas.map((area) => {
                const count = new Set(items.filter((item) => item.areaId === area.id).map((item) => item.shift.employee_id)).size;
                return count > 0 && h("span", { class: "pair" }, areaMark(model.styleOf(area.id)), count);
              })),
          ],
          short && h("span", { class: "month-line text-bad" }, h("span", { class: "wide-only" }, `${t("Faltan")} `), hours(missing))));
      }));
    })))));
}
