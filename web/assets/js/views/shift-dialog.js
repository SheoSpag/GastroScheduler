// Dialogs opened from the week: create or edit a shift, see the coverage of an area, manage a blocked day.
import { del, get, patch, post } from "../api.js";
import { preferredRole } from "../data.js";
import { DAY_MINUTES, DAYS, clock, dateTimeAt, fullDate, minutesFrom, now, timeToMinutes, today } from "../dates.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { changesOf, checkField, choiceField, createForm, selectField, textField } from "../forms.js";
import { hours, list, num, sentence } from "../format.js";
import { breakMinutes, openIntervals, paidHours, peaksOf, rules, rulesFor, weeklyHours } from "../hours.js";
import { t, tn } from "../i18n.js";
import { button, linkButton, notice, toast } from "../ui.js";
import { peaksText, staffRange } from "./area-dialogs.js";
import { canCover, openCoverDialog } from "./cover.js";
import { dateOf, LOCK_TEXT, spokenRange, timeRange } from "./week-parts.js";

export const LOCK_OPTIONS = Object.entries(LOCK_TEXT).map(([value, label]) => ({ value, label }));

/** Day 7 is the Monday after: only when covering what is left of Sunday night. */
const dayOptions = (model, chosen) => [...DAYS.keys(), ...(chosen === 7 ? [7] : [])].map((day) => ({ value: day, label: `${sentence(fullDate(dateOf(model, day)))}${model.isClosed(day % 7) ? ` ${t("(cerrado)")}` : ""}${day === 7 ? ` ${t("(semana siguiente)")}` : ""}` }));

/** Opening hours of an area for one day, relative to that day's midnight. */
function openingsOf(model, areaId, day) {
  const area = model.data.areas.find((item) => item.id === areaId);
  return area ? openIntervals(area, model.data.settings, [day]).map((item) => ({ start: item.start - day * DAY_MINUTES, end: item.end - day * DAY_MINUTES })) : [];
}

function rolesFor(model, person) {
  return (person?.role_ids ?? []).map((id) => model.roles.get(id)).filter(Boolean).map((role) => ({ value: role.id, label: `${role.name} (${model.styleOf(role.area_id).area?.name ?? t("sin área")})` }));
}

/** The hours this team already uses in the area come first; without shifts, the start and the end of the day. */
function suggestions(model, areaId, day) {
  const uses = new Map();
  for (const item of model.placed) if (item.areaId === areaId) uses.set(timeRange(item), (uses.get(timeRange(item)) ?? 0) + 1);
  const common = [...uses].sort((a, b) => b[1] - a[1]).slice(0, 3).map(([text]) => text.split("–"));
  if (common.length > 0) return common.sort((a, b) => a[0].localeCompare(b[0]));
  const [opening] = openingsOf(model, areaId, day);
  if (!opening) return [];
  const longest = rules().max_shift_minutes;
  if (opening.end - opening.start <= longest) return [[clock(opening.start), clock(opening.end)]];
  return [[clock(opening.start), clock(opening.start + longest)], [clock(opening.end - longest), clock(opening.end)]];
}

/** Length in minutes; an end at or before the start is on the next day. */
function lengthOf(start, end) {
  const minutes = timeToMinutes(end) - timeToMinutes(start);
  return minutes > 0 ? minutes : minutes + DAY_MINUTES;
}

/** Asks first; resolves to true once it is gone. */
export async function removeShift(context, shift) {
  const { model } = context;
  const [start, end] = [shift.start_date_time, shift.end_date_time].map((time) => clock(minutesFrom(shift.date, time)));
  const done = await confirmDialog({
    title: t("¿Borrar este turno?"), message: t("{name}, {full_date}, {start} a {end}. Si ya estaba publicado, esa persona lo sigue viendo hasta que publiques el cambio.", { name: model.employees.get(shift.employee_id)?.name, full_date: fullDate(shift.date), start, end }),
    confirmLabel: t("Borrar turno"), busyLabel: t("Borrando…"), danger: true,
    action: () => del(`/shift/${shift.id}`).catch((error) => { if (error.status !== 404) throw error; }),
  });
  if (done) { toast(t("Turno borrado.")); context.reload(); }
  return done;
}

