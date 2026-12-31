// Turnos: carga los datos y reparte el trabajo entre la semana, el mes, la lista, la vista por día y los diálogos.
import { download, toCsv } from "../csv.js";
import { buildModel, costOf, fetchWeeks, metricsOf } from "../data.js";
import { DAYS, addDays, clock, diffDays, firstWeekOf, isIsoDate, lastOfMonth, mondayOf, monthLabel, monthOfWeek, today, weekLabelLong, weekday } from "../dates.js";
import { h, replace } from "../dom.js";
import { hours, moneyWhole, num, sentence } from "../format.js";
import { paidHours } from "../hours.js";
import { t, tn } from "../i18n.js";
import { icon } from "../icons.js";
import { openMenu } from "../menu.js";
import { link, rewrite } from "../router.js";
import { followPulse, openCovers } from "../pulse.js";
import { isOwner, store } from "../store.js";
import { areaMark, button, createLoader, emptyState, linkButton, monthPicker, notice, segmented, tabs, toast, weekPicker } from "../ui.js";
import { costGaps } from "./common.js";
import { coverBoard, openCoverDialog } from "./cover.js";
import { needsSetup, onboarding } from "./onboarding.js";
import { openShiftDialog } from "./shift-dialog.js";
import { renderDay } from "./week-day.js";
import { renderCoverage } from "./week-cover.js";
import { askGenerate, countsOf, generationPanel, isGenerating, onGenerationChange } from "./week-generate.js";
import { renderGrid } from "./week-grid.js";
import { renderList } from "./week-list.js";
import { renderMonth } from "./week-month.js";
import { buildPrintSheet } from "./week-print.js";
import { createPublisher } from "./week-publish.js";

const wideEnough = window.matchMedia("(min-width: 900px)");
const VIEWS = [{ id: "semana", label: t("Semana") }, { id: "mes", label: t("Mes") }, { id: "lista", label: t("Lista") }];

