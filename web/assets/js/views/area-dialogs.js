// Dialogs and texts of the areas and their roles, for the list and for the page of one area.
import { del, patch, post } from "../api.js";
import { DAYS, clock } from "../dates.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h } from "../dom.js";
import { changesOf, choiceField, createForm, integerError, nameError, selectField, textField } from "../forms.js";
import { byName, list, plural } from "../format.js";
import { openIntervals, span } from "../hours.js";
import { toast } from "../ui.js";

const short = (time) => time.slice(0, 5);

export function describeHours(area) {
  const own = span(area.opening_time, area.closing_time);
  if (!own) return "Sin horario propio: sigue el de la sucursal";
  return `${short(area.opening_time)} a ${short(area.closing_time)}${own[1] > 1440 ? " del día siguiente" : ""}`;
}

/** What the generator will really use: catches areas that never open or are open around the clock. */
export function openingWarning(area, settings) {
  const openings = openIntervals(area, settings, [0, 1, 2, 3, 4, 5, 6]);
  if (openings.length === 0) return h("p", { class: "text-bad" }, "No abre nunca: no coincide con el horario de la sucursal.");
  const allDay = openings.filter((item) => item.end - item.start >= 1440);
  if (allDay.length > 0) return h("p", { class: "text-warn" }, allDay.length === 7 ? "Abre las 24 horas todos los días, porque la sucursal no tiene horario cargado. " : `Abre las 24 horas: ${list(allDay.map((item) => DAYS[item.day]))}. `, h("a", { href: "#/ajustes?seccion=horarios" }, "Cargar horarios"));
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

export function openAreaDialog(area, { branchId, reload }) {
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

export function openRoleDialog(area, role, { reload }) {
  const name = textField({ name: "name", label: "Nombre del puesto", value: role?.name ?? "", maxlength: 120, placeholder: "Cocinero", "data-autofocus": true });
  const form = createForm({
    draftKey: `role-${role?.id ?? `new-${area.id}`}`, onStale: reload, fields: [name], submitLabel: role ? "Guardar" : "Agregar puesto", foot: "dialog-foot",
    validate: (values) => ({ name: nameError(values.name) }),
    async onSubmit(values) {
      const text = values.name.trim();
      if (role) await patch(`/role/${role.id}`, { name: text });
      else await post("/role/", { name: text, area_id: area.id });
      dialog.close({ force: true });
      toast(role ? `${text} guardado.` : `${text} agregado en ${area.name}. Ahora asignáselo a la gente.`);
      reload();
    },
  });
  const dialog = openDialog({ title: role ? "Cambiar el nombre del puesto" : `Agregar puesto en ${area.name}`, size: "s", body: form.el, isDirty: form.isDirty, isBusy: () => form.busy });
}

export async function removeArea(area) {
  const done = await confirmDialog({
    title: `¿Eliminar ${area.name}?`, points: ["Se borran sus puestos y la gente del equipo los pierde.", "Se borran todos los turnos de esta área, los pasados y los futuros.", "No se puede deshacer."],
    confirmLabel: "Eliminar área", busyLabel: "Eliminando…", danger: true, action: () => del(`/area/${area.id}`).catch((error) => { if (error.status !== 404) throw error; }),
  });
  if (done) toast(`${area.name} eliminada.`);
  return done;
}

export async function removeRole(role, people) {
  const done = await confirmDialog({
    title: `¿Eliminar el puesto ${role.name}?`, points: ["Se borran todos los turnos con este puesto, los pasados y los futuros.", people > 0 && `${plural(people, "persona lo pierde", "personas lo pierden")}.`, "No se puede deshacer."].filter(Boolean),
    confirmLabel: "Eliminar puesto", busyLabel: "Eliminando…", danger: true, action: () => del(`/role/${role.id}`).catch((error) => { if (error.status !== 404) throw error; }),
  });
  if (done) toast(`${role.name} eliminado.`);
  return done;
}

export const staffText = (area) => (area.minimum_staff === area.maximum_staff ? plural(area.minimum_staff, "persona", "personas") : `De ${area.minimum_staff} a ${area.maximum_staff} personas`);

/** Gives somebody who already works in the branch a role of this area. */
export function openAssignDialog(area, { roles, employees, reload, roleId }) {
  const own = roles.filter((role) => role.area_id === area.id);
  const free = (id) => [...employees].sort(byName).filter((person) => !person.role_ids.includes(Number(id)));
  const optionsFor = (id) => [{ value: "", label: free(id).length > 0 ? "Elegí una persona" : "Todos ya lo tienen" }, ...free(id).map((person) => ({ value: person.id, label: person.name }))];
  const role = selectField({ name: "role", label: "Puesto", options: own.map((item) => ({ value: item.id, label: item.name })), value: roleId ?? own[0].id });
  const person = selectField({ name: "person", label: "Persona", options: optionsFor(role.value), value: "" });
  role.input.addEventListener("change", () => { person.setOptions(optionsFor(role.value), ""); person.setError(null); });
  const form = createForm({
    fields: [role, person], submitLabel: "Asignar", foot: "dialog-foot", onStale: reload,
    validate: (values) => ({ person: values.person ? null : "Elegí una persona." }),
    async onSubmit(values) {
      await post(`/employee/${values.person}/role/${values.role}`).catch((error) => { if (error.code !== "Employee already has that role") throw error; });
      dialog.close({ force: true });
      toast(`${employees.find((item) => item.id === Number(values.person)).name} ya puede trabajar de ${own.find((item) => item.id === Number(values.role)).name}.`);
      reload();
    },
  });
  const dialog = openDialog({ title: `Sumar a alguien a ${area.name}`, size: "s", body: form.el, isDirty: form.isDirty, isBusy: () => form.busy });
}

export async function unassignRole(person, role) {
  const done = await confirmDialog({
    title: `¿Quitarle el puesto a ${person.name}?`, message: `Deja de poder trabajar de ${role.name}. Si tiene turnos con ese puesto de hoy en adelante, primero hay que cambiarlos.`, confirmLabel: "Quitar puesto", busyLabel: "Quitando…", danger: true,
    action: () => del(`/employee/${person.id}/role/${role.id}`).catch((error) => { if (error.code !== "The employee does not have that role") throw error; }),
  });
  if (done) toast(`${person.name} ya no tiene el puesto ${role.name}.`);
  return done;
}
