// Semana: la pantalla principal. Carga los datos y reparte el trabajo entre la grilla, la vista por día y los diálogos.
import { get, listAll } from "../api.js";
import { analyseWeek, weeklyHours } from "../hours.js";
import { NO_AREA, styleAreas } from "../area-style.js";
import { addDays, isIsoDate, mondayOf, today, weekLabel, weekLabelLong, weekday } from "../dates.js";
import { h, replace } from "../dom.js";
import { byName, hours, moneyWhole, num, plural } from "../format.js";
import { icon } from "../icons.js";
import { rewrite } from "../router.js";
import { isOwner, store } from "../store.js";
import { areaCode, button, createLoader, emptyState, iconButton, notice } from "../ui.js";
import { needsSetup, onboarding } from "./onboarding.js";
import { renderDay } from "./week-day.js";
import { askGenerate, generationPanel, isGenerating, onGenerationChange } from "./week-generate.js";
import { renderGrid } from "./week-grid.js";
import { buildPrintSheet } from "./week-print.js";

const wideEnough = window.matchMedia("(min-width: 760px)");

async function fetchWeek(branchId, monday, signal) {
  const base = `/branch/${branchId}`;
  const [areas, roles, employees, locks, settings, shifts] = await Promise.all([
    listAll(`${base}/areas`, { signal }), listAll(`${base}/roles`, { signal }), listAll(`${base}/employees`, { signal }), listAll(`${base}/locks`, { signal }),
    get(`${base}/settings/`, { signal }), listAll(`${base}/shifts?from=${addDays(monday, -1)}&to=${addDays(monday, 7)}`, { signal }),
  ]);
  return { areas, roles, employees: employees.sort(byName), locks, settings: settings ?? [], shifts };
}

/** Everything the grid, the day view, the dialogs and the print sheet read. */
function buildModel(monday, data, areaId) {
  const analysis = analyseWeek(monday, data);
  const styles = styleAreas(data.areas);
  const roles = new Map(data.roles.map((role) => [role.id, role]));
  const employees = new Map(data.employees.map((person) => [person.id, person]));
  const locks = new Map(data.locks.filter((lock) => lock.locked_date >= monday && lock.locked_date <= addDays(monday, 6)).map((lock) => [`${lock.employee_id}/${lock.locked_date}`, lock]));

  // Somebody who moved to another branch keeps their old shifts here.
  const people = [...data.employees];
  for (const { shift } of analysis.around) if (!employees.has(shift.employee_id)) {
    const gone = { id: shift.employee_id, name: "Ya no está en la sucursal", role_ids: [], monthly_hours: 0, gone: true };
    employees.set(gone.id, gone);
    if (analysis.placed.some((item) => item.shift.employee_id === gone.id)) people.push(gone);
  }

  const assigned = new Map();
  for (const item of analysis.placed) assigned.set(item.shift.employee_id, (assigned.get(item.shift.employee_id) ?? 0) + (item.end - item.start) / 60);
  const byCell = Map.groupBy ? Map.groupBy(analysis.placed, (item) => `${item.shift.employee_id}/${item.day}`) : groupByCell(analysis.placed);
  const worksIn = (person, id) => person.role_ids.some((role) => roles.get(role)?.area_id === id) || analysis.placed.some((item) => item.shift.employee_id === person.id && item.areaId === id);

  // Kitchen with kitchen, floor with floor: people follow the area of their first role, then the alphabet.
  const areaOrder = new Map([...data.areas].sort((a, b) => a.id - b.id).map((area, i) => [area.id, i]));
  const place = (person) => areaOrder.get(roles.get(Math.min(...person.role_ids))?.area_id) ?? 999;
  people.sort((a, b) => place(a) - place(b) || byName(a, b));

  return {
    monday, data, ...analysis, styles, roles, employees, locks, assigned, byCell, areaId,
    areas: areaId ? data.areas.filter((area) => area.id === areaId) : data.areas,
    people: areaId ? people.filter((person) => worksIn(person, areaId)) : people,
    styleOf: (id) => styles.get(id) ?? NO_AREA,
    roleName: (id) => roles.get(id)?.name ?? "Puesto borrado",
    isClosed: (day) => Boolean(data.settings.find((item) => item.week_day === day)?.is_closed),
    isEmpty: analysis.placed.length === 0,
    today: today(),
  };
}

