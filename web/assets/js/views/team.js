// Equipo: quiénes son, qué puestos cubren, cuántas horas tienen esta semana y cómo están hoy.
import { NO_AREA, styleAreas } from "../area-style.js";
import { fetchBranch, fetchShifts, sinceMonday } from "../data.js";
import { addDays, mondayOf, today } from "../dates.js";
import { h, replace } from "../dom.js";
import { fold, hours, money } from "../format.js";
import { paidHours, weeklyHours } from "../hours.js";
import { t, tn } from "../i18n.js";
import { icon } from "../icons.js";
import { openMenu } from "../menu.js";
import { amountOf, hourBase, isSalaried } from "../pay.js";
import { link, rewrite } from "../router.js";
import { store } from "../store.js";
import { dataTable } from "../table.js";
import { avatar, button, createLoader, emptyState, iconButton, linkButton, pageHead, status } from "../ui.js";
import { roleTags, withoutBranch } from "./common.js";
import { ACCESS, openAccessDialog, setActive } from "./access.js";
import { openBonusesDialog } from "./pay-dialogs.js";
import { openAbsenceDialog, openEmployeeDialog, openLocksDialog, removePerson } from "./team-dialogs.js";
import { isTouring } from "./tour.js";
import { lockText } from "./week-parts.js";

const STATES = { trabaja: t("Trabaja hoy"), libre: t("Sin turno hoy"), ausente: t("Ausente hoy"), "sin-puesto": t("Sin puesto"), "sin-acceso": t("Sin acceso a la app"), inactivas: t("Inactivas") };

/** How somebody is today: absent, working, free or without a role. */
export function todayOf(person, locks, shifts) {
  if (!person.is_active) return { id: "inactivas", text: t("Inactiva"), kind: "plain" };
  const date = today();
  const lock = locks.find((item) => item.employee_id === person.id && item.locked_date === date);
  if (lock) return { id: "ausente", text: lockText(lock.lock_reason), kind: `off-${lock.lock_reason ?? "none"}`, icon: lock.lock_reason ?? "lock" };
  const shift = shifts.find((item) => item.employee_id === person.id && item.date === date);
  if (shift) return { id: "trabaja", text: t("Hoy, {start_date_time}–{end_date_time}", { start_date_time: shift.start_date_time.slice(11, 16), end_date_time: shift.end_date_time.slice(11, 16) }), kind: "good", icon: "clock" };
  if (person.role_ids.length === 0) return { id: "sin-puesto", text: t("Sin puesto"), kind: "warn", icon: "alert" };
  return { id: "libre", text: t("Sin turno hoy"), kind: "plain" };
}

