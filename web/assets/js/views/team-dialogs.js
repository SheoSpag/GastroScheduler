// Dialogs of the team screen: a person with their roles, and their blocked days.
import { del, listAll, patch, post } from "../api.js";
import { addDays, diffDays, isIsoDate, shortDate, numericDate, today } from "../dates.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { changesOf, checkField, choiceField, createForm, integerError, nameError, selectField, textField } from "../forms.js";
import { currencySign, decimalForInput, hours, list, moneyWhole, parseDecimal, plural } from "../format.js";
import { weeklyHours } from "../hours.js";
import { icon } from "../icons.js";
import { isOwner, store } from "../store.js";
import { areaMark, button, iconButton, notice, skeleton, toast } from "../ui.js";
import { LOCK_OPTIONS } from "./shift-dialog.js";
import { lockText } from "./week-parts.js";

export function openEmployeeDialog({ data, branchId, reload, person }) {
  const editing = Boolean(person);
  // What the server already has, so that a second try after a partial failure only sends what is missing.
  let saved = person ? { ...person, role_ids: [...person.role_ids] } : null;

  const name = textField({ name: "name", label: "Nombre y apellido", value: person?.name ?? "", maxlength: 120, "data-autofocus": true });
  const monthly = textField({ name: "monthly_hours", label: "Horas por mes", value: person?.monthly_hours ?? "", inputmode: "numeric", maxlength: 3, class: "short" });
  const pay = choiceField({ name: "pay_type", legend: "Cómo cobra", options: [{ value: "hourly", label: "Por hora" }, { value: "salary", label: "Sueldo fijo mensual" }], value: person?.pay_type ?? "hourly", class: "inline-choices" });
  const wage = textField({ name: "hourly_wage", label: `Valor hora en ${currencySign}`, optional: true, value: decimalForInput(person?.hourly_wage), inputmode: "decimal", maxlength: 14, class: "short" });
  const salary = textField({ name: "monthly_salary", label: `Sueldo mensual bruto en ${currencySign}`, optional: true, value: decimalForInput(person?.monthly_salary), inputmode: "decimal", maxlength: 14, class: "short" });
  const payHint = h("p", { class: "field-hint", "aria-live": "polite" });
  const drawPay = () => {
    const fixed = pay.value === "salary";
    wage.el.hidden = fixed;
    salary.el.hidden = !fixed;
    const amount = parseDecimal(salary.value.trim() || "x");
    payHint.hidden = !fixed;
    payHint.textContent = !fixed ? "" : `${amount >= 0 ? `Son ${moneyWhole((amount * 12) / 52)} por semana, trabaje las horas que trabaje.` : "El del contrato, antes de los descuentos."} Las horas de contrato siguen haciendo falta: el planificador no se pasa de ellas.`;
  };
  pay.el.addEventListener("change", drawPay);
  salary.input.addEventListener("input", drawPay);
  drawPay();
  const weekly = h("p", { class: "field-hint", "aria-live": "polite" });
  const drawWeekly = () => { weekly.textContent = /^\d{1,3}$/.test(monthly.value.trim()) ? `Son ${hours(weeklyHours(Number(monthly.value)))} por semana. Al generar, nunca se pasa de esa cantidad.` : "Las del contrato. Se reparten en partes iguales entre las semanas del año."; };
  monthly.input.addEventListener("input", drawWeekly);
  drawWeekly();

  const rolesByArea = data.areas.map((area) => ({ area, roles: data.roles.filter((role) => role.area_id === area.id) })).filter((group) => group.roles.length > 0);
  const roles = choiceField({
    name: "roles", legend: "Puestos", multiple: true, value: person?.role_ids ?? [], class: "role-choices",
    hint: rolesByArea.length > 0 ? "Marcá todos los que puede cubrir. Sin puesto no recibe turnos." : "Todavía no hay puestos. Crealos en Áreas y puestos.",
    options: rolesByArea.flatMap(({ area, roles: items }) => items.map((role) => ({ value: role.id, label: [role.name, h("span", { class: "muted" }, ` ${area.name}`)], extra: areaMark(data.styles.get(area.id)) }))),
  });

  const minor = checkField({ name: "is_minor", label: "Tiene 16 o 17 años", value: person?.is_minor ?? false, hint: "Trabaja solo entre las 6 y las 22, con más pausa y más descanso. El planificador no le asigna turnos: se cargan a mano. Con menos de 16 rigen otras reglas, que la app no revisa." });

  const fields = [name, monthly, pay, wage, salary, roles, minor];
  let branch = null;
  const moveNotice = h("div");
  if (editing && isOwner() && store.branches.length > 1) {
    branch = selectField({ name: "branch_id", label: "Sucursal", options: store.branches.map((item) => ({ value: item.id, label: item.address })), value: branchId });
    branch.input.addEventListener("change", () => {
      const moving = Number(branch.value) !== branchId;
      roles.el.hidden = moving;
      replace(moveNotice, moving && notice("warn", "Al cambiar de sucursal pierde los puestos que tiene acá. Después asignale los de la sucursal nueva. Si tiene turnos desde hoy en adelante, primero hay que borrarlos."));
    });
    fields.push(branch);
  }

  const form = createForm({
    draftKey: editing ? `employee-${person.id}` : `employee-new-${branchId}`,
    onStale: reload, fields, submitLabel: editing ? "Guardar" : "Agregar al equipo", foot: "dialog-foot",
    layout: [name.el, monthly.el, weekly, pay.el, wage.el, salary.el, payHint, roles.el, minor.el, branch?.el, moveNotice],
    validate: (values) => ({
      name: nameError(values.name), monthly_hours: integerError(values.monthly_hours, 0, 744),
      hourly_wage: values.pay_type === "hourly" && values.hourly_wage.trim() && Number.isNaN(parseDecimal(values.hourly_wage)) ? "Escribí un monto, por ejemplo 14,50." : null,
      monthly_salary: values.pay_type === "salary" && values.monthly_salary.trim() && Number.isNaN(parseDecimal(values.monthly_salary)) ? "Escribí un monto, por ejemplo 2600." : null,
    }),
    async onSubmit(values) {
      // Only the amount of the way they are paid
      const amount = (type, text) => (values.pay_type === type && text.trim() ? parseDecimal(text) : null);
      const body = { name: values.name.trim(), monthly_hours: Number(values.monthly_hours), is_minor: values.is_minor, pay_type: values.pay_type, hourly_wage: amount("hourly", values.hourly_wage), monthly_salary: amount("salary", values.monthly_salary) };
      const moving = branch && Number(values.branch_id) !== branchId;
      if (saved) {
        const changes = changesOf(saved, { ...body, branch_id: moving ? Number(values.branch_id) : branchId });
        if (Object.keys(changes).length > 0) Object.assign(saved, await patch(`/employee/${saved.id}`, changes));
      }
      else saved = { ...(await post("/employee/", { ...body, branch_id: branchId })), role_ids: [] };

      if (!moving) {
        const wanted = values.roles.map(Number);
        const problems = [];
        for (const id of [...saved.role_ids].filter((id) => !wanted.includes(id))) await step(() => del(`/employee/${saved.id}/role/${id}`), "The employee does not have that role", () => { saved.role_ids = saved.role_ids.filter((item) => item !== id); }, id, problems);
        for (const id of wanted.filter((id) => !saved.role_ids.includes(id))) await step(() => post(`/employee/${saved.id}/role/${id}`), "Employee already has that role", () => saved.role_ids.push(id), id, problems);
        if (problems.length > 0) {
          reload();
          roles.value = [...new Set([...wanted, ...saved.role_ids])];
          throw Object.assign(new Error(`Los datos de ${body.name} se guardaron, pero faltó cambiar ${problems.length === 1 ? "un puesto" : "algunos puestos"}.`), { name: "ApiError", status: 409, code: "", fields: { roles: problems.join(" ") } });
        }
      }
      dialog.close({ force: true });
      const target = moving && store.branches.find((item) => item.id === Number(values.branch_id));
      toast(target ? `${body.name} pasó a ${target.address}. Asignale puestos allá.` : editing ? `Datos de ${body.name} guardados.` : `${body.name} se sumó al equipo.`);
      reload();
    },
  });

  async function step(call, alreadyDone, apply, roleId, problems) {
    try { await call(); apply(); } catch (error) {
      if (error.name !== "ApiError" || error.status === 401) throw error;
      if (error.code === alreadyDone) return void apply();
      problems.push(`${data.roles.find((role) => role.id === roleId)?.name ?? "Puesto"}: ${error.message}`);
    }
  }

  const dialog = openDialog({ title: editing ? person.name : "Agregar persona", body: form.el, isDirty: form.isDirty, isBusy: () => form.busy });
}

