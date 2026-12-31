// Dialogs and texts of the areas and their roles, for the list and for the page of one area.
import { del, patch, post, put } from "../api.js";
import { EMOJIS, emojiFor } from "../area-style.js";
import { DAYS, DAYS_SHORT, clock, timeToMinutes } from "../dates.js";
import { MAX_PEAKS } from "../demand.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace, uid } from "../dom.js";
import { changesOf, checkField, choiceField, createForm, integerError, nameError, selectField, textField } from "../forms.js";
import { byName, list, sentence } from "../format.js";
import { openIntervals, span } from "../hours.js";
import { t, tn } from "../i18n.js";
import { icon } from "../icons.js";
import { button, iconButton, toast } from "../ui.js";

const short = (time) => time.slice(0, 5);

export function describeHours(area) {
  const own = span(area.opening_time, area.closing_time);
  if (!own) return t("Sin horario propio: sigue el de la sucursal");
  return (own[1] > 1440 ? t("{short} a {short2} del día siguiente", { short: short(area.opening_time), short2: short(area.closing_time) }) : t("{short} a {short2}", { short: short(area.opening_time), short2: short(area.closing_time) }));
}

/** What the generator will really use: catches areas that never open or are open around the clock. */
export function openingWarning(area, settings) {
  const openings = openIntervals(area, settings, [0, 1, 2, 3, 4, 5, 6]);
  if (openings.length === 0) return h("p", { class: "text-bad" }, t("No abre nunca: no coincide con el horario de la sucursal."));
  const allDay = openings.filter((item) => item.end - item.start >= 1440);
  if (allDay.length > 0) return h("p", { class: "text-warn" }, allDay.length === 7 ? `${t("Abre las 24 horas todos los días, porque la sucursal no tiene horario cargado.")} ` : `${t("Abre las 24 horas: {all_day}.", { all_day: list(allDay.map((item) => DAYS[item.day])) })} `, h("a", { href: "#/ajustes?seccion=horarios" }, t("Cargar horarios")));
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
    const text = list(parts.map(([start, end]) => t("{clock} a {clock2}", { clock: clock(start), clock2: clock(end) })));
    byRange.set(text, [...(byRange.get(text) ?? []), DAYS[day]]);
  }
  if (byRange.size === 0) return null;
  const reason = late && early ? t("La sucursal abre menos horas") : late ? t("La sucursal abre más tarde") : early ? t("La sucursal cierra antes") : t("La sucursal hace un corte");
  return h("p", { class: "muted" }, `${reason}: ${[...byRange].map(([text, days]) => `${list(days)}, ${text}`).join("; ")}.`);
}

/** The emoji of an area: the one of its name, until another one is chosen. Its value is null while it is automatic. */
function emojiField(area, name) {
  const known = EMOJIS.some(([emoji]) => emoji === area?.emoji);
  const options = [["", t("Automático")], ...EMOJIS, ...(area?.emoji && !known ? [[area.emoji, t("El actual")]] : [])];
  const group = uid("emoji");
  const inputs = options.map(([emoji]) => h("input", { type: "radio", name: group, id: uid("e"), value: emoji, checked: emoji === (area?.emoji ?? ""), class: "sr-only" }));
  const preview = h("span", { class: "emoji-now", "aria-hidden": "true" });
  const own = h("span", { class: "emoji-own", "aria-hidden": "true" });
  const state = h("span", null);
  const chosen = () => inputs.find((input) => input.checked)?.value || null;
  function draw() {
    const automatic = emojiFor(name.value);
    own.textContent = automatic;
    preview.textContent = chosen() ?? automatic;
    state.textContent = chosen() ? t("Elegido a mano") : t("Sale del nombre");
  }
  const el = h("details", { class: "emoji-field" }, h("summary", null, preview, h("span", null, h("strong", null, t("Emoji")), h("span", { class: "cell-sub" }, state)), h("span", { class: "emoji-change" }, t("Cambiar"))),
    h("fieldset", { class: "emoji-options" }, h("legend", { class: "sr-only" }, t("Emoji del área")), options.map(([emoji, label], i) => h("label", { for: inputs[i].id, title: label, class: !emoji && "is-auto" }, inputs[i], emoji ? h("span", { "aria-hidden": "true" }, emoji) : own, h("span", { class: emoji && "sr-only" }, label)))));
  el.addEventListener("change", draw);
  name.input.addEventListener("input", draw);
  draw();
  return { name: "emoji", el, input: inputs[0], get value() { return chosen(); }, set value(next) { for (const input of inputs) input.checked = input.value === (next ?? ""); draw(); }, setError() {} };
}