export function mount(main, { params, signal }) {
  const branchId = store.branchId;
  if (!branchId) { replace(main, withoutBranch(t("Equipo"))); return null; }

  const filters = { query: "", area: Number(params.area) || null, role: null, state: params.estado in STATES ? params.estado : "" };
  const table = { sort: "name", descending: false, page: 0, size: 25 };
  let data = null;

  const add = button(t("Agregar persona"), { kind: "primary", iconName: "plus", "data-focus-key": "add", disabled: true, onClick: () => openEmployeeDialog({ data, branchId, reload, guided: isTouring("/equipo") }) });
  const search = h("input", { type: "search", placeholder: t("Buscar por nombre o puesto"), "aria-label": t("Buscar por nombre o puesto"), autocomplete: "off", on: { input: () => { filters.query = search.value; table.page = 0; drawList(); } } });
  const select = (name, label, onPick) => h("select", { "aria-label": label, data: { focusKey: `filter-${name}` }, on: { change: (event) => { onPick(event.target.value); table.page = 0; drawTools(); drawList(); } } });
  const areaPick = select("area", t("Filtrar por área"), (value) => { filters.area = Number(value) || null; filters.role = null; });
  const rolePick = select("role", t("Filtrar por puesto"), (value) => { filters.role = Number(value) || null; });
  const statePick = select("state", t("Filtrar por estado"), (value) => { filters.state = value; });
  const count = h("p", { class: "muted", role: "status" });
  const tools = h("div", { class: "toolbar", hidden: true }, h("div", { class: "search-box" }, icon("search", 18), search), areaPick, rolePick, statePick, h("div", { class: "toolbar-end" }, count));
  const body = h("div");
  const load = createLoader(body, { signal, rows: 9 });
  replace(main, pageHead(t("Equipo"), { lead: t("Los puestos deciden dónde puede trabajar cada persona y el contrato, hasta cuántas horas puede recibir al generar."), actions: [add] }), tools, body);

  const reload = (quiet = true) => load(async (abort) => {
    const monday = mondayOf(today());
    const [branch, shifts] = await Promise.all([fetchBranch(branchId, abort, { since: sinceMonday() }), fetchShifts(branchId, monday, addDays(monday, 6), abort)]);
    const worked = new Map();
    const people = new Map([...branch.employees, ...branch.former].map((person) => [person.id, person]));
    for (const shift of shifts) worked.set(shift.employee_id, (worked.get(shift.employee_id) ?? 0) + paidHours((Date.parse(`${shift.end_date_time}Z`) - Date.parse(`${shift.start_date_time}Z`)) / 60000, people.get(shift.employee_id)));
    return { ...branch, shifts, worked, styles: styleAreas(branch.areas), roleOf: new Map(branch.roles.map((role) => [role.id, role])) };
  }, (next) => { data = next; draw(); }, { quiet });

  function draw() {
    add.disabled = false;
    const anybody = data.employees.length + data.former.length > 0;
    tools.hidden = !anybody;
    if (anybody) { drawTools(); return drawList(); }
    replace(body, data.roles.length === 0
      ? emptyState({ title: t("Antes del equipo, los puestos"), text: t("Para que alguien reciba turnos necesita un puesto, por ejemplo Cocinero en Cocina. Creá las áreas y los puestos y volvé acá."), actions: [linkButton(t("Crear áreas y puestos"), "#/areas", "primary")] })
      : emptyState({ title: t("Todavía no hay nadie en el equipo"), text: t("Sumá a cada persona con sus puestos y las horas por mes de su contrato. Con eso se arma la semana."), actions: [button(t("Agregar persona"), { kind: "primary", onClick: () => add.click() })] }));
  }

  function drawTools() {
    const fill = (el, first, options, value) => { replace(el, h("option", { value: "" }, first), options.map(([id, text]) => h("option", { value: id, selected: String(id) === String(value ?? "") }, text))); el.classList.toggle("is-set", Boolean(value)); };
    fill(areaPick, t("Todas las áreas"), data.areas.map((area) => [area.id, area.name]), filters.area);
    fill(rolePick, t("Todos los puestos"), data.roles.filter((role) => !filters.area || role.area_id === filters.area).map((role) => [role.id, role.name]), filters.role);
    fill(statePick, t("Todos los estados"), Object.entries(STATES), filters.state);
    rewrite("/equipo", { sucursal: params.sucursal, area: filters.area, estado: filters.state });
  }

  function drawList() {
    if (!data) return;
    const key = document.activeElement?.dataset?.focusKey;
    const wanted = fold(filters.query.trim());
    const inactive = filters.state === "inactivas";
    const everybody = inactive ? data.former : data.employees;
    const state = new Map(everybody.map((person) => [person.id, todayOf(person, data.locks, data.shifts)]));
    const rows = everybody.filter((person) => {
      const roles = person.role_ids.map((id) => data.roleOf.get(id)).filter(Boolean);
      return (!wanted || [person.name, ...roles.map((role) => role.name)].some((text) => fold(text).includes(wanted)))
        && (!filters.area || roles.some((role) => role.area_id === filters.area)) && (!filters.role || person.role_ids.includes(filters.role))
        && (!filters.state || (filters.state === "sin-puesto" ? person.role_ids.length === 0 : filters.state === "sin-acceso" ? person.access !== "active" : state.get(person.id).id === filters.state));
    });
    count.textContent = rows.length === everybody.length ? (inactive ? tn(rows.length, "{n} inactiva", "{n} inactivas") : tn(rows.length, "{n} persona", "{n} personas")) : tn(everybody.length, "{n2} de {n} persona", "{n2} de {n} personas", { n2: rows.length });
    if (rows.length === 0) return replace(body, emptyState({ title: inactive && everybody.length === 0 ? t("No hay personas inactivas") : t("Nadie coincide con los filtros"), actions: [button(t("Quitar los filtros"), { onClick: () => { search.value = ""; Object.assign(filters, { query: "", area: null, role: null, state: "" }); drawTools(); drawList(); search.focus(); } })] }));

    const mainStyle = (person) => data.styles.get(data.roleOf.get(Math.min(...person.role_ids))?.area_id) ?? NO_AREA;
    const areaNames = (person) => [...new Set(person.role_ids.map((id) => data.styles.get(data.roleOf.get(id)?.area_id)?.area.name).filter(Boolean))];
    const worked = (person) => data.worked.get(person.id) ?? 0;
    const columns = [
      { key: "name", label: t("Nombre"), header: true, sort: (person) => person.name, cell: (person) => h("span", { class: "person" }, avatar(person.name, mainStyle(person).tone), h("span", { class: "person-text" }, h("a", { class: "row-link", href: link("/equipo/persona", { id: person.id }), data: { focusKey: `p-${person.id}` } }, person.name), person.is_minor && h("span", { class: "cell-sub" }, t("16 o 17 años")))) },
      { key: "roles", label: t("Puestos"), cell: (person) => (person.role_ids.length > 0 ? roleTags(person, data.roleOf, data.styles, NO_AREA) : h("span", { class: "text-warn" }, t("Sin puesto"))) },
      { key: "area", label: t("Área"), extra: true, sort: (person) => areaNames(person).join(), cell: (person) => areaNames(person).join(", ") || h("span", { class: "muted" }, t("Ninguna")) },
      { key: "state", label: t("Hoy"), sort: (person) => state.get(person.id).text, cell: (person) => { const item = state.get(person.id); return status(item.kind, item.text, item.icon); } },
      { key: "access", label: t("App"), extra: true, sort: (person) => ACCESS[person.access].text, cell: (person) => (person.mail_failed ? status("warn", t("No le llega el correo"), "alert") : status(ACCESS[person.access].kind, ACCESS[person.access].text)) },
      { key: "contract", label: t("Contrato"), num: true, wide: true, sort: (person) => person.monthly_hours, cell: (person) => h("span", { class: "nowrap" }, t("{hours} por semana", { hours: hours(weeklyHours(person.monthly_hours)) }), h("span", { class: "cell-sub" }, t("{monthly_hours} por mes", { monthly_hours: person.monthly_hours }))) },
      { key: "worked", label: t("Esta semana"), sort: worked, cell: (person) => { const total = weeklyHours(person.monthly_hours); const over = worked(person) > total + 0.05; return h("span", { class: "load-cell" }, h("span", null, hours(worked(person)), over && h("span", { class: "text-warn" }, ` ${t("(pasa el contrato)")}`)), h("span", { class: ["meter", over && "is-over"], "aria-hidden": "true", vars: { fill: `${total > 0 ? Math.min(100, (worked(person) / total) * 100) : 0}%` } })); } },
      { key: "wage", label: t("Paga"), num: true, wide: true, sort: (person) => hourBase(person), cell: (person) => (amountOf(person) === null ? h("span", { class: "muted" }, t("Sin cargar")) : h("span", { class: "nowrap" }, money(amountOf(person)), h("span", { class: "cell-sub" }, isSalaried(person) ? t("por mes") : t("por hora"), person.bonuses.length > 0 && `, ${tn(person.bonuses.length, "{n} bono", "{n} bonos")}`))) },
      { key: "more", label: t("Acciones"), hidden: true, className: "row-actions", cell: (person) => { const more = iconButton(t("Acciones de {name}", { name: person.name }), "more", () => menuOf(person, more), { "aria-haspopup": "menu", "aria-expanded": "false" }); return more; } },
    ];
    replace(body, dataTable({ caption: t("Personas del equipo"), columns, rows, state: table, count: (n) => tn(n, "{n} persona", "{n} personas") }));
    if (key) document.querySelector(`main [data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  const menuOf = (person, anchor) => openMenu(anchor, !person.is_active ? [
    { label: t("Ver la ficha"), icon: "user", href: link("/equipo/persona", { id: person.id }) },
    { label: t("Reactivar"), icon: "check", run: async () => { if (await setActive(person, true)) reload(); } },
    "-",
    { label: t("Eliminar con todo su historial"), icon: "trash", danger: true, run: async () => { if (await removePerson(person)) reload(); } },
  ] : [
    { label: t("Ver la ficha"), icon: "user", href: link("/equipo/persona", { id: person.id }) },
    { label: t("Editar datos y puestos"), icon: "edit", run: () => openEmployeeDialog({ data, branchId, reload, person }) },
    { label: t("Bonos"), icon: "money", run: () => openBonusesDialog(person, { reload }) },
    { label: t("Cargar ausencia"), icon: "vacation", run: () => openAbsenceDialog({ people: data.employees, person, branchId, reload }) },
    { label: t("Ver sus días bloqueados"), icon: "lock", run: () => openLocksDialog({ person, branchId, reload }) },
    { label: person.access === "none" ? t("Dar acceso a la app") : t("Acceso a la app"), icon: "key", run: () => openAccessDialog(person, { reload }) },
    "-",
    { label: t("Desactivar"), hint: t("Conserva su historial"), icon: "close", run: async () => { if (await setActive(person, false)) reload(); } },
    { label: t("Eliminar"), icon: "trash", danger: true, run: async () => { if (await removePerson(person)) reload(); } },
  ], { label: t("Acciones de {name}", { name: person.name }) });

  reload(false);
  return null;
}