/** With `shift` it edits it; `to` opens it already pointed at another person or day. Without it, a new one. */
export function openShiftDialog(context, { shift, to: target, employeeId, day = 0, start = "", end = "", roleId, title } = {}) {
  const { model } = context;
  const editing = Boolean(shift);
  if (editing) {
    employeeId = shift.employee_id;
    roleId = shift.role_id;
    day = Math.round(minutesFrom(model.monday, `${shift.date}T00:00`) / DAY_MINUTES);
    start = clock(minutesFrom(shift.date, shift.start_date_time));
    end = clock(minutesFrom(shift.date, shift.end_date_time));
    if (target) ({ employeeId, day } = target);
  }
  const people = model.data.employees;
  const personOptions = people.map((person) => ({ value: person.id, label: person.name }));
  const before = model.employees.get(employeeId);
  // What was already worked can be corrected although that person has left, or changed jobs.
  const isRecord = editing && !target && !before?.gone && minutesFrom(today(), shift.end_date_time) <= now().minutes;
  if (isRecord && !before.is_active) personOptions.unshift({ value: before.id, label: t("{name}, ya no está activa", { name: before.name }) });
  else if (!before?.is_active) personOptions.unshift({ value: "", label: !before || !editing ? t("Elegí una persona") : before.gone ? t("Ya no está en la sucursal") : t("{name}, ya no está activa", { name: before.name }) });

  const person = selectField({ name: "employee_id", label: t("Persona"), options: personOptions, value: before?.is_active || isRecord ? employeeId : "" });
  const date = selectField({ name: "date", label: t("Día"), options: dayOptions(model, day), value: day });
  const role = selectField({ name: "role_id", label: t("Puesto"), options: [] });
  const from = textField({ name: "start_date_time", label: t("Entrada"), type: "time", value: start });
  const to = textField({ name: "end_date_time", label: t("Salida"), type: "time", value: end });
  const pinned = checkField({ name: "is_pinned", label: t("Turno fijo"), hint: t("Al generar la semana queda donde está, y el resto se arma alrededor."), value: editing && !target ? shift.is_pinned : true });
  const quick = h("div", { class: "quick-times" });
  const info = h("div", { class: "shift-info", "aria-live": "polite" });
  const noRoles = h("div");

  const chosen = () => model.employees.get(Number(person.value));
  const chosenRole = () => model.roles.get(Number(role.value));

  let picked = Boolean(roleId);  // a role that somebody chose is kept when the person changes
  role.input.addEventListener("change", () => { picked = true; });
  function drawRoles(selected) {
    const options = rolesFor(model, chosen());
    if (isRecord && chosen() === before && !options.some((option) => option.value === shift.role_id)) options.push({ value: shift.role_id, label: model.roleName(shift.role_id) });
    role.setOptions(options.length > 0 ? options : [{ value: "", label: t("Sin puestos") }], picked && options.some((option) => option.value === Number(selected)) ? selected : (chosen() && preferredRole(chosen(), model.roles)?.id) ?? options[0]?.value ?? "");
    role.setError(null);
    replace(noRoles, chosen() && options.length === 0 && notice("warn", h("p", null, `${t("{name} no tiene ningún puesto.", { name: chosen().name })} `, h("a", { href: "#/equipo" }, t("Asignale uno en Equipo")), "."))); 
    drawQuick();
  }

  function drawQuick() {
    const areaId = chosenRole()?.area_id;
    const options = areaId ? suggestions(model, areaId, Number(date.value)) : [];
    if (!from.value && !to.value && options.length > 0) [from.value, to.value] = options[0];
    replace(quick, options.length > 0 && [h("span", { class: "muted", id: "quick-label" }, t("Horarios usuales")), h("div", { role: "group", "aria-labelledby": "quick-label" }, options.map(([a, b]) => h("button", { type: "button", class: "chip-btn", on: { click: () => { from.value = a; to.value = b; keep(); from.setError(null); to.setError(null); drawInfo(); } } }, `${a}–${b}`)))]);
    drawInfo();
  }

  function drawInfo() {
    const lines = [];
    const areaId = chosenRole()?.area_id;
    const d = Number(date.value);
    if (from.value && to.value && from.value !== to.value) {
      const minutes = lengthOf(from.value, to.value);
      const nextDay = timeToMinutes(to.value) <= timeToMinutes(from.value);
      const pause = breakMinutes(minutes, chosen());
      lines.push(h("p", null, h("strong", null, hours(minutes / 60)), pause > 0 && (rules().breaks_paid ? t(", con {pause} minutos de pausa", { pause }) : t(", con {pause} minutos de pausa sin pagar", { pause })), nextDay ? t(", termina el {day} a las {value}.", { day: DAYS[(d + 1) % 7], value: to.value }) : "."));
      const someone = chosen();
      if (someone && d < 7) {
        const others = (model.assigned.get(someone.id) ?? 0) - (editing && someone.id === shift.employee_id ? paidHours(minutesFrom(shift.date, shift.end_date_time) - minutesFrom(shift.date, shift.start_date_time), someone) : 0);
        const total = others + paidHours(minutes, someone);
        const contracted = weeklyHours(someone.monthly_hours);
        lines.push(h("p", { class: total > contracted + 0.05 ? "text-warn" : "muted" }, t("{name} queda con {hours} de {hours2} esta semana.", { name: someone.name, hours: hours(total), hours2: hours(contracted) })));
      }
    }
    if (areaId) {
      const name = model.styleOf(areaId).area.name;
      const openings = openingsOf(model, areaId, d);
      lines.push(h("p", { class: "muted" }, openings.length === 0 ? t("{name} no abre ese día.", { name }) : openings[0].end - openings[0].start >= DAY_MINUTES ? t("{name} abre las 24 horas.", { name }) : t("{name} abre de {openings}.", { name, openings: list(openings.map((o) => t("{clock} a {clock2}", { clock: clock(o.start), clock2: clock(o.end) }))) })));
    }
    replace(info, lines);
  }

  person.input.addEventListener("change", () => drawRoles(role.value));
  role.input.addEventListener("change", drawQuick);
  date.input.addEventListener("change", drawQuick);
  for (const field of [from, to]) field.input.addEventListener("input", drawInfo);

  // Whoever corrects a generated shift wants to keep it. Unticking the box by hand is respected.
  let decided = false;
  pinned.input.addEventListener("change", () => { decided = true; });
  const keep = () => { if (!decided) pinned.value = true; };
  for (const field of [person, date, role, from, to]) for (const type of ["input", "change"]) field.input.addEventListener(type, (event) => { if (event.isTrusted) keep(); });

  const fields = [person, date, role, from, to, pinned];
  const remove = editing && button(t("Borrar"), { kind: "quiet-danger", iconName: "trash", "aria-label": t("Borrar turno"), onClick: async () => {
    if (!form.busy && await removeShift(context, shift)) dialog.close({ force: true });
  } });
  const copy = editing && !target && button(t("Duplicar"), { kind: "quiet", iconName: "copy", "aria-label": t("Duplicar turno"), onClick: async () => {
    if (form.busy) return;
    await dialog.tryClose();
    if (!dialog.el.open) duplicateShift(context, shift);
  } });
  // Who is away is not somebody to take out of the shift: it is kept that they were going to work.
  const away = editing && !target && !before.gone && canCover(shift) && button(t("No viene: buscar quién cubra"), { iconName: "team", onClick: async () => {
    if (form.busy) return;
    await dialog.tryClose();
    if (!dialog.el.open) openCoverDialog({ shiftId: shift.id, name: before.name, reload: context.reload });
  } });
  const block = !editing && employeeId && button(t("Bloquear este día"), { kind: "quiet", iconName: "lock", onClick: () => {
    const target = chosen();
    const chosenDay = Number(date.value);
    dialog.close();
    if (target) openLockDialog(context, null, target, chosenDay);
  } });

  drawRoles(roleId);
  const form = createForm({
    draftKey: editing ? `shift-${shift.id}` : `shift-new-${employeeId ?? ""}-${model.monday}-${day}`,
    onStale: context.reload, fields, submitLabel: editing ? t("Guardar turno") : t("Agregar turno"),
    layout: [person.el, date.el, noRoles, role.el, h("div", { class: "field-row" }, from.el, to.el), quick, info, pinned.el, away && h("div", null, away)],
    secondary: editing ? [remove, copy] : block || [], foot: "dialog-foot",
    validate(values) {
      const both = values.start_date_time && values.end_date_time;
      const longest = rulesFor(chosen()).max_shift_minutes;
      return {
        employee_id: values.employee_id ? null : t("Elegí una persona."),
        role_id: values.role_id ? null : t("Hace falta un puesto para cargar el turno."),
        start_date_time: values.start_date_time ? null : t("Escribí la hora de entrada."),
        end_date_time: !values.end_date_time ? t("Escribí la hora de salida.")
          : both && values.start_date_time === values.end_date_time ? t("Tiene que ser distinta de la entrada.")
          : both && lengthOf(values.start_date_time, values.end_date_time) > longest ? t("Un turno no puede durar más de {longest} horas.", { longest: num(longest / 60) }) : null,
      };
    },
    async onSubmit(values) {
      const iso = dateOf(model, Number(values.date));
      const startMinutes = timeToMinutes(values.start_date_time);
      const body = { start_date_time: dateTimeAt(iso, startMinutes), end_date_time: dateTimeAt(iso, startMinutes + lengthOf(values.start_date_time, values.end_date_time)), role_id: Number(values.role_id), employee_id: Number(values.employee_id), is_pinned: values.is_pinned };
      if (editing) {
        const changes = changesOf(shift, body);
        if (Object.keys(changes).length > 0) await patch(`/shift/${shift.id}`, { ...changes, version: shift.version }).catch(seeLatest);
      }
      else await post("/shift/", { ...body, date: iso });
      dialog.close({ force: true });
      toast(editing ? t("Turno guardado.") : t("Turno agregado."));
      context.reload();
    },
  });
  /** Somebody else saved it first: from here what they left is the starting point, and saving again is a decision. */
  async function seeLatest(error) {
    if (!error.code?.startsWith("Someone else has just changed this shift")) throw error;
    shift = await get(`/shift/${shift.id}`);
    error.message = t("Otra persona acaba de cambiar este turno. Si guardás de nuevo, queda como lo ves acá.");
    throw error;
  }

  const dialog = openDialog({ title: title ?? (editing ? t("Editar turno") : t("Agregar turno")), body: form.el, isDirty: form.isDirty, isBusy: () => form.busy, focus: () => (employeeId && !editing ? from.input : person.input) });
}

