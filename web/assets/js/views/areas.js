// Áreas (los departamentos del local): con cuánta gente, a qué hora, con qué puestos y cómo viene la semana.
import { buildModel, fetchWeeks } from "../data.js";
import { mondayOf, today } from "../dates.js";
import { h, replace } from "../dom.js";
import { hours, percent } from "../format.js";
import { t, tn } from "../i18n.js";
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
  if (model.isEmpty) return { kind: "plain", text: t("Semana sin turnos"), icon: "calendar" };
  if (required === 0) return { kind: "plain", text: t("Sin mínimo") };
  return missing > 0 ? { kind: "bad", text: t("Faltan {hours}", { hours: hours(missing) }), icon: "alert", share: 1 - missing / required } : { kind: "good", text: t("Semana cubierta"), icon: "check", share: 1 };
}

export function mount(main, { signal }) {
  const branchId = store.branchId;
  if (!branchId) { replace(main, withoutBranch(t("Áreas"))); return null; }
  const body = h("div");
  const load = createLoader(body, { signal, rows: 5 });
  const reload = (quiet = true) => load((abort) => fetchWeeks(branchId, mondayOf(today()), 1, abort), draw, { quiet });
  const open = (area, roles = []) => openAreaDialog(area, { branchId, reload, management: Boolean(area) && isManagement(area, roles) });
  const add = button(t("Agregar área"), { kind: "primary", iconName: "plus", "data-focus-key": "add", onClick: () => open(null) });
  replace(main, pageHead(t("Áreas"), { lead: t("El mínimo de personas se cuida por área, no por puesto. Si algo siempre tiene que estar cubierto, como la plancha, dale su propia área."), actions: [linkButton(t("Cuánta gente hace falta"), "#/planificador/demanda"), add] }), body);

  function draw(data) {
    if (data.areas.length === 0) return replace(body, emptyState({ title: t("Todavía no hay áreas"), text: t("Un área es un sector con su propia gente: Cocina, Salón, Barra. Creá la primera y después cargale los puestos."), actions: [button(t("Agregar área"), { kind: "primary", onClick: () => open(null) })] }));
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
    const more = iconButton(t("Acciones de {name}", { name: area.name }), "more", () => openMenu(more, [
      { label: t("Editar área"), icon: "edit", run: () => open(area, data.roles) },
      { label: t("Horas pico"), hint: isManagement(area, data.roles) ? t("En qué horas hace falta management") : t("Más gente en ciertos horarios"), icon: "clock", run: () => openPeaksDialog(area, { reload }) },
      { label: t("Agregar puesto"), icon: "plus", run: () => openRoleDialog(area, null, { roles: data.roles, reload }) },
      "-", { label: t("Eliminar área"), icon: "trash", danger: true, run: async () => { if (await removeArea(area)) reload(); } },
    ], { label: t("Acciones de {name}", { name: area.name }) }), { "aria-haspopup": "menu", "aria-expanded": "false" });
    return h("li", { class: ["dept", style.tone] },
      h("div", { class: "dept-head" }, areaBadge(style), h("h2", null, h("a", { href, data: { focusKey: `a-${area.id}` } }, area.name)), more),
      h("dl", { class: "facts" },
        h("div", null, h("dt", null, t("Equipo")), h("dd", null, people === 0 ? h("span", { class: "text-warn" }, t("Nadie asignado")) : tn(people, "{n} persona", "{n} personas"))),
        h("div", null, h("dt", null, t("A la vez")), h("dd", null, staffText(area))),
        h("div", null, h("dt", null, t("Horario")), h("dd", null, describeHours(area))),
        h("div", null, h("dt", null, t("Sucursal")), h("dd", null, currentBranch()?.address))),
      openingWarning(area, data.settings),
      h("div", null, h("h3", { class: "sr-only" }, t("Puestos")), roles.length === 0
        ? h("p", { class: "text-warn" }, t("Sin puestos nadie puede trabajar acá."))
        : h("ul", { class: "tags" }, roles.map((role) => h("li", { class: "status" }, role.name, role.is_management && role.name !== "Management" && h("span", { class: "muted" }, t("Management")))))),
      h("div", { class: "dept-foot" }, status(state.kind, state.share !== undefined && state.share < 1 ? t("{text} ({percent} cubierto)", { text: state.text, percent: percent(state.share) }) : state.text, state.icon), h("a", { href, "aria-label": t("Ver área: {name}", { name: area.name }) }, t("Ver área"))));
  }

  reload(false);
  return null;
}