/** `save(values)`: for whoever keeps it somewhere else, such as the guide, instead of sending it to the server. */
export function openAreaDialog(area, { branchId, reload, management = false, save }) {
  const own = area && span(area.opening_time, area.closing_time);
  const name = textField({ name: "name", label: t("Nombre"), value: area?.name ?? "", maxlength: 120, placeholder: t("Cocina"), "data-autofocus": true });
  const emoji = emojiField(area, name);
  const min = textField({ name: "minimum_staff", label: t("Mínimo"), value: area?.minimum_staff ?? 1, inputmode: "numeric", maxlength: 4 });
  const max = textField({ name: "maximum_staff", label: t("Máximo"), value: area?.maximum_staff ?? 3, inputmode: "numeric", maxlength: 4 });
  const mode = choiceField({ name: "mode", legend: t("Horario"), value: own ? "own" : "branch", options: [{ value: "branch", label: t("Sin horario propio: sigue el de la sucursal") }, { value: "own", label: t("Con horario propio") }] });
  const opening = textField({ name: "opening_time", label: t("Apertura"), type: "time", value: own ? short(area.opening_time) : "" });
  const closing = textField({ name: "closing_time", label: t("Cierre"), type: "time", value: own ? short(area.closing_time) : "" });
  const times = h("div", null, h("div", { class: "field-row" }, opening.el, closing.el));
  const info = h("p", { class: "field-hint", "aria-live": "polite" });
  const drawHours = () => {
    times.hidden = mode.value !== "own";
    const [a, b] = [opening.value, closing.value];
    info.textContent = mode.value !== "own" ? t("Abre y cierra con la sucursal, también si cambiás ese horario.") : !a || !b ? t("Si cierra más temprano de lo que abre, se entiende que cierra al día siguiente.") : a === b ? t("Apertura y cierre iguales es lo mismo que no tener horario propio: sigue el de la sucursal.") : b < a ? t("Cierra a las {b} del día siguiente.", { b }) : t("Los días en que la sucursal abre menos, vale el horario de la sucursal.");
  };
  mode.el.addEventListener("change", drawHours);
  opening.input.addEventListener("input", drawHours);
  closing.input.addEventListener("input", drawHours);

  const form = createForm({
    draftKey: save ? undefined : `area-${area?.id ?? `new-${branchId}`}`, foot: "dialog-foot", onStale: reload,
    fields: [name, emoji, min, max, mode, opening, closing], submitLabel: area ? t("Guardar") : t("Agregar área"),
    layout: [name.el, emoji.el, h("fieldset", { class: "field choices" }, h("legend", null, t("Personas a la vez")), h("p", { class: "field-hint" }, management ? t("Es management: si falta gente, la semana se genera igual y la revisión dice en qué horas falta. Para pedirlo solo a ciertas horas, dejá el mínimo en 0 y cargá esas horas en las horas pico.") : t("A toda hora en que el área esté abierta. Para pedir más gente en ciertos horarios, usá las horas pico del área.")), h("div", { class: "field-row" }, min.el, max.el)), mode.el, times, info],
    validate(values) {
      const minimum = integerError(values.minimum_staff, 0, 1000);
      const maximum = integerError(values.maximum_staff, 1, 1000);
      return {
        name: nameError(values.name), minimum_staff: minimum,
        maximum_staff: maximum ?? (!minimum && Number(values.minimum_staff) > Number(values.maximum_staff) ? t("No puede ser menor que el mínimo.") : null),
        opening_time: values.mode === "own" && !values.opening_time ? t("Escribí la hora de apertura.") : null,
        closing_time: values.mode === "own" && !values.closing_time ? t("Escribí la hora de cierre.") : null,
      };
    },
    async onSubmit(values) {
      const next = {
        name: values.name.trim(), emoji: values.emoji, minimum_staff: Number(values.minimum_staff), maximum_staff: Number(values.maximum_staff),
        opening_time: values.mode === "own" ? `${values.opening_time}:00` : "00:00:00", closing_time: values.mode === "own" ? `${values.closing_time}:00` : "00:00:00",
      };
      if (save) { dialog.close({ force: true }); return save(next); }
      if (area) {
        const changes = changesOf(area, next);
        if (Object.keys(changes).length > 0) await patch(`/area/${area.id}`, changes);
      } else await post("/area/", { ...next, branch_id: branchId });
      dialog.close({ force: true });
      toast(area ? t("{name} guardada.", { name: next.name }) : t("{name} agregada. Ahora cargale los puestos.", { name: next.name }));
      reload();
    },
  });
  drawHours();
  const dialog = openDialog({ title: area ? t("Editar {name}", { name: area.name }) : t("Agregar área"), body: form.el, isDirty: form.isDirty, isBusy: () => form.busy });
}