export function mount(main, { params, signal }) {
  if (store.branches.length === 0) {
    replace(main, h("h1", { class: "sr-only" }, t("Turnos")), isOwner() ? onboarding(null) : emptyState({ title: t("Todavía no tenés sucursal"), text: t("Pedile al dueño que te asigne una.") }));
    return null;
  }

  const branchId = store.branchId;
  const state = { tab: "horarios", monday: null, day: 0, view: "semana", areaId: null, roleId: null, query: "", data: null, model: null, loaded: "", openShift: null, openCover: null };
  const listState = { sort: "when", descending: false, page: 0, size: 25 };

  const title = h("h1", { tabIndex: -1 }, t("Turnos"));
  const picker = h("div");
  const share = button(t("Compartir"), { iconName: "download", "aria-haspopup": "menu", "aria-expanded": "false", onClick: () => openShare() });
  const add = button(t("Agregar turno"), { iconName: "plus", "data-focus-key": "add-shift", onClick: () => state.model && openShiftDialog(context(), { day: state.day }) });
  const generateButton = button(t("Generar semana"), { kind: "primary", iconName: "wand", "data-focus-key": "generate", onClick: () => state.data && askGenerate({ branchId, monday: state.monday, ...countsOf(state.model) }) });
  const search = h("input", { type: "search", id: "week-search", placeholder: t("Buscar persona"), "aria-label": t("Buscar persona"), autocomplete: "off", on: { input: () => { state.query = search.value; draw(); } } });
  const viewSlot = h("div");
  const areaSlot = h("div");
  const roleSlot = h("div");
  const tabSlot = h("div");
  const searchBox = h("div", { class: "search-box is-short" }, icon("search", 18), search);
  const toolbar = h("div", { class: "toolbar" }, viewSlot, searchBox, areaSlot, roleSlot);
  const board = coverBoard({ reload: () => reload({ quiet: true }) });
  const publisher = createPublisher({ branchId, reload: () => reload({ quiet: true }), namesOf: () => state.model.employees, onPublished: () => drawPanel() });
  const summary = h("div", { class: "week-summary", role: "status" });
  const panel = h("div", { class: "week-panel" });
  const body = h("div", { class: "week-body" });
  const load = createLoader(body, { signal, rows: 10 });

  replace(main, h("header", { class: "week-head" }, h("div", { class: "week-when" }, title, picker), h("div", { class: "actions" }, share, add, generateButton)), board.el, publisher.el, tabSlot, toolbar, panel, body, summary);
  board.show(openCovers());
  followPulse(() => board.show(openCovers()), signal);

  const isMonth = () => state.view === "mes";
  const isCoverage = () => state.tab === "cobertura";
  /** A month is read whole, from the Monday of its first day to the Sunday of its last one. */
  function rangeOf() {
    if (!isMonth()) return { from: state.monday, weeks: 1 };
    const month = monthOfWeek(state.monday);
    const from = mondayOf(`${month}-01`);
    return { from, weeks: diffDays(from, addDays(mondayOf(lastOfMonth(month)), 7)) / 7 };
  }

  function go(change, { push = true } = {}) {
    const next = { ...state, ...change };
    rewrite("/semana", addressOf(next), { push });
    apply(next);
  }

  const addressOf = ({ tab, monday, day, view, areaId, roleId }) => ({ sucursal: isOwner() && store.branches.length > 1 ? branchId : null, semana: monday, ver: tab === "cobertura" ? tab : null, vista: view === "semana" ? null : view, dia: day || null, area: areaId, puesto: roleId });

  function readParams(next) {
    const base = isIsoDate(next.semana) ? { monday: mondayOf(next.semana), day: 0 } : store.week ?? { monday: mondayOf(today()), day: weekday(today()) };
    const tab = next.ver === "cobertura" ? "cobertura" : "horarios";
    return {
      tab, monday: base.monday, day: /^[0-6]$/.test(next.dia ?? "") ? Number(next.dia) : base.day, view: tab === "horarios" && VIEWS.some((view) => view.id === next.vista) ? next.vista : "semana",
      areaId: Number(next.area) || null, roleId: Number(next.puesto) || null, openShift: Number(next.turno) || null, openCover: Number(next.cubrir) || null,
    };
  }

  function apply({ tab, monday, day, view, areaId, roleId, openShift = null, openCover = null }) {
    if (view !== state.view || monday !== state.monday) listState.page = 0;
    Object.assign(state, { tab, monday, day, view, areaId, roleId, openShift, openCover });
    store.week = { monday, day };
    rewrite("/semana", addressOf(state));
    title.setAttribute("aria-label", isMonth() ? t("Turnos de {month}", { month: monthLabel(monthOfWeek(monday)) }) : t("Turnos de la semana del {week_label_long}", { week_label_long: weekLabelLong(monday) }));
    keepFocus(() => {
      replace(tabSlot, tabs(t("Turnos"), [{ id: "horarios", label: t("Horarios"), href: link("/semana", addressOf({ ...state, tab: "horarios" })) }, { id: "cobertura", label: t("Cobertura"), href: link("/semana", addressOf({ ...state, tab: "cobertura", view: "semana", roleId: null })) }], tab));
      replace(viewSlot, !isCoverage() && segmented(t("Vista"), VIEWS, view, (id) => go({ view: id })));
      viewSlot.hidden = searchBox.hidden = roleSlot.hidden = isCoverage();
      replace(picker, isMonth() ? monthPicker(monthOfWeek(monday), (month) => go({ monday: month === monthOfWeek(today()) ? mondayOf(today()) : firstWeekOf(month), day: 0 }))
        : weekPicker(monday, (next) => go({ monday: next, day: next === mondayOf(today()) ? weekday(today()) : state.day })));
    });
    const { from, weeks } = rangeOf();
    if (state.data && state.loaded === `${from}/${weeks}`) { draw(); if (isMonth()) publisher.hide(); else publisher.show(monday, signal); }
    else reload();
  }

  /** Redrawing the controls must not send the keyboard back to the start of the page. */
  function keepFocus(change) {
    const key = document.activeElement?.dataset?.focusKey;
    change();
    if (key && document.activeElement === document.body) main.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  function reload({ quiet = false } = {}) {
    const { from, weeks } = rangeOf();
    if (!quiet) {
      // Nothing of the previous week stays on screen while the new one arrives.
      state.data = state.model = null;
      replace(summary);
      drawButtons();
      drawPanel();
    }
    return load((abort) => fetchWeeks(branchId, from, weeks, abort), (data) => { state.data = data; state.loaded = `${from}/${weeks}`; draw(); refreshPublication(); }, { quiet });
  }

  function refreshPublication() {
    if (isMonth()) publisher.hide(); else publisher.refresh(state.monday, signal);
  }

  const context = () => ({
    model: state.model, branchId, day: state.day, reload: () => reload({ quiet: true }),
    selectDay: (day) => go({ day }, { push: false }),
    coverageLink: (day) => link("/semana", addressOf({ ...state, tab: "cobertura", view: "semana", roleId: null, day })),
    openWeek: (iso) => go({ view: "semana", monday: mondayOf(iso), day: weekday(iso) }),
  });

  function draw() {
    const { data } = state;
    if (!data) return;
    if (state.areaId && !data.areas.some((area) => area.id === state.areaId)) state.areaId = null;
    if (state.roleId && !data.roles.some((role) => role.id === state.roleId && (!state.areaId || role.area_id === state.areaId))) state.roleId = null;
    const setup = needsSetup(data) && data.shifts.length === 0;
    state.model = buildModel(state.monday, data, isCoverage() ? { areaId: state.areaId } : state);
    const { model } = state;

    toolbar.hidden = tabSlot.hidden = setup;
    keepFocus(() => {
      drawButtons(setup);
      drawFilters();
      drawSummary(setup);
      drawPanel();
      replace(body, setup ? onboarding(data) : content(model));
    });
    if (state.openShift) {
      const item = model.placed.find((one) => one.shift.id === state.openShift);
      state.openShift = null;
      if (item) openShiftDialog(context(), { shift: item.shift });
      else toast(t("Ese turno ya no existe."), "bad");
    }
    if (state.openCover) {
      const request = openCovers().find((one) => one.shift_id === state.openCover);
      const item = model.placed.find((one) => one.shift.id === state.openCover);
      state.openCover = null;
      if (item) openCoverDialog({ shiftId: item.shift.id, name: request?.absent_name ?? model.employees.get(item.shift.employee_id).name, reload: () => reload({ quiet: true }) });
      else toast(t("Ese turno ya no existe."), "bad");
    }
  }

  function content(model) {
    if (model.isFiltered && model.people.length === 0) return emptyState({ title: t("Nadie coincide con los filtros"), actions: [button(t("Quitar los filtros"), { onClick: clearFilters })] });
    if (isCoverage()) return state.data.areas.length === 0 ? emptyState({ title: t("Todavía no hay áreas"), text: t("La cobertura compara la gente que hay con la que pide cada área."), actions: [linkButton(t("Agregar áreas"), "#/areas", "primary")] }) : renderCoverage(context(), { wide: wideEnough.matches });
    if (isMonth()) return renderMonth({ ...context(), month: monthOfWeek(state.monday), filter: state });
    if (state.view === "lista") return model.isEmpty ? emptyState({ title: t("Esta semana todavía no tiene turnos"), text: t("Generala desde el planificador o agregá el primero a mano."), actions: [button(t("Agregar turno"), { onClick: () => add.click() })] }) : renderList(context(), listState);
    return [
      model.isEmpty && h("div", { class: "empty-note" }, notice("info", wideEnough.matches ? t("Generala con el equipo y las áreas cargadas, o agregá turnos a mano eligiendo un día en la fila de cada persona.") : t("Generala con el equipo y las áreas cargadas, o agregá turnos a mano día por día."), { title: t("Esta semana todavía no tiene turnos") })),
      wideEnough.matches ? renderGrid(context()) : renderDay(context()),
    ];
  }

  function clearFilters() {
    search.value = state.query = "";
    go({ areaId: null, roleId: null }, { push: false });
    search.focus();
  }

  function drawButtons(setup = false) {
    const ready = Boolean(state.data) && !setup;
    share.disabled = add.disabled = generateButton.disabled = !ready;
    generateButton.hidden = isMonth();
    add.hidden = isMonth();
    generateButton.classList.toggle("btn-primary", !state.model || state.model.isEmpty);
  }

  function drawFilters() {
    const { areas, roles } = state.data;
    const option = (id, content, label) => h("button", { type: "button", class: "filter", "aria-pressed": state.areaId === id, "aria-label": label, data: { focusKey: `filter-${id}` }, on: { click: () => go({ areaId: id, roleId: null }, { push: false }) } }, content);
    replace(areaSlot, areas.length > 1 && h("div", { role: "group", "aria-label": t("Filtrar por área"), class: "filter-group" }, option(null, t("Todas"), t("Todas las áreas")), areas.map((area) => option(area.id, [areaMark(state.model.styleOf(area.id)), h("span", null, area.name)]))));
    const choices = roles.filter((role) => !state.areaId || role.area_id === state.areaId);
    replace(roleSlot, choices.length > 1 && h("select", { "aria-label": t("Filtrar por puesto"), class: state.roleId && "is-set", data: { focusKey: "filter-role" }, on: { change: (event) => go({ roleId: Number(event.target.value) || null }, { push: false }) } },
      h("option", { value: "" }, t("Todos los puestos")), choices.map((role) => h("option", { value: role.id, selected: role.id === state.roleId }, role.name))));
  }

  function drawSummary(setup) {
    if (setup || isMonth() || state.model.isEmpty) return replace(summary);
    const { model } = state;
    const totals = metricsOf(model);
    const partial = Boolean(model.areaId || model.roleId);
    replace(summary,
      // Coverage belongs to the whole team: it says nothing about the person being searched.
      !model.query.trim() && (totals.missing > 0
        ? h("div", { class: "is-bad" }, icon("alert", 18), h("strong", null, t("Faltan {hours}", { hours: hours(totals.missing) })), t("para llegar al mínimo"), !isCoverage() && h("a", { href: context().coverageLink(state.day) }, t("Ver cobertura")))
        : totals.required > 0 && h("div", { class: "is-good" }, icon("check", 18), h("strong", null, t("Mínimos cubiertos")))),
      h("div", null, h("strong", null, hours(totals.hours)), partial ? t("con este filtro") : t("de {contracted} de contrato", { contracted: num(totals.contracted) })),
      h("div", null, h("strong", null, num(totals.shifts)), totals.shifts === 1 ? t("turno") : t("turnos")),
      h("div", null, h("strong", null, num(totals.people)), tn(model.people.filter((person) => !person.gone).length, "de {n} persona con turnos", "de {n} personas con turnos")),
      totals.cost > 0 && h("div", null, h("strong", null, moneyWhole(totals.cost)), t("en sueldos"), totals.unassigned > 0 && ` ${t("({money_whole} de quienes no tienen turnos)", { money_whole: moneyWhole(totals.unassigned) })}`, costGaps(totals) && `. ${costGaps(totals)}`),
      h("div", { class: "saved" }, icon("check", 16), t("Se guarda solo. El equipo lo ve cuando publicás")));
  }

  function drawPanel() {
    generateButton.setAttribute("aria-disabled", String(isGenerating(branchId, state.monday)));
    replace(panel, !isMonth() && generationPanel({ branchId, monday: state.monday, model: state.model, reload: () => reload() }));
  }

  function openShare() {
    const nothing = !state.model || state.data.shifts.length === 0;
    openMenu(share, [
      { label: t("Imprimir la semana"), hint: isMonth() ? t("Elegí antes la vista Semana") : t("Una hoja A4 para la cocina"), icon: "print", disabled: nothing || isMonth() || state.model.isEmpty, run: () => window.print() },
      { label: isMonth() ? t("Descargar el mes") : t("Descargar la semana"), hint: t("Planilla para Excel o Google Sheets (CSV)"), icon: "download", disabled: nothing, run: exportCsv },
      { label: t("Copiar mensaje para el grupo"), hint: isMonth() ? t("Elegí antes la vista Semana") : publisher.published ? t("Con lo último que publicaste") : t("Primero publicá la semana"), icon: "copy", disabled: isMonth() || !publisher.published, run: publisher.openMessage },
      "-", { note: t("La hoja y la planilla salen de los turnos en pantalla, estén publicados o no.") },
    ], { label: t("Compartir") });
  }

  function exportCsv() {
    const { from, weeks } = rangeOf();
    const month = monthOfWeek(state.monday);
    let count = 0;
    const rows = [[t("Fecha"), t("Día"), t("Persona"), t("Puesto"), t("Área"), t("Entrada"), t("Salida"), t("Horas"), t("Horas pagas"), t("Valor hora"), t("Costo"), t("De eso, bonos")]];
    for (let i = 0; i < weeks; i++) {
      const model = buildModel(addDays(from, 7 * i), state.data, state);
      const shown = new Set(model.people.map((person) => person.id));
      for (const item of [...model.placed].sort((a, b) => a.start - b.start)) {
        if (!model.matches(item) || !shown.has(item.shift.employee_id) || (isMonth() && !item.shift.date.startsWith(month))) continue;
        const person = model.employees.get(item.shift.employee_id);
        const length = (item.end - item.start) / 60;
        const paid = paidHours(item.end - item.start, person);
        count += 1;
        rows.push([item.shift.date, sentence(DAYS[item.day]), person.name, model.roleName(item.shift.role_id), model.styleOf(item.areaId).area?.name ?? "", clock(item.start), clock(item.end), length, paid, person.hourly_wage ?? "", costOf(model, item) ?? "", model.costs.items.get(item.shift.id)?.bonus ?? ""]);
      }
      // So that the column adds up to the cost of the screen
      if (!model.areaId && !model.roleId && (!isMonth() || monthOfWeek(model.monday) === month)) for (const person of model.people.filter((one) => model.costs.unassigned.has(one.id))) {
        rows.push([model.monday, t("Semana sin turnos"), person.name, t("Sueldo fijo sin asignar"), "", "", "", 0, 0, "", model.costs.unassigned.get(person.id), 0]);
      }
    }
    if (count === 0) return toast(t("No hay turnos para descargar con estos filtros."), "bad");
    download(`turnos-${isMonth() ? month : state.monday}.csv`, toCsv(rows));
    toast(tn(count, "Planilla descargada: {n} turno.", "Planilla descargada: {n} turnos."));
  }

  onGenerationChange((change) => {
    if (signal.aborted || isMonth()) return false;
    if (change.branchId !== branchId || change.monday !== state.monday) return false;
    drawPanel();
    if (change.finished) reload({ quiet: Boolean(state.data) });
    return true;
  });

  const redraw = () => state.data && draw();
  wideEnough.addEventListener("change", redraw);
  // The sheet for the wall has everybody of the area, whatever is being searched on screen.
  const beforePrint = () => state.model && !isMonth() && !state.model.isEmpty && buildPrintSheet(buildModel(state.monday, state.data, { areaId: state.areaId }));
  window.addEventListener("beforeprint", beforePrint);
  signal.addEventListener("abort", () => {
    wideEnough.removeEventListener("change", redraw);
    window.removeEventListener("beforeprint", beforePrint);
    document.getElementById("print").replaceChildren();
  });

  apply(readParams(params));
  return { onParams: (next) => apply(readParams(next)) };
}