/** Consecutive days with the same reason and note read as one period. */
export function rangesOf(locks) {
  const ranges = [];
  for (const lock of [...locks].sort((a, b) => a.locked_date.localeCompare(b.locked_date))) {
    const last = ranges.at(-1);
    if (last && last.reason === lock.lock_reason && (last.note ?? "") === (lock.note ?? "") && addDays(last.to, 1) === lock.locked_date) { last.to = lock.locked_date; last.locks.push(lock); }
    else ranges.push({ from: lock.locked_date, to: lock.locked_date, reason: lock.lock_reason, note: lock.note, locks: [lock] });
  }
  return ranges;
}

export const rangeText = (range) => (range.from === range.to ? numericDate(range.from) : `${numericDate(range.from)} al ${numericDate(range.to)}`);
const MAX_DAYS = 62;

/**
 * Form that blocks a range of days. `people` adds the choice of person; otherwise `person` is fixed.
 * `onDone(changed)` runs after every attempt, once the report is on screen.
 */
export function absenceForm({ person, people, branchId, from: first = "", reason: chosen = "vacation", onDone, onBusy = () => {}, foot, secondary = [] }) {
  let working = false;
  const report = h("div", { role: "status" });
  const who = people && selectField({ name: "person", label: "Persona", options: [{ value: "", label: "Elegí una persona" }, ...people.map((item) => ({ value: item.id, label: item.name }))], value: person?.id ?? "" });
  const reason = choiceField({ name: "lock_reason", legend: "Motivo", options: LOCK_OPTIONS, value: chosen, class: "inline-choices" });
  const from = textField({ name: "from", label: "Desde", type: "date", value: first, min: "2000-01-01", max: "2099-12-31" });
  const to = textField({ name: "to", label: "Hasta", type: "date", value: "", min: "2000-01-01", max: "2099-12-31" });
  const note = textField({ name: "note", label: "Nota", optional: true, maxlength: 500 });

  const form = createForm({
    fields: [who, reason, from, to, note].filter(Boolean), submitLabel: "Bloquear días", busyLabel: "Bloqueando…", foot, secondary,
    layout: [who?.el, reason.el, h("div", { class: "field-row" }, from.el, to.el), h("p", { class: "field-hint" }, "Para un solo día, dejá Hasta vacío."), note.el],
    validate(values) {
      const end = values.to || values.from;
      const valid = isIsoDate(values.from) && isIsoDate(end);
      return {
        person: who && !values.person ? "Elegí una persona." : null,
        from: isIsoDate(values.from) ? null : "Elegí el primer día.",
        to: !valid ? null : end < values.from ? "Tiene que ser igual o posterior a Desde." : diffDays(values.from, end) >= MAX_DAYS ? `Bloqueá hasta ${MAX_DAYS} días por vez.` : null,
      };
    },
    async onSubmit(values) {
      const end = values.to || values.from;
      const days = Array.from({ length: diffDays(values.from, end) + 1 }, (_, i) => addDays(values.from, i));
      await block(who ? people.find((item) => item.id === Number(values.person)) : person, days, { lock_reason: values.lock_reason, note: values.note.trim() || null });
    },
  });

  /** One request per day: the report says exactly which days stayed blocked and which did not. */
  async function block(target, days, details) {
    const made = [];
    const already = [];
    const failed = [];
    working = true;
    onBusy(true);
    try {
      for (const [i, day] of days.entries()) {
        if (days.length > 1) replace(report, h("p", { class: "muted" }, `Bloqueando ${i + 1} de ${days.length} días…`));
        try {
          await post("/lock/", { ...details, employee_id: target.id, locked_date: day });
          made.push(day);
        } catch (error) {
          if (error.name !== "ApiError" || error.status === 401) throw error;
          if (error.code === "There is already a block for that employee on that date") already.push(day);
          else failed.push({ day, message: error.message });
          if (error.status === 0 || error.status === 404) { failed.push(...days.slice(i + 1).map((rest) => ({ day: rest, message: error.message }))); break; }
        }
      }
    } finally {
      working = false;
      onBusy(false);
    }
    const busy = await busyDays(target, made);
    const messages = [...new Set(failed.map((item) => item.message))];
    replace(report, notice(failed.length > 0 ? "bad" : already.length > 0 || busy.length > 0 ? "warn" : "good", h("div", { class: "stack" },
      h("p", null, made.length === 0 ? "No se bloqueó ningún día nuevo." : `${made.length === 1 ? "Se bloqueó" : "Se bloquearon"} ${plural(made.length, "día", "días")} de ${target.name}.`),
      already.length > 0 && h("p", null, `Ya estaba bloqueado: ${list(already.map(shortDate))}. Quedó como estaba.`),
      failed.length > 0 && h("p", null, `No se pudo con ${list(failed.map((item) => shortDate(item.day)))}. ${messages.join(" ")}`),
      busy.length > 0 && h("p", null, `Tiene turnos cargados el ${list(busy.map(shortDate))}. El bloqueo no los borra: cambialos en Turnos.`),
      failed.length > 0 && h("div", null, button("Reintentar esos días", { onClick: () => { if (!working) block(target, failed.map((item) => item.day), details); } })))));
    if (failed.length === 0) { from.value = to.value = note.value = ""; form.markClean(); }
    await onDone?.(made.length > 0);
  }

  async function busyDays(target, days) {
    if (days.length === 0) return [];
    try {
      const shifts = await listAll(`/branch/${branchId}/shifts?from=${days[0]}&to=${days.at(-1)}`);
      const set = new Set(shifts.filter((shift) => shift.employee_id === target.id).map((shift) => shift.date));
      return days.filter((day) => set.has(day));
    } catch (error) {
      if (error.name !== "ApiError") throw error;
      return []; // Only a warning: the block itself is already saved.
    }
  }

  return { el: form.el, report, isDirty: () => form.isDirty(), isBusy: () => form.busy || working };
}

