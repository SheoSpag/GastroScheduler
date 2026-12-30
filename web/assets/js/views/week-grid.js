// The week as a grid. Every day column is a working day drawn to scale: a shift that ends at 02:00 stays
// in the evening it belongs to, over the shaded band that starts at midnight.
import { DAY_MINUTES, DAYS_SHORT, dayNumber, fullDate, monthShort } from "../dates.js";
import { h } from "../dom.js";
import { hours, num, plural } from "../format.js";
import { staffRange } from "./area-dialogs.js";
import { weeklyHours } from "../hours.js";
import { icon } from "../icons.js";
import { link } from "../router.js";
import { areaMark, avatar } from "../ui.js";
import { openCoverageDialog, openLockDialog, openShiftDialog } from "./shift-dialog.js";
import { enableDrag, shiftMenu } from "./week-actions.js";
import { bar, coverageStrip, coverageText, dateOf, lockText, position, spokenRange, ticks, timeRange } from "./week-parts.js";

const WEEK = [0, 1, 2, 3, 4, 5, 6];

export function renderGrid(context) {
  const { model } = context;
  const laneClass = (day) => ["lane", dateOf(model, day) === model.today && "is-today", model.isClosed(day) && "is-closed"];

  const head = h("thead", null, h("tr", null,
    h("th", { scope: "col", class: "corner" }, model.people.length === 1 ? "1 persona" : `${model.people.length} personas`),
    WEEK.map((day) => {
      const date = dateOf(model, day);
      return h("th", { scope: "col", class: laneClass(day), "aria-label": `${fullDate(date)}${date === model.today ? ", hoy" : ""}${model.isClosed(day) ? ", cerrado" : ""}` },
        h("span", { class: "day-name" }, DAYS_SHORT[day], " ", h("strong", null, dayNumber(date)), h("span", { class: "day-month" }, ` ${monthShort(date)}`), date === model.today && h("span", { class: "today-tag" }, "hoy")),
        model.isClosed(day) ? h("span", { class: "closed-tag" }, "Cerrado") : ticks(model.axis));
    })));

  const coverage = h("tbody", { class: ["cover", model.isEmpty && "is-blank"] }, model.areas.map((area) => coverageRow(context, area, laneClass)));
  const people = h("tbody", { class: "people" }, model.people.map((person) => personRow(context, person, laneClass)));
  const foot = h("tfoot", null, h("tr", null, h("th", { scope: "row" }, "Por día"), WEEK.map((day) => {
    const items = model.placed.filter((item) => item.day === day && model.matches(item));
    const total = items.reduce((sum, item) => sum + (item.end - item.start) / 60, 0);
    return h("td", { class: laneClass(day) }, items.length > 0 && [h("strong", null, hours(total)), ` ${plural(new Set(items.map((item) => item.shift.employee_id)).size, "persona", "personas")}`]);
  })));

  const table = h("table", { class: "week-grid", role: "grid", "aria-label": "Turnos de la semana", vars: { midnight: `${position(model.axis, DAY_MINUTES)}%` } }, head, coverage, people, foot);
  enableArrows(table);
  enableDrag(table, context);
  return h("div", { class: "grid-box" }, table);
}

function coverageRow(context, area, laneClass) {
  const { model } = context;
  const style = model.styleOf(area.id);
  return h("tr", { class: style.tone },
    h("th", { scope: "row" }, h("span", { class: "row-name" }, areaMark(style), h("span", { class: "clip" }, area.name)), h("span", { class: "row-sub" }, staffRange(area))),
    WEEK.map((day) => {
      const cell = model.coverage.get(area.id)[day];
      if (!cell.open) return h("td", { class: laneClass(day) }, h("span", { class: "sr-only" }, "No abre"));
      return h("td", { class: laneClass(day) }, h("button", {
        type: "button", class: ["cover-cell", cell.missing > 0 && "is-short"], data: { focusKey: `v-${area.id}-${day}` },
        "aria-label": `${area.name}, ${fullDate(dateOf(model, day))}: ${coverageText(area, cell)}. Ver detalle`,
        on: { click: () => openCoverageDialog(context, area, day) },
      }, coverageStrip(model.axis, area, cell, day), cell.missing > 0 && h("span", { class: "short-tag" }, "Faltan ", hours(cell.missing)), cell.missing === 0 && cell.over && h("span", { class: "over-tag" }, "Sobre el máximo")));
    }));
}

function personRow(context, person, laneClass) {
  const { model } = context;
  const worked = model.assigned.get(person.id) ?? 0;
  const contracted = weeklyHours(person.monthly_hours);
  return h("tr", null,
    h("th", { scope: "row" }, h("div", { class: "row-person" }, avatar(person.name, model.toneOf(person)), h("div", null,
      h("span", { class: "row-name" }, person.gone ? h("span", { class: "clip" }, person.name) : h("a", { class: "clip", title: person.name, href: link("/equipo/persona", { id: person.id }) }, person.name)),
      h("span", { class: "row-sub clip" }, rolesOf(model, person)), hoursLine(worked, contracted, person)))),
    WEEK.map((day) => {
      const items = model.byCell.get(`${person.id}/${day}`) ?? [];
      const date = dateOf(model, day);
      const lock = model.locks.get(`${person.id}/${date}`);
      const spoken = `${person.name}, ${fullDate(date)}`;
      const key = { focusKey: `c-${person.id}-${day}` };
      let content;
      if (items.length > 0) content = items.map((item, i) => shiftButton(context, item, spoken, i === 0 ? key : { focusKey: `c-${person.id}-${day}-${i}` }));
      else if (lock) content = h("button", { type: "button", class: `cell lock-cell off-${lock.lock_reason ?? "none"}`, data: key, title: lock.note ?? undefined, "aria-label": `${spoken}: bloqueado, ${lockText(lock.lock_reason)}. Ver`, on: { click: () => openLockDialog(context, lock, person) } }, icon(lock.lock_reason ?? "lock", 16), h("span", { class: "clip" }, lockText(lock.lock_reason)));
      else if (model.isClosed(day) || !person.is_active) content = h("span", { class: "sr-only" }, model.isClosed(day) ? "Cerrado" : "Sin turno");
      else content = h("button", { type: "button", class: "cell free-cell", data: key, "aria-label": `${spoken}: sin turno. Agregar`, on: { click: () => openShiftDialog(context, { employeeId: person.id, day }) } }, icon("plus", 18));
      return h("td", { class: laneClass(day), data: { person: person.id, day } }, content);
    }));
}

