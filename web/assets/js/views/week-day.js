// The week on a phone: one day at a time, with the same scale as the grid but the whole width for it.
import { DAY_MINUTES, DAYS, DAYS_SHORT, dayNumber, fullDate, longDate } from "../dates.js";
import { h } from "../dom.js";
import { byName, hours, sentence } from "../format.js";
import { weeklyHours } from "../hours.js";
import { icon } from "../icons.js";
import { areaMark, button, iconButton } from "../ui.js";
import { openCoverageDialog, openLockDialog, openShiftDialog } from "./shift-dialog.js";
import { shiftMenu } from "./week-actions.js";
import { bar, coverageStrip, coverageText, dateOf, lockText, position, spokenRange, ticks, timeRange } from "./week-parts.js";
import { hoursLine } from "./week-grid.js";

export function renderDay(context) {
  const { model, day } = context;
  const date = dateOf(model, day);
  const midnight = { midnight: `${position(model.axis, DAY_MINUTES)}%` };
  const isShort = (d) => model.areas.some((area) => model.coverage.get(area.id)[d].missing > 0);

  const strip = h("div", { class: "day-strip", role: "group", "aria-label": "Elegir día" }, DAYS.map((name, d) => h("button", {
    type: "button", class: ["day-pick", dateOf(model, d) === model.today && "is-today", model.isClosed(d) && "is-closed"], "aria-pressed": d === day, data: { focusKey: `day-${d}` },
    "aria-label": `${name} ${longDate(dateOf(model, d))}${model.isClosed(d) ? ", cerrado" : !model.isEmpty && isShort(d) ? ", falta gente" : ""}`,
    on: { click: () => context.selectDay(d) },
  }, h("span", null, DAYS_SHORT[d]), h("strong", null, dayNumber(dateOf(model, d))), h("span", { class: "day-flag", "aria-hidden": "true" }, !model.isEmpty && !model.isClosed(d) && isShort(d) && "!"))));

  const placed = model.placed.filter((item) => item.day === day && model.matches(item));
  const order = new Map(model.data.areas.map((area, i) => [area.id, i]));
  placed.sort((a, b) => (order.get(a.areaId) ?? 99) - (order.get(b.areaId) ?? 99) || a.start - b.start);
  const busy = new Set(model.placed.filter((item) => item.day === day).map((item) => item.shift.employee_id));
  const rest = model.people.filter((person) => !busy.has(person.id) && person.is_active).sort(byName);
  const blocked = rest.filter((person) => model.locks.has(`${person.id}/${date}`));
  const free = rest.filter((person) => !model.locks.has(`${person.id}/${date}`));

  const closed = model.isClosed(day);
  return h("div", { class: "day-view" }, strip,
    h("h2", { class: "day-title" }, sentence(fullDate(date))),
    closed && h("p", { class: "day-closed" }, "La sucursal está cerrada este día."),
    !closed && h("section", { class: ["day-cover", model.isEmpty && "is-blank"], "aria-label": "Cobertura por área", vars: midnight }, h("div", { class: "day-axis" }, ticks(model.axis, 3)), model.areas.map((area) => {
      const cell = model.coverage.get(area.id)[day];
      const style = model.styleOf(area.id);
      return h("button", { type: "button", class: ["cover-line", style.tone, cell.missing > 0 && "is-short"], disabled: !cell.open, data: { focusKey: `v-${area.id}-${day}` }, "aria-label": `${area.name}: ${coverageText(area, cell)}. Ver detalle`, on: { click: () => openCoverageDialog(context, area, day) } },
        h("span", { class: "cover-line-head" }, areaMark(style), h("span", { class: "clip" }, area.name), h("span", { class: cell.missing > 0 ? "short-tag" : "cover-ok" }, !cell.open ? "No abre" : cell.missing > 0 ? `Faltan ${hours(cell.missing)}` : cell.over ? "Sobre el máximo" : cell.required === 0 ? "Sin mínimo" : "Cubierta")),
        h("span", { class: "track" }, coverageStrip(model.axis, area, cell, day)));
    })),
    h("section", { class: "day-shifts" },
      h("div", { class: "section-head" }, h("h3", null, placed.length === 1 ? "1 turno" : `${placed.length} turnos`), !closed && button("Agregar turno", { iconName: "plus", "data-focus-key": "add", onClick: () => openShiftDialog(context, { day }) })),
      placed.length > 0 && h("ul", { class: "shift-list", vars: midnight }, placed.map((item) => shiftLine(context, item)))),
    blocked.length > 0 && h("section", null, h("h3", null, "Con el día bloqueado"), h("ul", { class: "plain-list" }, blocked.map((person) => {
      const lock = model.locks.get(`${person.id}/${date}`);
      return h("li", null, h("button", { type: "button", class: "line-btn", data: { focusKey: `c-${person.id}-${day}` }, on: { click: () => openLockDialog(context, lock, person) } }, icon(lock.lock_reason ?? "lock", 18), h("span", { class: "grow" }, person.name), h("span", { class: "muted" }, lockText(lock.lock_reason))));
    }))),
    !closed && free.length > 0 && h("details", { class: "fold" }, h("summary", null, `Sin turno este día (${free.length})`), h("ul", { class: "plain-list" }, free.map((person) => h("li", null, h("button", { type: "button", class: "line-btn", "aria-label": `Agregar turno a ${person.name}`, data: { focusKey: `c-${person.id}-${day}` }, on: { click: () => openShiftDialog(context, { employeeId: person.id, day }) } }, icon("plus", 18), h("span", { class: "grow" }, person.name)))))),
    h("details", { class: "fold" }, h("summary", null, "Horas de la semana por persona"), h("ul", { class: "plain-list hours-list" }, model.people.map((person) => h("li", null, h("span", { class: "clip" }, person.name), hoursLine(model.assigned.get(person.id) ?? 0, weeklyHours(person.monthly_hours), person))))));
}

function shiftLine(context, item) {
  const { model, day } = context;
  const style = model.styleOf(item.areaId);
  const person = model.employees.get(item.shift.employee_id);
  const problems = model.problems.get(item.shift.id);
  const more = iconButton(`Acciones del turno de ${person.name}`, "more", () => shiftMenu(context, item, more), { "aria-haspopup": "menu", "aria-expanded": "false" });
  return h("li", null, h("button", {
    type: "button", class: ["shift-line", style.tone], data: { focusKey: `c-${person.id}-${day}` },
    "aria-label": `${person.name}: ${spokenRange(item)}, ${model.roleName(item.shift.role_id)}${style.area ? `, ${style.area.name}` : ""}${item.shift.is_pinned ? ", fijo" : ""}${problems ? `. Atención: ${problems.join("; ")}` : ""}. Editar`,
    on: { click: () => openShiftDialog(context, { shift: item.shift }) },
  }, h("span", { class: "shift-line-head" }, h("strong", { class: "clip" }, person.name), h("span", { class: "shift-time" }, timeRange(item), problems ? icon("alert", 16) : item.shift.is_pinned && icon("pin", 14))),
  h("span", { class: "shift-role" }, areaMark(style), h("span", { class: "clip" }, model.roleName(item.shift.role_id))),
  h("span", { class: "track" }, bar(model.axis, item).el)), !person.gone && more);
}