export const isManagement = (area, roles) => roles.some((role) => role.area_id === area.id && role.is_management);

/** `roles`: all of the branch. The minimum of management may give way and those of the others never do, so they cannot share an area. */
export function openRoleDialog(area, role, { roles, reload }) {
  const others = roles.filter((item) => item.area_id === area.id && item.id !== role?.id);
  const name = textField({ name: "name", label: t("Nombre del puesto"), value: role?.name ?? "", maxlength: 120, placeholder: t("Cocinero"), "data-autofocus": true });
  const management = checkField({ name: "is_management", label: t("Es un puesto de management"), hint: t("Dirige el turno. Se le pide un mínimo aparte, que puede quedar sin cubrir si falta gente. No tiene que ver con quién administra la app."), value: role?.is_management ?? isManagement(area, others) });
  const own = textField({ name: "own_area", label: t("Nombre del área nueva"), value: "", maxlength: 120 });
  const move = h("div", { class: "boxed stack" });
  let written = false;
  own.input.addEventListener("input", () => { written = true; });
  const moves = () => others.some((item) => item.is_management !== management.value);
  const draw = () => {
    move.hidden = !moves();
    if (!written) own.value = management.value ? t("Management") : name.value.trim();
    replace(move, h("p", null, (management.value ? (role ? t("Management necesita un área propia: en {name} hay otros puestos. Al guardar se crea con el mismo horario y 1 persona a la vez, y el puesto pasa ahí con su gente y sus turnos. Después podés cambiar cuánta gente y a qué hora.", { name: area.name }) : t("Management necesita un área propia: en {name} hay otros puestos. Al guardar se crea con el mismo horario y 1 persona a la vez. Después podés cambiar cuánta gente y a qué hora.", { name: area.name })) : (role ? t("Este puesto necesita un área propia: en {name} hay puestos de management. Al guardar se crea con el mismo horario y 1 persona a la vez, y el puesto pasa ahí con su gente y sus turnos. Después podés cambiar cuánta gente y a qué hora.", { name: area.name }) : t("Este puesto necesita un área propia: en {name} hay puestos de management. Al guardar se crea con el mismo horario y 1 persona a la vez. Después podés cambiar cuánta gente y a qué hora.", { name: area.name })))), own.el);
  };
  management.input.addEventListener("change", draw);
  name.input.addEventListener("input", draw);
  draw();
  const form = createForm({
    draftKey: `role-${role?.id ?? `new-${area.id}`}`, onStale: reload, fields: [name, management, own], submitLabel: role ? t("Guardar") : t("Agregar puesto"), foot: "dialog-foot",
    layout: [name.el, management.el, move],
    validate: (values) => ({ name: nameError(values.name), own_area: moves() ? nameError(values.own_area) : null }),
    async onSubmit(values) {
      const next = { name: values.name.trim(), is_management: values.is_management };
      const place = moves() ? { own_area: values.own_area.trim() } : {};
      if (role) await patch(`/role/${role.id}`, { ...next, ...place });
      else await post("/role/", { ...next, ...place, area_id: area.id });
      dialog.close({ force: true });
      toast(role ? (place.own_area ? t("{name} guardado en {own_area}.", { name: next.name, own_area: place.own_area }) : t("{name} guardado.", { name: next.name })) : t("{name} agregado en {own_area}. Ahora asignáselo a la gente.", { name: next.name, own_area: place.own_area ?? area.name }));
      reload();
    },
  });
  const dialog = openDialog({ title: role ? t("Editar {name}", { name: role.name }) : t("Agregar puesto en {name}", { name: area.name }), size: "s", body: form.el, isDirty: form.isDirty, isBusy: () => form.busy });
}

