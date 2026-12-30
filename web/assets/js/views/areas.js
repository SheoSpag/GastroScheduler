// Áreas (los departamentos del local): con cuánta gente, a qué hora, con qué puestos y cómo viene la semana.
import { buildModel, fetchWeeks } from "../data.js";
import { mondayOf, today } from "../dates.js";
import { h, replace } from "../dom.js";
import { hours, percent, plural } from "../format.js";
import { openMenu } from "../menu.js";
import { link } from "../router.js";
import { currentBranch, store } from "../store.js";
import { areaBadge, button, createLoader, emptyState, iconButton, linkButton, pageHead, status } from "../ui.js";
import { describeHours, isManagement, openAreaDialog, openPeaksDialog, openRoleDialog, openingWarning, removeArea, staffText } from "./area-dialogs.js";
import { withoutBranch } from "./common.js";

/** How well an area is covered in the week of the model: {kind, text, icon}. */
export function coverageState(model, area) {
  const cells = model.coverage.get(area.id);
  const required = cells.reduce((sum, cell) => sum + cell.required, 0);
  const missing = cells.reduce((sum, cell) => sum + cell.missing, 0);
  if (model.isEmpty) return { kind: "plain", text: "Semana sin turnos", icon: "calendar" };
  if (required === 0) return { kind: "plain", text: "Sin mínimo" };
  return missing > 0 ? { kind: "bad", text: `Faltan ${hours(missing)}`, icon: "alert", share: 1 - missing / required } : { kind: "good", text: "Semana cubierta", icon: "check", share: 1 };
}

export function mount(main, { signal }) {
  const branchId = store.branchId;
  if (!branchId) { replace(main, withoutBranch("Áreas")); return null; }
  const body = h("div");
  const load = createLoader(body, { signal, rows: 5 });
  const reload = (quiet = true) => load((abort) => fetchWeeks(branchId, mondayOf(today()), 1, abort), draw, { quiet });
  const open = (area, roles = []) => openAreaDialog(area, { branchId, reload, management: Boolean(area) && isManagement(area, roles) });
  const add = button("Agregar área", { kind: "primary", iconName: "plus", "data-focus-key": "add", onClick: () => open(null) });
  replace(main, pageHead("Áreas", { lead: "El mínimo de personas se cuida por área, no por puesto. Si algo siempre tiene que estar cubierto, como la plancha, dale su propia área.", actions: [linkButton("Cuánta gente hace falta", "#/planificador/demanda"), add] }), body);

  function draw(data) {
    if (data.areas.length === 0) return replace(body, emptyState({ title: "Todavía no hay áreas", text: "Un área es un sector con su propia gente: Cocina, Salón, Barra. Creá la primera y después cargale los puestos.", actions: [button("Agregar área", { kind: "primary", onClick: () => open(null) })] }));
    const key = document.activeElement?.dataset?.focusKey;
    const model = buildModel(mondayOf(today()), data);
    replace(body, h("ul", { class: "dept-list" }, data.areas.map((area) => card(area, model, data))));
    if (key) document.querySelector(`main [data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  function card(area, model, data) {
    const style = model.styleOf(area.id);
    const roles = data.roles.filter((role) => role.area_id === area.id);
    const people = data.employees.filter((person) => person.role_ids.some((id) => roles.some((role) => role.id === id))).length;
    const state = coverageState(model, area);
    const href = link("/areas/detalle", { id: area.id });
    const more = iconButton(`Acciones de ${area.name}`, "more", () => openMenu(more, [
      { label: "Editar área", icon: "edit", run: () => open(area, data.roles) },
      { label: "Horas pico", hint: isManagement(area, data.roles) ? "En qué horas hace falta management" : "Más gente en ciertos horarios", icon: "clock", run: () => openPeaksDialog(area, { reload }) },
      { label: "Agregar puesto", icon: "plus", run: () => openRoleDialog(area, null, { roles: data.roles, reload }) },
      "-", { label: "Eliminar área", icon: "trash", danger: true, run: async () => { if (await removeArea(area)) reload(); } },
    ], { label: `Acciones de ${area.name}` }), { "aria-haspopup": "menu", "aria-expanded": "false" });
    return h("li", { class: ["dept", style.tone] },
      h("div", { class: "dept-head" }, areaBadge(style), h("h2", null, h("a", { href, data: { focusKey: `a-${area.id}` } }, area.name)), more),
      h("dl", { class: "facts" },
        h("div", null, h("dt", null, "Equipo"), h("dd", null, people === 0 ? h("span", { class: "text-warn" }, "Nadie asignado") : plural(people, "persona", "personas"))),
        h("div", null, h("dt", null, "A la vez"), h("dd", null, staffText(area))),
        h("div", null, h("dt", null, "Horario"), h("dd", null, describeHours(area))),
        h("div", null, h("dt", null, "Sucursal"), h("dd", null, currentBranch()?.address))),
      openingWarning(area, data.settings),
      h("div", null, h("h3", { class: "sr-only" }, "Puestos"), roles.length === 0
        ? h("p", { class: "text-warn" }, "Sin puestos nadie puede trabajar acá.")
        : h("ul", { class: "tags" }, roles.map((role) => h("li", { class: "status" }, role.name, role.is_management && role.name !== "Management" && h("span", { class: "muted" }, "Management"))))),
      h("div", { class: "dept-foot" }, status(state.kind, state.share !== undefined && state.share < 1 ? `${state.text} (${percent(state.share)} cubierto)` : state.text, state.icon), h("a", { href, "aria-label": `Ver ${area.name}` }, "Ver área")));
  }

  reload(false);
  return null;
}