/** A new shift with the same hours and role, on the next day that is free for that person. */
export function duplicateShift(context, shift) {
  const { model } = context;
  const day = Math.round(minutesFrom(model.monday, `${shift.date}T00:00`) / DAY_MINUTES);
  const free = (d) => !model.isClosed(d) && !model.byCell.has(`${shift.employee_id}/${d}`) && !model.locks.has(`${shift.employee_id}/${dateOf(model, d)}`);
  const next = [...DAYS.keys()].map((i) => (day + 1 + i) % 7).find(free) ?? day;
  openShiftDialog(context, { title: t("Duplicar turno"), employeeId: shift.employee_id, day: next, roleId: shift.role_id, start: clock(minutesFrom(shift.date, shift.start_date_time)), end: clock(minutesFrom(shift.date, shift.end_date_time)) });
}

export function openCoverageDialog(context, area, day) {
  const { model } = context;
  const cell = model.coverage.get(area.id)[day];
  const base = day * DAY_MINUTES;
  const date = dateOf(model, day);
  const working = model.around.filter((item) => item.areaId === area.id && cell.segments.some((segment) => item.start < segment.end && item.end > segment.start)).sort((a, b) => a.start - b.start);
  const gaps = cell.segments.filter((segment) => segment.count < segment.needed);
  const roleIn = (person) => person.role_ids.find((id) => model.roles.get(id)?.area_id === area.id);
  const blocked = new Set(model.data.locks.map((lock) => `${lock.employee_id}/${lock.locked_date}`));

  /** Each uncovered stretch, as long as a shift may be, on the calendar day on which it starts. */
  const openings = gaps.map((gap) => ({ start: gap.start, end: Math.min(gap.end, gap.start + rules().max_shift_minutes), day: Math.floor(gap.start / DAY_MINUTES) }));
  const rest = (person) => rulesFor(person).min_rest_minutes;
  const fits = (person, slot) => !blocked.has(`${person.id}/${dateOf(model, slot.day)}`)
    && !model.around.some((item) => item.shift.employee_id === person.id && (item.day === slot.day || (slot.start < item.end + rest(person) && item.start < slot.end + rest(person))));
  const available = model.data.employees.filter(roleIn).map((person) => ({ person, slot: openings.find((slot) => fits(person, slot)) })).filter((item) => item.slot);

  const dialog = openDialog({
    title: `${area.name}, ${fullDate(date)}`,
    body: h("div", { class: "stack-l" },
      h("p", null, t("Abre de {openings}. Necesita {staff_range}.", { openings: list(openingsOf(model, area.id, day).map((o) => t("{clock} a {clock2}", { clock: clock(o.start), clock2: clock(o.end) }))), staff_range: staffRange(area) }), peaksOf(area).length > 0 && ` ${t("En sus horas pico: {peaks}.", { peaks: peaksText(area) })}`),
      h("table", { class: "mini-table" }, h("caption", { class: "sr-only" }, t("Personas por horario")),
        h("thead", null, h("tr", null, h("th", { scope: "col" }, t("Horario")), h("th", { scope: "col" }, t("Hay")), h("th", { scope: "col" }, t("Estado")))),
        h("tbody", null, cell.segments.map((segment) => h("tr", null, h("td", null, t("{clock} a {clock2}", { clock: clock(segment.start - base), clock2: clock(segment.end - base) })), h("td", null, tn(segment.count, "{n} persona", "{n} personas")),
          h("td", { class: segment.count < segment.needed ? "text-bad" : "" }, segment.count < segment.needed ? (segment.needed - segment.count === 1 ? t("Falta 1") : t("Faltan {needed}", { needed: segment.needed - segment.count })) : segment.count > area.maximum_staff ? t("Sobre el máximo") : t("Cubierto")))))),
      working.length > 0 && h("div", null, h("h3", null, t("Trabajan")), h("ul", { class: "plain-list" }, working.map((item) => h("li", { class: "line" }, h("span", { class: "grow" }, model.employees.get(item.shift.employee_id).name), h("span", { class: "muted" }, spokenRange(item)))))),
      gaps.length > 0 && h("div", null, h("h3", null, t("Pueden cubrir")), available.length > 0
        ? h("ul", { class: "plain-list" }, available.map(({ person, slot }) => h("li", { class: "line" }, h("span", { class: "grow" }, person.name, h("span", { class: "cell-sub" }, (slot.day !== day ? t("{clock} a {clock2} del {day}. Tiene {hours} de {hours2}", { clock: clock(slot.start), clock2: clock(slot.end), day: DAYS[slot.day % 7], hours: hours(model.assigned.get(person.id) ?? 0), hours2: hours(weeklyHours(person.monthly_hours)) }) : t("{clock} a {clock2}. Tiene {hours} de {hours2}", { clock: clock(slot.start), clock2: clock(slot.end), hours: hours(model.assigned.get(person.id) ?? 0), hours2: hours(weeklyHours(person.monthly_hours)) })))),
          button(t("Agregar turno"), { "aria-label": t("Agregar turno a {name}", { name: person.name }), onClick: () => { dialog.close(); openShiftDialog(context, { employeeId: person.id, day: slot.day, roleId: roleIn(person), start: clock(slot.start), end: clock(slot.end) }); } }))))
        : h("p", { class: "muted" }, t("Nadie más con un puesto en {name} está libre y descansado en esos horarios. Podés sumar gente o ajustar el mínimo.", { name: area.name }))),
      h("div", { class: "dialog-foot" }, linkButton(t("Ver áreas y puestos"), "#/areas", "quiet"))),
  });
}