export async function removeArea(area) {
  const done = await confirmDialog({
    title: t("¿Eliminar {name}?", { name: area.name }), points: [t("Se borran sus puestos y la gente del equipo los pierde."), t("Se borran todos los turnos de esta área, los pasados y los futuros."), t("No se puede deshacer.")],
    confirmLabel: t("Eliminar área"), busyLabel: t("Eliminando…"), danger: true, action: () => del(`/area/${area.id}`).catch((error) => { if (error.status !== 404) throw error; }),
  });
  if (done) toast(t("{name} eliminada.", { name: area.name }));
  return done;
}

export async function removeRole(role, people) {
  const done = await confirmDialog({
    title: t("¿Eliminar el puesto {name}?", { name: role.name }), points: [t("Se borran todos los turnos con este puesto, los pasados y los futuros."), people > 0 && `${tn(people, "{n} persona lo pierde", "{n} personas lo pierden")}.`, t("No se puede deshacer.")].filter(Boolean),
    confirmLabel: t("Eliminar puesto"), busyLabel: t("Eliminando…"), danger: true, action: () => del(`/role/${role.id}`).catch((error) => { if (error.status !== 404) throw error; }),
  });
  if (done) toast(t("{name} eliminado.", { name: role.name }));
  return done;
}

/** "3 personas", "de 1 a 3 personas" */
export const staffRange = (area) => (area.minimum_staff === area.maximum_staff ? tn(area.minimum_staff, "{n} persona", "{n} personas") : t("de {minimum_staff} a {maximum_staff} personas", { minimum_staff: area.minimum_staff, maximum_staff: area.maximum_staff }));
export const staffText = (area) => `${sentence(staffRange(area))}${area.peaks.length > 0 ? t(", más las horas pico") : ""}`;

/** The same hours and people on several days read as one: [{days, start, end, staff}] */
function peakGroups(area) {
  const groups = new Map();
  for (const peak of [...area.peaks].sort((a, b) => a.week_day - b.week_day)) {
    const key = [peak.start_time, peak.end_time, peak.minimum_staff].join();
    const group = groups.get(key) ?? { days: [], start: short(peak.start_time), end: short(peak.end_time), staff: peak.minimum_staff };
    group.days.push(peak.week_day);
    groups.set(key, group);
  }
  return [...groups.values()];
}

