// What can be done with a shift without opening it: move it, copy it, swap it, or choose from its menu.
import { del, patch, post } from "../api.js";
import { DAY_MINUTES, DAYS, dateTimeAt } from "../dates.js";
import { draggable } from "../drag.js";
import { inside, t } from "../i18n.js";
import { openMenu } from "../menu.js";
import { link } from "../router.js";
import { toast } from "../ui.js";
import { undoAction } from "./common.js";
import { canCover, openCoverDialog } from "./cover.js";
import { duplicateShift, openShiftDialog, removeShift } from "./shift-dialog.js";
import { openSwapDialog, swappable } from "./swap-dialog.js";
import { dateOf, lockText } from "./week-parts.js";

/** What is known here before asking the server, which checks every rule again. */
function answerFor(model, item, person, day, copy) {
  const name = person.name.split(" ")[0];
  const lock = model.locks.get(`${person.id}/${dateOf(model, day)}`);
  const same = person.id === item.shift.employee_id && day === item.day;
  if (same) return { ok: false, text: copy ? t("Ya está acá") : null, same };
  if (!person.is_active) return { ok: false, text: person.gone ? t("Ya no está en la sucursal") : t("{name} ya no está activa", { name }) };
  const there = (model.byCell.get(`${person.id}/${day}`) ?? []).filter((other) => other.shift.id !== item.shift.id);
  if (!copy && there.length === 1 && person.id !== item.shift.employee_id) return { ok: true, swap: there[0], text: t("Intercambiar con {name}", { name }) };
  if (model.isClosed(day)) return { ok: false, text: t("La sucursal cierra el {day}", { day: DAYS[day] }) };
  if (lock) return { ok: false, text: t("{name} tiene el día bloqueado: {lock}", { name, lock: inside(lockText(lock.lock_reason)) }) };
  if ((model.byCell.get(`${person.id}/${day}`) ?? []).some((other) => copy || other.shift.id !== item.shift.id)) return { ok: false, text: t("{name} ya tiene un turno ese día", { name }) };
  if (!person.role_ids.includes(item.shift.role_id)) return { ok: true, choose: true, text: person.role_ids.length > 0 ? t("{name} no es {role}: vas a elegir el puesto", { name, role: model.roleName(item.shift.role_id) }) : t("{name} no tiene puestos", { name }) };
  return { ok: true, text: (copy ? t("Copiar a {name}, {day}", { name, day: DAYS[day] }) : t("Mover a {name}, {day}", { name, day: DAYS[day] })) };
}

const timesOn = (model, item, day) => {
  const iso = dateOf(model, day);
  const start = item.start - item.day * DAY_MINUTES;
  return { start_date_time: dateTimeAt(iso, start), end_date_time: dateTimeAt(iso, start + item.end - item.start) };
};

/** Saves the change and offers to undo it. The screen only changes with what the server accepted. */
async function place(context, item, person, day, copy) {
  const { model } = context;
  const { shift } = item;
  const where = `${person.name}, ${DAYS[day]}`;
  const undo = (call) => undoAction(context, call);
  try {
    if (copy) {
      const made = await post("/shift/", { ...timesOn(model, item, day), date: dateOf(model, day), role_id: shift.role_id, employee_id: person.id, is_pinned: true });
      toast(t("Turno copiado a {where}.", { where }), "good", made?.id ? undo(() => del(`/shift/${made.id}`)) : undefined);
    } else {
      const moved = await patch(`/shift/${shift.id}`, { version: shift.version, is_pinned: true, ...(day !== item.day ? timesOn(model, item, day) : {}), ...(person.id !== shift.employee_id ? { employee_id: person.id } : {}) });
      toast(t("Turno movido a {where}.", { where }), "good", undo(() => patch(`/shift/${shift.id}`, { start_date_time: shift.start_date_time, end_date_time: shift.end_date_time, employee_id: shift.employee_id, is_pinned: shift.is_pinned, version: moved.version })));
    }
  } catch (error) {
    if (error.name !== "ApiError") throw error;
    toast((copy ? t("No se copió el turno. {message}", { message: error.message }) : t("No se movió el turno. {message}", { message: error.message })), "bad");
  }
  return context.reload();
}

