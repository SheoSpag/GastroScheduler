// The week on a phone: one day at a time.
import { fullDate } from "../dates.js";
import { h } from "../dom.js";
import { byName, hours, list, sentence } from "../format.js";
import { weeklyHours } from "../hours.js";
import { t } from "../i18n.js";
import { icon } from "../icons.js";
import { areaMark, button, iconButton } from "../ui.js";
import { openLockDialog, openShiftDialog } from "./shift-dialog.js";
import { shiftMenu } from "./week-actions.js";
import { dateOf, dayStrip, lockText, missingOn, spokenRange, timeRange } from "./week-parts.js";
import { hoursLine } from "./week-grid.js";

export function renderDay(context) {
  const { model, day } = context;
  const date = dateOf(model, day);
  const missing = missingOn(model, day);
  const placed = model.placed.filter((item) => item.day === day && model.matches(item));
  const order = new Map(model.data.areas.map((area, i) => [area.id, i]));
  placed.sort((a, b) => (order.get(a.areaId) ?? 99) - (order.get(b.areaId) ?? 99) || a.start - b.start);
  const busy = new Set(model.placed.filter((item) => item.day === day).map((item) => item.shift.employee_id));
  const rest = model.people.filter((person) => !busy.has(person.id) && person.is_active).sort(byName);
  const blocked = rest.filter((person) => model.locks.has(`${person.id}/${date}`));
  const free = rest.filter((person) => !model.locks.has(`${person.id}/${date}`));

  const closed = model.isClosed(day);
  return h("div", { class: "day-view" }, dayStrip(context),
    h("h2", { class: "day-title" }, sentence(fullDate(date))),
    closed && h("p", { class: "day-closed" }, t("La sucursal está cerrada este día.")),
    missing.hours > 0 && h("a", { class: "short-note", href: context.coverageLink(day) }, icon("alert", 18), h("span", { class: "grow" }, t("Faltan {hours} en {areas}", { hours: hours(missing.hours), areas: list(missing.areas.map((area) => area.name)) })), h("span", { class: "text-link" }, t("Ver"))),
    h("section", { class: "day-shifts" },
      h("div", { class: "section-head" }, h("h3", null, placed.length === 1 ? t("1 turno") : t("{n} turnos", { n: placed.length })), !closed && button(t("Agregar turno"), { iconName: "plus", "data-focus-key": "add", onClick: () => openShiftDialog(context, { day }) })),
      placed.length > 0 && h("ul", { class: "shift-list" }, placed.map((item) => shiftLine(context, item)))),
    blocked.length > 0 && h("section", null, h("h3", null, t("Con el día bloqueado")), h("ul", { class: "plain-list" }, blocked.map((person) => {
      const lock = model.locks.get(`${person.id}/${date}`);
      return h("li", null, h("button", { type: "button", class: "line-btn", data: { focusKey: `c-${person.id}-${day}` }, on: { click: () => openLockDialog(context, lock, person) } }, icon(lock.lock_reason ?? "lock", 18), h("span", { class: "grow" }, person.name), h("span", { class: "muted" }, lockText(lock.lock_reason))));
    }))),
    !closed && free.length > 0 && h("details", { class: "fold" }, h("summary", null, t("Sin turno este día ({n})", { n: free.length })), h("ul", { class: "plain-list" }, free.map((person) => h("li", null, h("button", { type: "button", class: "line-btn", "aria-label": t("Agregar turno a {name}", { name: person.name }), data: { focusKey: `c-${person.id}-${day}` }, on: { click: () => openShiftDialog(context, { employeeId: person.id, day }) } }, icon("plus", 18), h("span", { class: "grow" }, person.name)))))),
    h("details", { class: "fold" }, h("summary", null, t("Horas de la semana por persona")), h("ul", { class: "plain-list hours-list" }, model.people.map((person) => h("li", null, h("span", { class: "clip" }, person.name), hoursLine(model.assigned.get(person.id) ?? 0, weeklyHours(person.monthly_hours), person))))));
}

function shiftLine(context, item) {
  const { model, day } = context;
  const style = model.styleOf(item.areaId);
  const person = model.employees.get(item.shift.employee_id);
  const problems = model.problems.get(item.shift.id);
  const more = iconButton(t("Acciones del turno de {name}", { name: person.name }), "more", () => shiftMenu(context, item, more), { "aria-haspopup": "menu", "aria-expanded": "false" });
  return h("li", null, h("button", {
    type: "button", class: ["shift-line", style.tone], data: { focusKey: `c-${person.id}-${day}` },
    "aria-label": t("{name}: {spoken_range}, {role}{area}{pinned}{warning}. Editar", { name: person.name, spoken_range: spokenRange(item), role: model.roleName(item.shift.role_id), area: style.area ? `, ${style.area.name}` : "", pinned: item.shift.is_pinned ? t(", fijo") : "", warning: problems ? `. ${t("Atención: {problems}", { problems: problems.join("; ") })}` : "" }),
    on: { click: () => openShiftDialog(context, { shift: item.shift }) },
  }, h("span", { class: "shift-line-head" }, h("strong", { class: "clip" }, person.name), h("span", { class: "shift-time" }, timeRange(item), problems ? icon("alert", 16) : item.shift.is_pinned && icon("pin", 14))),
  h("span", { class: "shift-role" }, areaMark(style), h("span", { class: "clip" }, model.roleName(item.shift.role_id)))), !person.gone && more);
}