const peakText = ({ days, start, end, staff }) => tn(staff, "{days} de {start} a {end}, {n} persona", "{days} de {start} a {end}, {n} personas", { days: list(days.map((day) => DAYS_SHORT[day])), start, end });
/** "vie y sáb de 20:00 a 23:00, 4 personas" */
export const peaksText = (area) => peakGroups(area).map(peakText).join("; ");
export const peakList = (area) => h("ul", { class: "plain-list" }, peakGroups(area).map((group) => h("li", { class: "line" }, h("span", { class: "grow" }, h("strong", null, sentence(list(group.days.map((day) => DAYS[day])))), h("span", { class: "cell-sub" }, (timeToMinutes(group.end) <= timeToMinutes(group.start) ? t("{start} a {end} del día siguiente", { start: group.start, end: group.end }) : t("{start} a {end}", { start: group.start, end: group.end })))), h("span", { class: "nowrap" }, t("Mínimo {staff}", { staff: group.staff })))));

/** The hours in which the area needs more people, or fewer, than its minimum. */
export function openPeaksDialog(area, { reload }) {
  const rows = [];
  const listing = h("ul", { class: "peak-rows" });
  const empty = h("p", { class: "muted" }, t("Todavía no hay franjas. El área pide el mismo mínimo a toda hora."));

  function addRow(group = { days: [], start: "", end: "", staff: Math.min(area.maximum_staff, area.minimum_staff + 1) }, focus = false) {
    const name = t("Franja {n}", { n: rows.length + 1 });
    const days = DAYS.map((day, i) => ({ i, input: h("input", { type: "checkbox", id: uid("pd"), checked: group.days.includes(i), "aria-label": day }) }));
    const start = h("input", { type: "time", step: 1800, value: group.start, "aria-label": t("Desde") });
    const end = h("input", { type: "time", step: 1800, value: group.end, "aria-label": t("Hasta") });
    const staff = h("input", { type: "text", inputmode: "numeric", maxlength: 4, value: group.staff, "aria-label": t("Mínimo de personas") });
    const error = h("p", { class: "field-error", hidden: true, role: "alert" });
    const row = {
      value: () => ({ days: days.filter((day) => day.input.checked).map((day) => day.i), start: start.value, end: end.value, staff: staff.value.trim() }),
      check() {
        const { days: chosen, start: a, end: b, staff: n } = row.value();
        const text = chosen.length === 0 ? t("Marcá al menos un día.") : !a || !b ? t("Escribí desde y hasta qué hora.") : a === b ? t("Tiene que terminar a otra hora de la que empieza.")
          : [a, b].some((time) => timeToMinutes(time) % 30 !== 0) ? t("Las franjas empiezan y terminan en punto o y media.") : integerError(n, 0, area.maximum_staff) && t("Escribí un número entre 0 y {maximum_staff}, el máximo del área.", { maximum_staff: area.maximum_staff });
        error.hidden = !text;
        replace(error, text && [icon("alert", 16), h("span", null, text)]);
        return text ? (chosen.length === 0 ? days[0].input : !a || !b || a === b ? start : staff) : null;
      },
      el: null,
    };
    row.el = h("li", { class: "peak-row", role: "group", "aria-label": name },
      h("div", { class: "day-chips" }, days.map((day) => h("label", { for: day.input.id }, day.input, h("span", { "aria-hidden": "true" }, DAYS_SHORT[day.i])))),
      h("div", { class: "peak-times" }, start, h("span", { "aria-hidden": "true" }, t("a")), end, h("label", { class: "peak-staff" }, t("Mínimo"), staff), iconButton(t("Quitar la franja"), "trash", () => { rows.splice(rows.indexOf(row), 1); row.el.remove(); draw(); add.focus(); })),
      error);
    rows.push(row);
    listing.append(row.el);
    draw();
    if (focus) days[0].input.focus();
  }
  const draw = () => { empty.hidden = rows.length > 0; };
  const add = button(t("Agregar franja"), { iconName: "plus", onClick: () => addRow(undefined, true) });

  const field = { name: "peaks", input: add, el: h("div", { class: "stack" }, empty, listing, h("div", null, add)), get value() { return rows.map((row) => row.value()); }, set value(next) { rows.length = 0; listing.replaceChildren(); for (const group of next) addRow(group); draw(); }, setError() {} };
  field.value = peakGroups(area);

  const form = createForm({
    fields: [field], draftKey: `peaks-${area.id}`, onStale: reload, foot: "dialog-foot", submitLabel: t("Guardar"),
    validate() {
      const wrong = rows.map((row) => row.check()).filter(Boolean);
      wrong[0]?.focus();
      if (wrong.length > 0) return { rows: t("Revisá las franjas marcadas.") };
      return rows.reduce((sum, row) => sum + row.value().days.length, 0) > MAX_PEAKS ? { rows: t("Son demasiadas franjas: puede haber hasta {max_peaks}, contando cada día.", { max_peaks: MAX_PEAKS }) } : {};
    },
    async onSubmit(values) {
      await put(`/area/${area.id}/peaks`, { peaks: values.peaks.flatMap(({ days, start, end, staff }) => days.map((day) => ({ week_day: day, start_time: `${start}:00`, end_time: `${end}:00`, minimum_staff: Number(staff) }))) });
      dialog.close({ force: true });
      toast(values.peaks.length > 0 ? t("Horas pico de {name} guardadas.", { name: area.name }) : t("{name} vuelve a pedir el mismo mínimo a toda hora.", { name: area.name }));
      reload();
    },
  });
  const dialog = openDialog({ title: t("Horas pico de {name}", { name: area.name }), isDirty: form.isDirty, isBusy: () => form.busy,
    body: [h("p", { class: "muted" }, t("En estas franjas el mínimo del área ({minimum_staff}) se reemplaza por el que pongas acá, siempre que el área esté abierta. Si dos se pisan, vale la que pide más gente.", { minimum_staff: area.minimum_staff })), form.el] });
}

