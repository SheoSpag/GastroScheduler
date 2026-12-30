// Un área por dentro: sus puestos, su gente, y la cobertura de la semana día por día.
import { buildModel, fetchWeeks, metricsOf } from "../data.js";
import { DAYS_SHORT, dayNumber, mondayOf, today, weekLabelLong } from "../dates.js";
import { h, replace } from "../dom.js";
import { byName, hours, moneyWhole, percent, plural } from "../format.js";
import { weeklyHours } from "../hours.js";
import { icon } from "../icons.js";
import { link, navigate } from "../router.js";
import { currentBranch, store } from "../store.js";
import { areaBadge, avatar, button, cardHead, createLoader, emptyState, iconButton, linkButton, pageHead, weekPicker } from "../ui.js";
import { describeHours, isManagement, openAreaDialog, openAssignDialog, openPeaksDialog, openRoleDialog, peakList, openingWarning, removeArea, removeRole, staffText, unassignRole } from "./area-dialogs.js";
import { withoutBranch } from "./common.js";
import { openCoverageDialog } from "./shift-dialog.js";
import { coverageText, dateOf } from "./week-parts.js";

const back = { label: "Áreas", href: "#/areas" };

export function mount(main, { params, signal }) {
  const branchId = store.branchId;
  if (!branchId) { replace(main, withoutBranch("Áreas")); return null; }
  const id = Number(params.id);
  let monday = store.week?.monday ?? mondayOf(today());
  const load = createLoader(main, { signal, rows: 7 });
  const reload = (quiet = true) => load((abort) => fetchWeeks(branchId, monday, 1, abort), draw, { quiet });

  function draw(data) {
    const area = data.areas.find((item) => item.id === id);
    if (!area) return replace(main, pageHead("Área", { back }), emptyState({ title: "Esa área no está en esta sucursal", text: "Puede que la hayan eliminado o que sea de otra sucursal.", actions: [linkButton("Ver las áreas", "#/areas", "primary")] }));
    document.title = `${area.name} | GastroScheduler`;
    const model = buildModel(monday, data, { areaId: id });
    const style = model.styleOf(id);
    const roles = data.roles.filter((role) => role.area_id === id);
    const people = [...data.employees].sort(byName).filter((person) => person.role_ids.some((roleId) => roles.some((role) => role.id === roleId)));
    const totals = metricsOf(model);
    const assign = (roleId) => openAssignDialog(area, { roles: data.roles, employees: data.employees, reload, roleId });

    replace(main,
      h("a", { class: "crumb", href: back.href }, icon("left", 16), "Áreas"),
      h("header", { class: ["profile-head", style.tone] }, areaBadge(style),
        h("div", null, h("h1", { tabIndex: -1 }, area.name), h("p", { class: "muted" }, `${staffText(area)}. ${currentBranch()?.address}`)),
        h("div", { class: "actions" }, h("a", { class: "btn btn-plain", href: link("/semana", { semana: monday, area: id }) }, "Ver sus turnos"), button("Editar área", { iconName: "edit", "data-focus-key": "edit", onClick: () => openAreaDialog(area, { branchId, reload, management: isManagement(area, data.roles) }) }),
          iconButton(`Eliminar ${area.name}`, "trash", async () => { if (await removeArea(area)) navigate("/areas"); }))),
      h("div", { class: "split" },
        h("div", { class: "split-col" },
          h("section", { class: "card" }, cardHead("Cobertura de la semana", weekPicker(monday, (next) => { monday = next; store.week = { monday, day: 0 }; reload(); })),
            h("p", { class: "sr-only" }, `Semana del ${weekLabelLong(monday)}`),
            h("div", { class: "day-cover-row" }, DAYS_SHORT.map((name, day) => {
              const cell = model.coverage.get(id)[day];
              const short = cell.missing > 0;
              return h("div", { class: [!model.isEmpty && short && "is-short", !model.isEmpty && cell.open && !short && cell.required > 0 && "is-full"] }, h("span", null, `${name} ${dayNumber(dateOf(model, day))}`),
                h("strong", null, !cell.open ? "No abre" : model.isEmpty ? "Sin turnos" : short ? `Faltan ${hours(cell.missing)}` : cell.over ? "Sobra gente" : "Cubierto"),
                cell.open && h("button", { type: "button", class: "row-link small", "aria-label": `${name}: ${coverageText(area, cell)}. Ver detalle`, data: { focusKey: `v-${day}` }, on: { click: () => openCoverageDialog({ model: buildModel(monday, data), branchId, reload }, area, day) } }, "Detalle"));
            })),
            model.isEmpty ? h("p", { class: "muted" }, "La semana todavía no tiene turnos en esta sucursal o en esta área.")
              : h("p", null, h("strong", null, hours(totals.hours)), " cargadas", totals.coverage !== null && [", ", h("strong", null, percent(totals.coverage)), " del mínimo cubierto"], totals.cost > 0 && [", ", h("strong", null, moneyWhole(totals.cost)), " en sueldos"], ".")),
          h("section", { class: "card" }, cardHead(`Equipo (${people.length})`, roles.length > 0 && button("Sumar a alguien", { iconName: "plus", "data-focus-key": "assign", onClick: () => assign() })),
            people.length === 0 ? h("p", { class: "muted" }, roles.length === 0 ? "Primero creá un puesto y después asignáselo a la gente." : "Nadie tiene un puesto de esta área todavía.")
              : h("ul", { class: "plain-list" }, people.map((person) => h("li", { class: "line is-loose" }, avatar(person.name, style.tone, "s"),
                h("div", { class: "grow" }, h("a", { class: "row-link", href: link("/equipo/persona", { id: person.id }) }, h("strong", null, person.name)), h("span", { class: "cell-sub" }, `${hours(model.assigned.get(person.id) ?? 0)} de ${hours(weeklyHours(person.monthly_hours))} en la semana`)),
                h("ul", { class: "tags" }, roles.filter((role) => person.role_ids.includes(role.id)).map((role) => h("li", { class: "status" }, role.name, h("button", { type: "button", class: "tag-x", "aria-label": `Quitarle ${role.name} a ${person.name}`, title: `Quitarle ${role.name}`, on: { click: async () => { if (await unassignRole(person, role)) reload(); } } }, "×"))))))))),
        h("div", { class: "split-col" },
          h("section", { class: "card" }, cardHead("Puestos", button("Agregar", { kind: "quiet", iconName: "plus", "aria-label": `Agregar puesto en ${area.name}`, "data-focus-key": "add-role", onClick: () => openRoleDialog(area, null, { roles: data.roles, reload }) })),
            roles.length === 0 ? h("p", { class: "text-warn" }, "Sin puestos nadie puede trabajar acá.") : h("ul", { class: "plain-list" }, roles.map((role) => {
              const count = data.employees.filter((person) => person.role_ids.includes(role.id)).length;
              return h("li", { class: "line" }, h("span", { class: "grow" }, role.name, role.is_management && h("span", { class: "status" }, "Management"), h("span", { class: "cell-sub" }, count === 0 ? "Nadie lo tiene asignado" : plural(count, "persona", "personas"))),
                iconButton(`Editar ${role.name}`, "edit", () => openRoleDialog(area, role, { roles: data.roles, reload }), { "data-focus-key": `r-${role.id}` }), iconButton(`Eliminar ${role.name}`, "trash", async () => { if (await removeRole(role, count)) reload(); }));
            }))),
          h("section", { class: "card" }, cardHead("Horas pico", button(area.peaks.length > 0 ? "Editar" : "Agregar", { kind: "quiet", iconName: area.peaks.length > 0 ? "edit" : "plus", "aria-label": "Cambiar las horas pico", "data-focus-key": "peaks", onClick: () => openPeaksDialog(area, { reload }) })),
            area.peaks.length > 0 ? peakList(area) : h("p", { class: "muted" }, isManagement(area, data.roles) ? "Si solo hace falta management a ciertas horas, dejá el mínimo del área en 0 y cargá esas horas acá." : "Si el viernes a la noche hace falta más gente que un martes a la tarde, cargalo acá.")),
          h("section", { class: "card" }, h("h2", null, "Cuándo abre"), h("div", { class: "stack" }, h("p", null, describeHours(area)), openingWarning(area, data.settings), h("p", null, h("a", { href: link("/ajustes", { seccion: "horarios" }) }, "Ver los horarios de la sucursal")))))));
  }

  reload(false);
  return null;
}