function groupByCell(items) {
  const map = new Map();
  for (const item of items) {
    const key = `${item.shift.employee_id}/${item.day}`;
    map.set(key, [...(map.get(key) ?? []), item]);
  }
  return map;
}

export function mount(main, { params, signal }) {
  if (store.branches.length === 0) {
    replace(main, h("h1", { class: "sr-only" }, "Semana"), isOwner() ? onboarding(null) : emptyState({ title: "Todavía no tenés sucursal", text: "Pedile al dueño que te asigne una." }));
    return null;
  }

  const branchId = store.branchId;
  const state = { monday: null, areaId: null, day: 0, data: null, model: null };

  const title = h("h1", { tabIndex: -1 });
  const currentButton = button("Hoy", { onClick: () => go(mondayOf(today()), weekday(today())), "data-focus-key": "today" });
  const printButton = button("Imprimir", { class: "btn-print", iconName: "print", onClick: () => window.print() });
  const generateButton = button("Generar semana", { kind: "primary", iconName: "week", "data-focus-key": "generate", onClick: () => state.data && askGenerate({ branchId, monday: state.monday, count: state.model.placed.length }) });
  const filters = h("div", { class: "week-filters" });
  const summary = h("div", { class: "week-summary", role: "status" });
  const panel = h("div", { class: "week-panel" });
  const body = h("div", { class: "week-body" });
  const load = createLoader(body, { signal, rows: 10 });

  replace(main,
    h("header", { class: "week-head" },
      h("div", { class: "week-when" }, title,
        h("div", { class: "week-nav" }, iconButton("Semana anterior", "left", () => go(addDays(state.monday, -7)), { "data-focus-key": "prev" }), currentButton, iconButton("Semana siguiente", "right", () => go(addDays(state.monday, 7)), { "data-focus-key": "next" }))),
      h("div", { class: "actions" }, printButton, generateButton)),
    h("div", { class: "week-bar" }, filters, summary), panel, body);

  function go(monday, day = state.day) {
    remember({ monday, day });
    apply({ monday, day, areaId: state.areaId });
  }

  function remember({ monday = state.monday, day = state.day, areaId = state.areaId }, push = true) {
    rewrite("/semana", { sucursal: isOwner() && store.branches.length > 1 ? branchId : null, semana: monday, dia: day || null, area: areaId }, { push });
  }

  function readParams(next) {
    const given = isIsoDate(next.semana);
    const base = given ? { monday: mondayOf(next.semana), day: 0 } : store.week ?? { monday: mondayOf(today()), day: weekday(today()) };
    return { monday: base.monday, day: /^[0-6]$/.test(next.dia ?? "") ? Number(next.dia) : base.day, areaId: Number(next.area) || null };
  }

  function apply({ monday, day, areaId }) {
    const sameWeek = monday === state.monday;
    Object.assign(state, { monday, day, areaId });
    store.week = { monday, day };
    remember({}, false);
    title.textContent = weekLabel(monday);
    title.setAttribute("aria-label", `Semana del ${weekLabelLong(monday)}`);
    currentButton.classList.toggle("is-current", monday === mondayOf(today()));
    if (sameWeek && state.data) draw();
    else reload();
    drawPanel();
  }

  function reload({ quiet = false } = {}) {
    const { monday } = state;
    if (!quiet) {
      // Nothing of the previous week stays on screen while the new one arrives.
      state.data = state.model = null;
      replace(summary);
      replace(filters);
    }
    printButton.disabled = generateButton.disabled = !state.data;
    return load((abort) => fetchWeek(branchId, monday, abort), (data) => { state.data = data; draw(); }, { quiet });
  }

  function draw() {
    const { data } = state;
    if (state.areaId && !data.areas.some((area) => area.id === state.areaId)) state.areaId = null;
    const key = document.activeElement?.dataset?.focusKey;
    const setup = needsSetup(data) && data.shifts.length === 0;
    state.model = buildModel(state.monday, data, state.areaId);
    const model = state.model;
    const context = { model, branchId, day: state.day, reload: () => reload({ quiet: true }), selectDay: (day) => { state.day = day; store.week = { monday: state.monday, day }; remember({ day }, false); draw(); } };

    printButton.disabled = setup || model.isEmpty;
    generateButton.disabled = setup;
    generateButton.classList.toggle("btn-primary", model.isEmpty);
    drawFilters(setup);
    drawSummary(setup);
    drawPanel();
    replace(body, setup ? onboarding(data) : [
      model.isEmpty && h("div", { class: "empty-note" }, notice("info", wideEnough.matches ? "Generala con el equipo y las áreas cargadas, o agregá turnos a mano eligiendo un día en la fila de cada persona." : "Generala con el equipo y las áreas cargadas, o agregá turnos a mano día por día.", { title: "Esta semana todavía no tiene turnos" })),
      wideEnough.matches ? renderGrid(context) : renderDay(context),
    ]);
    if (key) document.querySelector(`main [data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  function drawFilters(setup) {
    if (setup || state.data.areas.length < 2) return replace(filters);
    const option = (id, content, label) => h("button", { type: "button", class: "filter", "aria-pressed": state.areaId === id, "aria-label": label, data: { focusKey: `filter-${id}` }, on: { click: () => { state.areaId = id; remember({}, false); draw(); } } }, content);
    replace(filters, h("div", { role: "group", "aria-label": "Filtrar por área", class: "filter-group" }, option(null, "Todas"),
      state.data.areas.map((area) => option(area.id, [areaCode(state.model.styleOf(area.id)), h("span", null, area.name)]))));
  }

  function drawSummary(setup) {
    if (setup || state.model.isEmpty) return replace(summary);
    const { model } = state;
    const missing = model.areas.reduce((sum, area) => sum + model.coverage.get(area.id).reduce((total, cell) => total + cell.missing, 0), 0);
    const placed = model.areaId ? model.placed.filter((item) => item.areaId === model.areaId) : model.placed;
    const worked = placed.reduce((sum, item) => sum + (item.end - item.start) / 60, 0);
    const contracted = model.data.employees.reduce((sum, person) => sum + weeklyHours(person.monthly_hours), 0);
    const priced = placed.filter((item) => typeof model.employees.get(item.shift.employee_id)?.hourly_wage === "number");
    const unpriced = new Set(placed.filter((item) => !priced.includes(item)).map((item) => item.shift.employee_id)).size;
    const cost = priced.reduce((sum, item) => sum + ((item.end - item.start) / 60) * model.employees.get(item.shift.employee_id).hourly_wage, 0);
    replace(summary,
      missing > 0
        ? h("p", { class: "summary-bad" }, icon("alert", 18), h("strong", null, `Faltan ${hours(missing)}`), " para llegar al mínimo")
        : h("p", { class: "summary-good" }, icon("check", 18), h("strong", null, "Mínimos cubiertos")),
      h("p", null, h("strong", null, hours(worked)), model.areaId ? " en esta área" : ` de ${num(contracted)} contratadas`),
      cost > 0 && h("p", null, h("strong", null, moneyWhole(cost)), " en sueldos", unpriced > 0 && ` (falta el valor hora de ${plural(unpriced, "persona", "personas")})`));
  }

  function drawPanel() {
    generateButton.setAttribute("aria-disabled", String(isGenerating(branchId, state.monday)));
    replace(panel, generationPanel({ branchId, monday: state.monday, count: state.model?.placed.length ?? 0, reload: () => reload() }));
  }

  onGenerationChange((change) => {
    if (signal.aborted) return false;
    if (change.branchId !== branchId || change.monday !== state.monday) return false;
    drawPanel();
    if (change.finished) reload({ quiet: Boolean(state.data) });
    return true;
  });

  const redraw = () => state.data && draw();
  wideEnough.addEventListener("change", redraw);
  const beforePrint = () => state.model && !state.model.isEmpty && buildPrintSheet(state.model);
  window.addEventListener("beforeprint", beforePrint);
  signal.addEventListener("abort", () => {
    wideEnough.removeEventListener("change", redraw);
    window.removeEventListener("beforeprint", beforePrint);
    document.getElementById("print").replaceChildren();
  });

  apply(readParams(params));
  return { onParams: (next) => apply(readParams(next)) };
}