const rolesOf = (model, person) => person.role_ids.map((id) => model.roles.get(id)?.name).filter(Boolean).join(", ") || (person.gone ? "" : person.is_active ? "Sin puesto" : "Inactiva");

export function hoursLine(worked, contracted, person) {
  if (!person.is_active) return h("span", { class: "row-sub" }, hours(worked));
  const over = worked > contracted + 0.05;
  return h("span", { class: ["row-sub", "hours-line", over && "is-over"] },
    h("span", null, h("strong", null, num(worked)), ` de ${hours(contracted)}`, over && h("span", { class: "over-note" }, ` (+${num(worked - contracted)})`)),
    h("span", { class: "meter", "aria-hidden": "true", vars: { fill: `${contracted > 0 ? Math.min(100, (worked / contracted) * 100) : 0}%` } }));
}

function shiftButton(context, item, spoken, data) {
  const { model } = context;
  const style = model.styleOf(item.areaId);
  const drawn = bar(model.axis, item);
  const problems = model.problems.get(item.shift.id);
  const person = model.employees.get(item.shift.employee_id);
  const card = h("button", {
    type: "button", data: person.gone ? data : { ...data, drag: item.shift.id }, class: ["cell", "shift", style.tone, !model.matches(item) && "is-faded", problems && "has-problem"], title: [[model.roleName(item.shift.role_id), style.area?.name].filter(Boolean).join(", "), problems && `Atención: ${problems.join("; ")}`].filter(Boolean).join("\n"),
    "aria-label": `${spoken}: ${spokenRange(item)}, ${model.roleName(item.shift.role_id)}${style.area ? `, ${style.area.name}` : ""}${item.shift.is_pinned ? ", fijo" : ""}${problems ? `. Atención: ${problems.join("; ")}` : ""}. Editar`,
    on: {
      click: () => openShiftDialog(context, { shift: item.shift }),
      contextmenu: (event) => { event.preventDefault(); shiftMenu(context, item, card, event.clientX || event.clientY ? { x: event.clientX, y: event.clientY } : undefined); },
    },
  }, h("span", { class: "shift-text" },
    h("span", { class: "shift-time" }, timeRange(item), problems ? icon("alert", 14) : item.shift.is_pinned && icon("pin", 13)),
    h("span", { class: "shift-role" }, areaMark(style), h("span", { class: "clip" }, model.roleName(item.shift.role_id)))), drawn.el);
  const more = h("button", { type: "button", class: "more-btn", tabIndex: -1, "aria-label": `Acciones del turno de ${spoken}`, "aria-haspopup": "menu", "aria-expanded": "false", on: { click: () => shiftMenu(context, item, more) } }, icon("more", 16));
  return h("div", { class: "slot" }, card, !person.gone && more);
}

/** Grid keyboard pattern: one tab stop, arrows between cells, Home/End for the row, Ctrl for the corners. */
function enableArrows(table) {
  const rows = [...table.tBodies].flatMap((body) => [...body.rows]).map((row) => [...row.cells].slice(1).map((cell) => cell.querySelector("button")));
  const all = rows.flat().filter(Boolean);
  if (all.length === 0) return;
  for (const item of all) item.tabIndex = -1;
  let stop = rows.slice(table.querySelectorAll("tbody.cover tr").length).flat().find(Boolean) ?? all[0];
  stop.tabIndex = 0;

  table.addEventListener("focusin", (event) => {
    const target = event.target.closest("button:not(.more-btn)");
    if (!target || target === stop) return;
    stop.tabIndex = -1;
    stop = target;
    stop.tabIndex = 0;
  });
  const find = (list) => list.find(Boolean);
  table.addEventListener("keydown", (event) => {
    if (event.altKey || event.metaKey) return;
    const cell = event.target.closest("td");
    const row = cell?.parentElement;
    if (!row) return;
    const c = cell.cellIndex - 1;
    const r = rows.findIndex((buttons) => buttons.some((item) => item && row.contains(item)));
    const line = rows[r];
    const column = rows.map((buttons) => buttons[c]);
    const target = {
      ArrowRight: () => find(line.slice(c + 1)),
      ArrowLeft: () => find(line.slice(0, c).reverse()),
      ArrowDown: () => find(column.slice(r + 1)),
      ArrowUp: () => find(column.slice(0, r).reverse()),
      Home: () => (event.ctrlKey ? all[0] : find(line)),
      End: () => (event.ctrlKey ? all.at(-1) : find([...line].reverse())),
    }[event.key]?.();
    if (event.key in { ArrowRight: 1, ArrowLeft: 1, ArrowDown: 1, ArrowUp: 1, Home: 1, End: 1 }) event.preventDefault();
    target?.focus();
  });
}