/** Frees every day of a period, one by one; a day somebody else already freed counts as done. */
export async function freeRange(person, range, onFreed = () => {}) {
  const left = [...range.locks];
  return confirmDialog({
    title: range.locks.length === 1 ? "¿Liberar este día?" : "¿Liberar estos días?", message: `${person.name} vuelve a estar disponible: ${rangeText(range)}.${range.locks.length > 1 ? " Para liberar uno solo, hacelo desde el calendario de Disponibilidad." : ""}`,
    confirmLabel: "Liberar", busyLabel: "Liberando…",
    async action() {
      while (left.length > 0) {
        await del(`/lock/${left[0].id}`).catch((error) => { if (error.status !== 404) throw error; });
        left.shift();
        onFreed();
      }
    },
  });
}

/** The absences of one person: what is coming, a form for more, and the past. It lives in the profile and in a dialog. */
export function locksPanel({ person, branchId, onChange = () => {} }) {
  let changed = false;
  let working = false;
  const current = h("div", { class: "lock-list" }, skeleton(2));
  const past = h("div");
  const form = absenceForm({ person, branchId, onDone: (made) => { if (made) { changed = true; onChange(); } return loadLocks(); } });

  async function loadLocks() {
    try {
      const ranges = rangesOf(await listAll(`/employee/${person.id}/lock`));
      const upcoming = ranges.filter((range) => range.to >= today());
      const old = ranges.filter((range) => range.to < today()).reverse();
      replace(current, upcoming.length === 0 ? h("p", { class: "muted" }, "No tiene días bloqueados de hoy en adelante.") : h("ul", { class: "plain-list" }, upcoming.map(rangeRow)));
      replace(past, old.length > 0 && h("details", { class: "fold" }, h("summary", null, `Anteriores (${old.length})`), h("ul", { class: "plain-list" }, old.map(rangeRow))));
    } catch (error) {
      if (error.name !== "ApiError") throw error;
      replace(current, notice("bad", h("div", { class: "stack" }, h("p", null, error.message), h("div", null, button("Reintentar", { onClick: loadLocks })))));
    }
  }

  const rangeRow = (range) => h("li", { class: "line" }, h("span", { class: ["status", `off-${range.reason ?? "none"}`] }, icon(range.reason ?? "lock", 14), lockText(range.reason)),
    h("div", { class: "grow" }, h("strong", null, rangeText(range)), (range.locks.length > 1 || range.note) && h("span", { class: "cell-sub" }, [range.locks.length > 1 && `${range.locks.length} días`, range.note].filter(Boolean).join(". "))),
    iconButton(`Liberar ${rangeText(range)}`, "trash", () => free(range)));

  async function free(range) {
    if (working || form.isBusy()) return;
    working = true;
    const before = changed;
    const done = await freeRange(person, range, () => { changed = true; });
    working = false;
    if (done) toast(`Liberado: ${rangeText(range)}.`);
    if (done || changed !== before) { onChange(); loadLocks(); }
  }

  loadLocks();
  return {
    el: h("div", { class: "stack-l" }, h("p", { class: "muted" }, "En estos días no recibe turnos, ni a mano ni al generar."), current, h("section", { class: "boxed" }, h("h3", null, "Bloquear más días"), form.el, form.report), past),
    isDirty: form.isDirty, isBusy: () => form.isBusy() || working, wasChanged: () => changed,
  };
}