export function openLockDialog(context, lock, person, day) {
  const { model } = context;
  const date = lock ? lock.locked_date : dateOf(model, day);
  const reason = choiceField({ name: "lock_reason", legend: t("Motivo"), options: LOCK_OPTIONS, value: lock?.lock_reason ?? "wish" });
  const note = textField({ name: "note", label: t("Nota"), optional: true, value: lock?.note ?? "", maxlength: 500 });
  const remove = lock && button(t("Liberar el día"), { kind: "quiet-danger", iconName: "trash", onClick: async () => {
    if (form.busy) return;
    const done = await confirmDialog({
      title: t("¿Liberar este día?"), message: t("{name} vuelve a estar disponible el {full_date}.", { name: person.name, full_date: fullDate(date) }), confirmLabel: t("Liberar el día"), busyLabel: t("Liberando…"),
      action: () => del(`/lock/${lock.id}`).catch((error) => { if (error.status !== 404) throw error; }),
    });
    if (done) { dialog.close({ force: true }); toast(t("Día liberado.")); context.reload(); }
  } });
  const form = createForm({
    onStale: context.reload, fields: [reason, note], submitLabel: lock ? t("Guardar cambios") : t("Bloquear día"), secondary: remove || [], foot: "dialog-foot",
    async onSubmit(values) {
      const body = { lock_reason: values.lock_reason, note: values.note.trim() || null };
      if (lock) {
        const changes = changesOf(lock, body);
        if (Object.keys(changes).length > 0) await patch(`/lock/${lock.id}`, changes);
      }
      else await post("/lock/", { ...body, locked_date: date, employee_id: person.id });
      dialog.close({ force: true });
      toast(lock ? t("Bloqueo guardado.") : t("Día bloqueado."));
      context.reload();
    },
  });
  const dialog = openDialog({
    title: `${person.name}, ${fullDate(date)}`, size: "s", isDirty: form.isDirty, isBusy: () => form.busy,
    body: [h("p", { class: "muted" }, t("Un día bloqueado no recibe turnos, ni a mano ni al generar. El motivo no sale en la hoja impresa.")), form.el],
  });
}