/** A pinned shift stays where it is when the week is generated. */
async function togglePin(context, shift) {
  try {
    await patch(`/shift/${shift.id}`, { is_pinned: !shift.is_pinned, version: shift.version });
    toast(shift.is_pinned ? t("Turno suelto: al generar se puede reemplazar.") : t("Turno fijo: al generar queda donde está."));
  } catch (error) {
    if (error.name !== "ApiError") throw error;
    toast(error.message, "bad");
  }
  return context.reload();
}

export function enableDrag(table, context) {
  const { model } = context;
  const read = (card, cell) => [model.placed.find((item) => item.shift.id === Number(card.dataset.drag)), model.employees.get(Number(cell.dataset.person)), Number(cell.dataset.day)];
  draggable(table, {
    source: ".shift[data-drag]", target: "td[data-person]",
    check: (card, cell, copy) => answerFor(model, ...read(card, cell), copy),
    drop(card, cell, copy) {
      const [item, person, day] = read(card, cell);
      const answer = answerFor(model, item, person, day, copy);
      if (!answer.ok) return void (answer.text && toast(`${answer.text}.`, "bad"));
      if (answer.swap) return void openSwapDialog(context, item, answer.swap);
      if (answer.choose) {
        const start = item.start - item.day * DAY_MINUTES;
        const time = (minutes) => dateTimeAt(model.monday, minutes).slice(11, 16);
        return void openShiftDialog(context, copy ? { title: t("Duplicar turno"), employeeId: person.id, day, start: time(start), end: time(start + item.end - item.start) } : { shift: item.shift, to: { employeeId: person.id, day } });
      }
      cell.classList.add("is-saving");
      place(context, item, person, day, copy);
    },
  });
}

export function shiftMenu(context, item, anchor, at) {
  const { model } = context;
  const person = model.employees.get(item.shift.employee_id);
  const next = item.day < 6 && person.is_active ? answerFor(model, item, person, item.day + 1, true) : null;
  openMenu(anchor, [
    { label: t("Editar"), hint: t("Persona, día, puesto y horario"), icon: "edit", run: () => openShiftDialog(context, { shift: item.shift }) },
    next && { label: t("Copiar al {day}", { day: DAYS[item.day + 1] }), hint: next.ok ? undefined : next.text, disabled: !next.ok || next.choose, icon: "right", run: () => place(context, item, person, item.day + 1, true) },
    { label: item.shift.is_pinned ? t("Soltar") : t("Fijar"), hint: item.shift.is_pinned ? t("Al generar se puede reemplazar") : t("Queda donde está al generar la semana"), icon: "pin", run: () => togglePin(context, item.shift) },
    person.is_active && { label: t("Intercambiar con…"), hint: swappable(model, item).length > 0 ? t("Cada persona toma el turno de la otra") : t("Nadie más tiene turnos esta semana"), disabled: swappable(model, item).length === 0, icon: "swap", run: () => openSwapDialog(context, item) },
    person.is_active && { label: t("Duplicar…"), hint: t("Elegís la persona y el día"), icon: "copy", run: () => duplicateShift(context, item.shift) },
    canCover(item.shift) && !person.gone && { label: t("No viene…"), hint: t("Pregunta en la app quién puede cubrirlo"), icon: "alert", run: () => openCoverDialog({ shiftId: item.shift.id, name: person.name, reload: context.reload }) },
    !person.gone && { label: t("Ver la ficha de {name}", { name: person.name.split(" ")[0] }), icon: "user", href: link("/equipo/persona", { id: person.id }) },
    "-",
    { label: t("Borrar"), icon: "trash", danger: true, run: () => removeShift(context, item.shift) },
  ], { label: t("Acciones del turno"), at });
}