export function openLocksDialog({ person, branchId, reload }) {
  const panel = locksPanel({ person, branchId });
  openDialog({ title: `Días bloqueados de ${person.name}`, isDirty: panel.isDirty, isBusy: panel.isBusy, onClose: () => { if (panel.wasChanged()) reload(); }, body: panel.el });
}

export function openAbsenceDialog({ people, person, branchId, reload, from, reason }) {
  let changed = false;
  const form = absenceForm({ people, person, branchId, from, reason, foot: "dialog-foot", onDone: (made) => { changed ||= made; } });
  openDialog({ title: "Cargar ausencia", isDirty: form.isDirty, isBusy: form.isBusy, onClose: () => { if (changed) reload(); }, body: [h("p", { class: "muted" }, "Los días bloqueados no reciben turnos, ni a mano ni al generar."), form.el, form.report] });
}

export async function removePerson(person) {
  // What is left without anybody. If it cannot be known, the question is asked anyway.
  const next = await listAll(`/branch/${person.branch_id}/shifts?from=${today()}&to=${addDays(today(), 60)}`).then((shifts) => shifts.filter((shift) => shift.employee_id === person.id).length, () => 0);
  const done = await confirmDialog({
    title: `¿Eliminar a ${person.name}?`, points: [next > 0 && `Tiene ${plural(next, "turno", "turnos")} de hoy en adelante: ${next === 1 ? "queda" : "quedan"} sin cubrir, y nadie recibe un aviso.`, "Se borran todos sus turnos, los pasados y los futuros.", "Se borran sus días bloqueados, sus pedidos y su acceso.", "No se puede deshacer. Si dejó de trabajar, desactivala: así conservás el historial."].filter(Boolean),
    confirmLabel: "Eliminar", busyLabel: "Eliminando…", danger: true,
    action: () => del(`/employee/${person.id}`).catch((error) => { if (error.status !== 404) throw error; }),
  });
  if (done) toast(`${person.name} ya no está en el equipo.`);
  return done;
}
