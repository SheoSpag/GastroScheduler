// Áreas y puestos: dónde se trabaja, a qué hora, con cuánta gente y qué puestos hay en cada una.
import { del, get, listAll, patch, post } from "../api.js";
import { styleAreas } from "../area-style.js";
import { DAYS, clock } from "../dates.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { list, plural } from "../format.js";
import { changesOf, choiceField, createForm, integerError, nameError, textField } from "../forms.js";
import { openIntervals, span } from "../hours.js";
import { isOwner, store } from "../store.js";
import { areaCode, button, createLoader, emptyState, iconButton, linkButton, pageHead, toast } from "../ui.js";

const short = (time) => time.slice(0, 5);

export function mount(main, { signal }) {
  const branchId = store.branchId;
  if (!branchId) {
    replace(main, pageHead("Áreas y puestos"), emptyState({ title: "Primero hace falta una sucursal", text: "Las áreas son de cada sucursal.", actions: isOwner() ? [linkButton("Crear sucursal", "#/sucursal", "primary")] : [] }));
    return null;
  }

  const body = h("div");
  const load = createLoader(body, { signal, rows: 5 });
  const add = button("Agregar área", { kind: "primary", iconName: "plus", "data-focus-key": "add", onClick: () => openAreaDialog(null) });
  replace(main, pageHead("Áreas y puestos", { lead: "El mínimo de personas se cuida por área, no por puesto. Si algo siempre tiene que estar cubierto, como la plancha, dale su propia área.", actions: [add] }), body);

  const reload = (quiet = true) => load(async (abort) => {
    const base = `/branch/${branchId}`;
    const [areas, roles, employees, settings] = await Promise.all([listAll(`${base}/areas`, { signal: abort }), listAll(`${base}/roles`, { signal: abort }), listAll(`${base}/employees`, { signal: abort }), get(`${base}/settings/`, { signal: abort })]);
    return { areas, roles, employees, settings: settings ?? [] };
  }, draw, { quiet });

  function draw(data) {
    if (data.areas.length === 0) {
      replace(body, emptyState({ title: "Todavía no hay áreas", text: "Un área es un sector con su propia gente: Cocina, Salón, Barra. Creá la primera y después cargale los puestos.", actions: [button("Agregar área", { kind: "primary", onClick: () => openAreaDialog(null) })] }));
      return;
    }
    const key = document.activeElement?.dataset?.focusKey;
    const styles = styleAreas(data.areas);
    replace(body, h("ul", { class: "area-list" }, data.areas.map((area) => areaBlock(area, styles.get(area.id), data))));
    if (key) document.querySelector(`main [data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  function areaBlock(area, style, data) {
    const roles = data.roles.filter((role) => role.area_id === area.id);
    return h("li", { class: ["area-block", style.tone] },
      h("div", { class: "area-main" },
        h("div", { class: "area-title" }, areaCode(style), h("h2", null, area.name),
          h("div", { class: "row-actions" }, iconButton(`Editar ${area.name}`, "edit", () => openAreaDialog(area), { "data-focus-key": `a-${area.id}` }), iconButton(`Eliminar ${area.name}`, "trash", () => removeArea(area)))),
        h("dl", { class: "facts" },
          h("div", null, h("dt", null, "Personas a la vez"), h("dd", null, area.minimum_staff === area.maximum_staff ? plural(area.minimum_staff, "persona", "personas") : `De ${area.minimum_staff} a ${area.maximum_staff}`)),
          h("div", null, h("dt", null, "Horario"), h("dd", null, describeHours(area), openingWarning(area, data.settings))))),
      h("div", { class: "area-roles" }, h("h3", null, "Puestos"),
        roles.length === 0 ? h("p", { class: "text-warn" }, "Sin puestos nadie puede trabajar acá.") : h("ul", { class: "plain-list" }, roles.map((role) => {
          const people = data.employees.filter((person) => person.role_ids.includes(role.id)).length;
          return h("li", { class: "line" }, h("span", { class: "grow" }, role.name, h("span", { class: "cell-sub" }, people === 0 ? "Nadie lo tiene asignado" : plural(people, "persona", "personas"))),
            iconButton(`Cambiar el nombre de ${role.name}`, "edit", () => openRoleDialog(area, role), { "data-focus-key": `r-${role.id}` }), iconButton(`Eliminar ${role.name}`, "trash", () => removeRole(role, people)));
        })),
        button("Agregar puesto", { iconName: "plus", "data-focus-key": `add-role-${area.id}`, "aria-label": `Agregar puesto en ${area.name}`, onClick: () => openRoleDialog(area, null) })));
  }

  function describeHours(area) {
    const own = span(area.opening_time, area.closing_time);
    if (!own) return "Sin horario propio: sigue el de la sucursal";
    return `${short(area.opening_time)} a ${short(area.closing_time)}${own[1] > 1440 ? " del día siguiente" : ""}`;
  }

  /** What the generator will really use: catches areas that never open or are open around the clock. */
  function openingWarning(area, settings) {
    const openings = openIntervals(area, settings, [0, 1, 2, 3, 4, 5, 6]);
    if (openings.length === 0) return h("p", { class: "text-bad" }, "No abre nunca: no coincide con el horario de la sucursal.");
    const allDay = openings.filter((item) => item.end - item.start >= 1440);
    if (allDay.length > 0) return h("p", { class: "text-warn" }, allDay.length === 7 ? "Abre las 24 horas todos los días, porque la sucursal no tiene horario cargado. " : `Abre las 24 horas: ${list(allDay.map((item) => DAYS[item.day]))}. `, h("a", { href: "#/sucursal" }, "Cargar horarios"));
    return croppedNote(span(area.opening_time, area.closing_time), openings);
  }

  /** Only the days on which the branch opens less than the area, grouped by what is left. */
  function croppedNote(own, openings) {
    if (!own) return null;
    const byRange = new Map();
    let late = false;
    let early = false;
    for (const day of new Set(openings.map((item) => item.day))) {
      const parts = openings.filter((item) => item.day === day).map((item) => [item.start - day * 1440, item.end - day * 1440]);
      if (parts.length === 1 && parts[0][0] === own[0] && parts[0][1] === own[1]) continue;
      late ||= parts[0][0] > own[0];
      early ||= parts.at(-1)[1] < own[1];
      const text = parts.map(([start, end]) => `${clock(start)} a ${clock(end)}`).join(" y ");
      byRange.set(text, [...(byRange.get(text) ?? []), DAYS[day]]);
    }
    if (byRange.size === 0) return null;
    const reason = late && early ? "La sucursal abre menos horas" : late ? "La sucursal abre más tarde" : early ? "La sucursal cierra antes" : "La sucursal hace un corte";
    return h("p", { class: "muted" }, `${reason}: ${[...byRange].map(([text, days]) => `${list(days)}, ${text}`).join("; ")}.`);
  }

  function openAreaDialog(area) {
    const own = area && span(area.opening_time, area.closing_time);
    const name = textField({ name: "name", label: "Nombre", value: area?.name ?? "", maxlength: 120, placeholder: "Cocina", "data-autofocus": true });
    const min = textField({ name: "minimum_staff", label: "Mínimo", value: area?.minimum_staff ?? 1, inputmode: "numeric", maxlength: 4 });
    const max = textField({ name: "maximum_staff", label: "Máximo", value: area?.maximum_staff ?? 3, inputmode: "numeric", maxlength: 4 });
    const mode = choiceField({ name: "mode", legend: "Horario", value: own ? "own" : "branch", options: [{ value: "branch", label: "Sin horario propio: sigue el de la sucursal" }, { value: "own", label: "Con horario propio" }] });
    const opening = textField({ name: "opening_time", label: "Apertura", type: "time", value: own ? short(area.opening_time) : "" });
    const closing = textField({ name: "closing_time", label: "Cierre", type: "time", value: own ? short(area.closing_time) : "" });
    const times = h("div", null, h("div", { class: "field-row" }, opening.el, closing.el));
    const info = h("p", { class: "field-hint", "aria-live": "polite" });
    const drawHours = () => {
      times.hidden = mode.value !== "own";
      const [a, b] = [opening.value, closing.value];
      info.textContent = mode.value !== "own" ? "Abre y cierra con la sucursal, también si cambiás ese horario." : !a || !b ? "Si cierra más temprano de lo que abre, se entiende que cierra al día siguiente." : a === b ? "Apertura y cierre iguales es lo mismo que no tener horario propio: sigue el de la sucursal." : b < a ? `Cierra a las ${b} del día siguiente.` : "Los días en que la sucursal abre menos, vale el horario de la sucursal.";
    };
    mode.el.addEventListener("change", drawHours);
    opening.input.addEventListener("input", drawHours);
    closing.input.addEventListener("input", drawHours);

    const form = createForm({
      draftKey: `area-${area?.id ?? `new-${branchId}`}`, foot: "dialog-foot", onStale: reload,
      fields: [name, min, max, mode, opening, closing], submitLabel: area ? "Guardar" : "Agregar área",
      layout: [name.el, h("fieldset", { class: "field choices" }, h("legend", null, "Personas a la vez"), h("p", { class: "field-hint" }, "A toda hora en que el área esté abierta."), h("div", { class: "field-row" }, min.el, max.el)), mode.el, times, info],
      validate(values) {
        const minimum = integerError(values.minimum_staff, 0, 1000);
        const maximum = integerError(values.maximum_staff, 1, 1000);
        return {
          name: nameError(values.name), minimum_staff: minimum,
          maximum_staff: maximum ?? (!minimum && Number(values.minimum_staff) > Number(values.maximum_staff) ? "No puede ser menor que el mínimo." : null),
          opening_time: values.mode === "own" && !values.opening_time ? "Escribí la hora de apertura." : null,
          closing_time: values.mode === "own" && !values.closing_time ? "Escribí la hora de cierre." : null,
        };
      },
      async onSubmit(values) {
        const next = {
          name: values.name.trim(), minimum_staff: Number(values.minimum_staff), maximum_staff: Number(values.maximum_staff),
          opening_time: values.mode === "own" ? `${values.opening_time}:00` : "00:00:00", closing_time: values.mode === "own" ? `${values.closing_time}:00` : "00:00:00",
        };
        if (area) {
          const changes = changesOf(area, next);
          if (Object.keys(changes).length > 0) await patch(`/area/${area.id}`, changes);
        } else await post("/area/", { ...next, branch_id: branchId });
        dialog.close({ force: true });
        toast(area ? `${next.name} guardada.` : `${next.name} agregada. Ahora cargale los puestos.`);
        reload();
      },
    });
    drawHours();
    const dialog = openDialog({ title: area ? `Editar ${area.name}` : "Agregar área", body: form.el, isDirty: form.isDirty, isBusy: () => form.busy });
  }

  function openRoleDialog(area, role) {
    const name = textField({ name: "name", label: "Nombre del puesto", value: role?.name ?? "", maxlength: 120, placeholder: "Cocinero", "data-autofocus": true });
    const form = createForm({
      draftKey: `role-${role?.id ?? `new-${area.id}`}`, onStale: reload, fields: [name], submitLabel: role ? "Guardar" : "Agregar puesto", foot: "dialog-foot",
      validate: (values) => ({ name: nameError(values.name) }),
      async onSubmit(values) {
        const text = values.name.trim();
        if (role) await patch(`/role/${role.id}`, { name: text });
        else await post("/role/", { name: text, area_id: area.id });
        dialog.close({ force: true });
        toast(role ? `${text} guardado.` : `${text} agregado en ${area.name}. Asignalo a la gente en Equipo.`);
        reload();
      },
    });
    const dialog = openDialog({ title: role ? "Cambiar el nombre del puesto" : `Agregar puesto en ${area.name}`, size: "s", body: form.el, isDirty: form.isDirty, isBusy: () => form.busy });
  }

  async function removeArea(area) {
    const done = await confirmDialog({
      title: `¿Eliminar ${area.name}?`, points: ["Se borran sus puestos y la gente del equipo los pierde.", "Se borran todos los turnos de esta área, los pasados y los futuros.", "No se puede deshacer."],
      confirmLabel: "Eliminar área", busyLabel: "Eliminando…", danger: true, action: () => del(`/area/${area.id}`).catch((error) => { if (error.status !== 404) throw error; }),
    });
    if (done) { toast(`${area.name} eliminada.`); reload(); }
  }

  async function removeRole(role, people) {
    const done = await confirmDialog({
      title: `¿Eliminar el puesto ${role.name}?`, points: ["Se borran todos los turnos con este puesto, los pasados y los futuros.", people > 0 && `${plural(people, "persona lo pierde", "personas lo pierden")}.`, "No se puede deshacer."].filter(Boolean),
      confirmLabel: "Eliminar puesto", busyLabel: "Eliminando…", danger: true, action: () => del(`/role/${role.id}`).catch((error) => { if (error.status !== 404) throw error; }),
    });
    if (done) { toast(`${role.name} eliminado.`); reload(); }
  }

  reload(false);
  return { onParams() {} };
}
