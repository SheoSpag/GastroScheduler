// Equipo: la lista de personas con sus puestos, horas y próximos días bloqueados.
import { del, listAll } from "../api.js";
import { styleAreas, NO_AREA } from "../area-style.js";
import { shortDate, today } from "../dates.js";
import { confirmDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { byName, fold, hours, money, plural } from "../format.js";
import { weeklyHours } from "../hours.js";
import { icon } from "../icons.js";
import { isOwner, store } from "../store.js";
import { areaCode, button, createLoader, emptyState, iconButton, linkButton, pageHead, toast } from "../ui.js";
import { openEmployeeDialog, openLocksDialog, rangesOf } from "./team-dialogs.js";
import { lockText } from "./week-parts.js";

export function mount(main, { signal }) {
  const branchId = store.branchId;
  if (!branchId) {
    replace(main, pageHead("Equipo"), emptyState({ title: "Primero hace falta una sucursal", text: "Cada persona trabaja en una sucursal.", actions: isOwner() ? [linkButton("Crear sucursal", "#/sucursal", "primary")] : [] }));
    return null;
  }

  let data = null;
  let query = "";
  const add = button("Agregar persona", { kind: "primary", iconName: "plus", "data-focus-key": "add", disabled: true, onClick: () => openEmployeeDialog({ data, branchId, reload }) });
  const search = h("input", { type: "search", id: "team-search", placeholder: "Nombre o puesto", autocomplete: "off", on: { input: () => { query = search.value; drawList(); } } });
  const count = h("p", { class: "muted", role: "status" });
  const tools = h("div", { class: "list-tools", hidden: true }, h("div", { class: "search" }, h("label", { for: "team-search" }, "Buscar"), h("div", { class: "search-box" }, icon("search", 18), search)), count);
  const body = h("div");
  const load = createLoader(body, { signal, rows: 8 });
  replace(main, pageHead("Equipo", { actions: [add] }), tools, body);

  async function fetchTeam(abort) {
    const base = `/branch/${branchId}`;
    const [employees, roles, areas, locks] = await Promise.all(["employees", "roles", "areas", "locks"].map((name) => listAll(`${base}/${name}`, { signal: abort })));
    return { employees: employees.sort(byName), roles, areas, locks, styles: styleAreas(areas) };
  }

  function reload(quiet = true) {
    return load(fetchTeam, (next) => { data = next; draw(); }, { quiet });
  }

  function draw() {
    add.disabled = false;
    tools.hidden = data.employees.length === 0;
    if (data.employees.length > 0) return drawList();
    replace(body, data.roles.length === 0
      ? emptyState({ title: "Antes del equipo, los puestos", text: "Para que alguien reciba turnos necesita un puesto, por ejemplo Cocinero en Cocina. Creá las áreas y los puestos y volvé acá.", actions: [linkButton("Crear áreas y puestos", "#/areas", "primary")] })
      : emptyState({ title: "Todavía no hay nadie en el equipo", text: "Sumá a cada persona con sus puestos y las horas por mes de su contrato. Con eso se arma la semana.", actions: [button("Agregar persona", { kind: "primary", onClick: () => add.click() })] }));
  }

  function drawList() {
    if (!data) return;
    const key = document.activeElement?.dataset?.focusKey;
    const wanted = fold(query.trim());
    const roleOf = new Map(data.roles.map((role) => [role.id, role]));
    const rows = data.employees.filter((person) => !wanted || [person.name, ...person.role_ids.map((id) => roleOf.get(id)?.name ?? "")].some((text) => fold(text).includes(wanted)));
    count.textContent = wanted ? `${rows.length} de ${plural(data.employees.length, "persona", "personas")}` : plural(data.employees.length, "persona", "personas");
    if (rows.length === 0) return replace(body, emptyState({ title: "Nadie coincide con la búsqueda", actions: [button("Borrar búsqueda", { onClick: () => { search.value = query = ""; drawList(); search.focus(); } })] }));

    replace(body, h("table", { class: "list-table team-table" },
      h("caption", { class: "sr-only" }, "Personas del equipo"),
      h("thead", null, h("tr", null, ["Nombre", "Puestos", "Contrato", "Valor hora", "Días bloqueados"].map((text) => h("th", { scope: "col" }, text)), h("th", { scope: "col" }, h("span", { class: "sr-only" }, "Acciones")))),
      h("tbody", null, rows.map((person) => personRow(person, roleOf)))));
    if (key) document.querySelector(`main [data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  function personRow(person, roleOf) {
    const upcoming = rangesOf(data.locks.filter((lock) => lock.employee_id === person.id && lock.locked_date >= today()));
    const locksLabel = upcoming.length > 0 ? `${lockText(upcoming[0].reason)}, ${upcoming[0].from === upcoming[0].to ? shortDate(upcoming[0].from) : `${shortDate(upcoming[0].from)} al ${shortDate(upcoming[0].to)}`}` : "Ninguno próximo";
    return h("tr", null,
      h("th", { scope: "row" }, h("button", { type: "button", class: "row-link", data: { focusKey: `p-${person.id}` }, on: { click: () => openEmployeeDialog({ data, branchId, reload, person }) } }, person.name)),
      h("td", { "data-label": "Puestos" }, person.role_ids.length > 0
        ? h("ul", { class: "tags" }, person.role_ids.map((id) => roleOf.get(id)).filter(Boolean).map((role) => { const style = data.styles.get(role.area_id) ?? NO_AREA; return h("li", { class: "tag" }, areaCode(style), role.name, style.area && h("span", { class: "sr-only" }, `, ${style.area.name}`)); }))
        : h("span", { class: "text-warn" }, "Sin puesto: no recibe turnos")),
      h("td", { "data-label": "Contrato", class: "nowrap" }, plural(person.monthly_hours, "h por mes", "h por mes"), h("span", { class: "cell-sub" }, `${hours(weeklyHours(person.monthly_hours))} por semana`)),
      h("td", { "data-label": "Valor hora", class: "nowrap" }, typeof person.hourly_wage === "number" ? money(person.hourly_wage) : h("span", { class: "muted" }, "Sin cargar")),
      h("td", { "data-label": "Días bloqueados" }, h("button", { type: "button", class: "row-link is-soft", data: { focusKey: `l-${person.id}` }, "aria-label": `Días bloqueados de ${person.name}: ${locksLabel}`, on: { click: () => openLocksDialog({ person, branchId, reload }) } }, locksLabel), upcoming.length > 1 && h("span", { class: "cell-sub" }, `y ${plural(upcoming.length - 1, "período más", "períodos más")}`)),
      h("td", { class: "row-actions" }, iconButton(`Editar a ${person.name}`, "edit", () => openEmployeeDialog({ data, branchId, reload, person })), iconButton(`Eliminar a ${person.name}`, "trash", () => remove(person))));
  }

  async function remove(person) {
    const done = await confirmDialog({
      title: `¿Eliminar a ${person.name}?`, points: ["Se borran todos sus turnos, los pasados y los futuros.", "Se borran sus días bloqueados.", "No se puede deshacer."],
      confirmLabel: "Eliminar", busyLabel: "Eliminando…", danger: true,
      action: () => del(`/employee/${person.id}`).catch((error) => { if (error.status !== 404) throw error; }),
    });
    if (done) { toast(`${person.name} ya no está en el equipo.`); reload(); }
  }

  reload(false);
  return { onParams() {} };
}