/** Gives somebody who already works in the branch a role of this area. */
export function openAssignDialog(area, { roles, employees, reload, roleId }) {
  const own = roles.filter((role) => role.area_id === area.id);
  const free = (id) => [...employees].sort(byName).filter((person) => !person.role_ids.includes(Number(id)));
  const optionsFor = (id) => [{ value: "", label: free(id).length > 0 ? t("Elegí una persona") : t("Todos ya lo tienen") }, ...free(id).map((person) => ({ value: person.id, label: person.name }))];
  const role = selectField({ name: "role", label: t("Puesto"), options: own.map((item) => ({ value: item.id, label: item.name })), value: roleId ?? own[0].id });
  const person = selectField({ name: "person", label: t("Persona"), options: optionsFor(role.value), value: "" });
  role.input.addEventListener("change", () => { person.setOptions(optionsFor(role.value), ""); person.setError(null); });
  const form = createForm({
    fields: [role, person], submitLabel: t("Asignar"), foot: "dialog-foot", onStale: reload,
    validate: (values) => ({ person: values.person ? null : t("Elegí una persona.") }),
    async onSubmit(values) {
      await post(`/employee/${values.person}/role/${values.role}`).catch((error) => { if (error.code !== "Employee already has that role") throw error; });
      dialog.close({ force: true });
      toast(t("{name} ya puede trabajar de {name2}.", { name: employees.find((item) => item.id === Number(values.person)).name, name2: own.find((item) => item.id === Number(values.role)).name }));
      reload();
    },
  });
  const dialog = openDialog({ title: t("Sumar a alguien a {name}", { name: area.name }), size: "s", body: form.el, isDirty: form.isDirty, isBusy: () => form.busy });
}

export async function unassignRole(person, role) {
  const done = await confirmDialog({
    title: t("¿Quitarle el puesto a {name}?", { name: person.name }), message: t("Deja de poder trabajar de {name}. Si tiene turnos con ese puesto de hoy en adelante, primero hay que cambiarlos.", { name: role.name }), confirmLabel: t("Quitar puesto"), busyLabel: t("Quitando…"), danger: true,
    action: () => del(`/employee/${person.id}/role/${role.id}`).catch((error) => { if (error.code !== "The employee does not have that role") throw error; }),
  });
  if (done) toast(t("{name} ya no tiene el puesto {name2}.", { name: person.name, name2: role.name }));
  return done;
}
