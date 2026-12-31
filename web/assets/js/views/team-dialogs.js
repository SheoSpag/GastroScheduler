// Dialogs of the team screen: a person with their roles, and their blocked days.
import { del, listAll, patch, post } from "../api.js";
import { DAYS, addDays, diffDays, isIsoDate, numericDate, today } from "../dates.js";
import { confirmDialog, openDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { changesOf, checkField, choiceField, createForm, daysField, integerError, nameError, selectField, textField } from "../forms.js";
import { currencySign, decimalForInput, hours, list, moneyWhole, parseDecimal } from "../format.js";
import { weeklyHours } from "../hours.js";
import { number, t } from "../i18n.js";
import { icon } from "../icons.js";
import { isOwner, store } from "../store.js";
import { areaMark, button, iconButton, notice, skeleton, toast } from "../ui.js";
import { blockDays, freeDays } from "./absences.js";
import { LOCK_OPTIONS } from "./shift-dialog.js";
import { lockText } from "./week-parts.js";

const MANAGEMENT_MODES = [
  { value: "preferred", label: t("Preferentemente management"), hint: t("Cubre otro puesto solo si sin eso no se llega al mínimo.") },
  { value: "only", label: t("Solo management"), hint: t("El planificador nunca le da otro puesto.") },
  { value: "any", label: t("Sin preferencia"), hint: t("Cualquiera de sus puestos por igual.") },
];
const BANDS = { morning: t("a la mañana"), evening: t("a la noche") };

/** The preferences somebody loaded, in words. Empty when there are none. */
export function preferenceText(person, roles) {
  const own = person.role_ids.map((id) => roles.get(id)).filter(Boolean);
  const favourite = own.find((role) => role.id === person.preferred_role_id);
  const days = person.preferred_days ?? [];
  return [
    own.some((role) => role.is_management) && MANAGEMENT_MODES.find((item) => item.value === person.management_mode)?.label,
    favourite && own.length > 1 && t("Prefiere {name}", { name: favourite.name }),
    (days.length > 0 || person.preferred_band) && t("Prefiere trabajar {when}", { when: [days.length > 0 && list(days.map((day) => DAYS[day])), BANDS[person.preferred_band]].filter(Boolean).join(", ") }),
  ].filter(Boolean);
}

/** `guided`: during the tour, what is needed and what can wait. */
export function openEmployeeDialog({ data, branchId, reload, person, guided = false }) {
  const editing = Boolean(person);

  const name = textField({ name: "name", label: t("Nombre y apellido"), value: person?.name ?? "", maxlength: 120, "data-autofocus": true });
  const monthly = textField({ name: "monthly_hours", label: t("Horas por mes"), value: person?.monthly_hours ?? "", inputmode: "numeric", maxlength: 3, class: "short" });
  const pay = choiceField({ name: "pay_type", legend: t("Cómo cobra"), options: [{ value: "hourly", label: t("Por hora") }, { value: "salary", label: t("Sueldo fijo mensual") }], value: person?.pay_type ?? "hourly", class: "inline-choices" });
  const wage = textField({ name: "hourly_wage", label: t("Valor hora en {currency_sign}", { currency_sign: currencySign }), optional: true, value: decimalForInput(person?.hourly_wage), inputmode: "decimal", maxlength: 14, class: "short" });
  const salary = textField({ name: "monthly_salary", label: t("Sueldo mensual bruto en {currency_sign}", { currency_sign: currencySign }), optional: true, value: decimalForInput(person?.monthly_salary), inputmode: "decimal", maxlength: 14, class: "short" });
  const payHint = h("p", { class: "field-hint", "aria-live": "polite" });
  const drawPay = () => {
    const fixed = pay.value === "salary";
    wage.el.hidden = fixed;
    salary.el.hidden = !fixed;
    const amount = parseDecimal(salary.value.trim() || "x");
    payHint.hidden = !fixed;
    payHint.textContent = !fixed ? "" : (amount >= 0 ? t("Son {money_whole} por semana, trabaje las horas que trabaje. Las horas de contrato siguen haciendo falta: el planificador no se pasa de ellas.", { money_whole: moneyWhole((amount * 12) / 52) }) : t("El del contrato, antes de los descuentos. Las horas de contrato siguen haciendo falta: el planificador no se pasa de ellas."));
  };
  pay.el.addEventListener("change", drawPay);
  salary.input.addEventListener("input", drawPay);
  drawPay();
  const weekly = h("p", { class: "field-hint", "aria-live": "polite" });
  const drawWeekly = () => { weekly.textContent = /^\d{1,3}$/.test(monthly.value.trim()) ? t("Son {hours} por semana. Al generar, es lo máximo que puede recibir.", { hours: hours(weeklyHours(Number(monthly.value))) }) : t("Las del contrato. Se reparten en partes iguales entre las semanas del año."); };
  monthly.input.addEventListener("input", drawWeekly);
  drawWeekly();

  const rolesByArea = data.areas.map((area) => ({ area, roles: data.roles.filter((role) => role.area_id === area.id) })).filter((group) => group.roles.length > 0);
  const roles = choiceField({
    name: "roles", legend: t("Puestos"), multiple: true, value: person?.role_ids ?? [], class: "role-choices",
    hint: rolesByArea.length > 0 ? t("Marcá todos los que puede cubrir. Sin puesto no recibe turnos.") : t("Todavía no hay puestos. Crealos en Áreas y puestos."),
    options: rolesByArea.flatMap(({ area, roles: items }) => items.map((role) => ({ value: role.id, label: [role.name, h("span", { class: "muted" }, ` ${area.name}`)], extra: areaMark(data.styles.get(area.id)) }))),
  });

  // Preferences: only what applies to the roles that are ticked. They guide the planner and give way when somebody is needed.
  const mode = choiceField({ name: "management_mode", legend: t("Management"), value: person?.management_mode ?? "preferred", options: MANAGEMENT_MODES.map(({ value, label, hint }) => ({ value, label: [label, h("span", { class: "cell-sub" }, hint)] })) });
  const favourite = selectField({ name: "preferred_role_id", label: t("Puesto preferido"), options: [] });
  const days = daysField({ name: "preferred_days", legend: t("Días que prefiere trabajar"), value: person?.preferred_days });
  const band = choiceField({ name: "preferred_band", legend: t("Franja que prefiere"), options: [{ value: "", label: t("Indistinto") }, { value: "morning", label: t("A la mañana") }, { value: "evening", label: t("A la noche") }], value: person?.preferred_band ?? "", class: "inline-choices", hint: t("A la mañana es entrar antes de las 15.") });
  const prefers = h("details", { class: "fold", open: Boolean(person && preferenceText(person, new Map(data.roles.map((role) => [role.id, role]))).length > 0) }, h("summary", null, t("Preferencias"), h("span", { class: "optional" }, ` ${t("(opcional)")}`)),
    h("div", { class: "stack" }, h("p", { class: "field-hint" }, t("El planificador las tiene en cuenta mientras el área quede cubierta. No suman horas ni dejan huecos.")), mode.el, favourite.el, days.el, band.el));
  let wanted = person?.preferred_role_id ?? null;
  const drawPreferences = () => {
    const own = data.roles.filter((role) => roles.value.includes(String(role.id)));
    const management = own.filter((role) => role.is_management);
    mode.el.hidden = management.length === 0;
    const leads = management.length > 0 && mode.value !== "any";
    const choices = !leads ? own : mode.value === "only" ? management : own.filter((role) => !role.is_management);
    favourite.el.hidden = choices.length < 2;
    favourite.setOptions([{ value: "", label: leads && mode.value !== "only" ? t("Si no está en management, cualquiera") : t("Cualquiera de los suyos") }, ...choices.map((role) => ({ value: role.id, label: role.name }))], choices.length > 1 && choices.some((role) => role.id === wanted) ? wanted : "");
  };
  favourite.input.addEventListener("change", () => { wanted = Number(favourite.value) || null; });
  roles.el.addEventListener("change", drawPreferences);
  mode.el.addEventListener("change", drawPreferences);
  drawPreferences();

  const minor = checkField({ name: "is_minor", label: t("Tiene 16 o 17 años"), value: person?.is_minor ?? false, hint: t("Trabaja solo entre las 6 y las 22, con más pausa y más descanso. El planificador no le asigna turnos: se cargan a mano. Con menos de 16 rigen otras reglas, que la app no revisa.") });

  const fields = [name, monthly, pay, wage, salary, roles, minor, mode, favourite, days, band];
  let branch = null;
  const moveNotice = h("div");
  if (editing && isOwner() && store.branches.length > 1) {
    branch = selectField({ name: "branch_id", label: t("Sucursal"), options: store.branches.map((item) => ({ value: item.id, label: item.address })), value: branchId });
    branch.input.addEventListener("change", () => {
      const moving = Number(branch.value) !== branchId;
      roles.el.hidden = prefers.hidden = moving;
      replace(moveNotice, moving && notice("warn", t("Al cambiar de sucursal pierde los puestos que tiene acá. Después asignale los de la sucursal nueva. Si tiene turnos desde hoy en adelante, primero hay que borrarlos.")));
    });
    fields.push(branch);
  }

  const form = createForm({
    draftKey: editing ? `employee-${person.id}` : `employee-new-${branchId}`,
    onStale: reload, fields, submitLabel: editing ? t("Guardar") : t("Agregar al equipo"), foot: "dialog-foot",
    layout: [guided && notice("info", t("Hacen falta tres cosas: el nombre, las horas por mes del contrato y al menos un puesto. Lo demás es opcional y se puede completar después.")), name.el, monthly.el, weekly, pay.el, wage.el, salary.el, payHint, roles.el, prefers, minor.el, branch?.el, moveNotice],
    validate: (values) => ({
      name: nameError(values.name), monthly_hours: integerError(values.monthly_hours, 0, 744),
      hourly_wage: values.pay_type === "hourly" && values.hourly_wage.trim() && Number.isNaN(parseDecimal(values.hourly_wage)) ? t("Escribí un monto, por ejemplo 14,50.") : null,
      monthly_salary: values.pay_type === "salary" && values.monthly_salary.trim() && Number.isNaN(parseDecimal(values.monthly_salary)) ? t("Escribí un monto, por ejemplo 2600.") : null,
    }),
    async onSubmit(values) {
      // Only the amount of the way they are paid
      const amount = (type, text) => (values.pay_type === type && text.trim() ? parseDecimal(text) : null);
      const body = { name: values.name.trim(), monthly_hours: Number(values.monthly_hours), is_minor: values.is_minor, pay_type: values.pay_type, hourly_wage: amount("hourly", values.hourly_wage), monthly_salary: amount("salary", values.monthly_salary) };
      const moving = branch && Number(values.branch_id) !== branchId;
      body.branch_id = moving ? Number(values.branch_id) : branchId;
      // Another branch has other roles: there they are chosen again
      if (!moving) Object.assign(body, { role_ids: values.roles.map(Number).sort((a, b) => a - b), management_mode: values.management_mode, preferred_role_id: Number(values.preferred_role_id) || null, preferred_days: values.preferred_days.length > 0 ? values.preferred_days : null, preferred_band: values.preferred_band || null });
      const changes = person ? changesOf({ ...person, role_ids: [...person.role_ids].sort((a, b) => a - b) }, body) : body;
      if (!person) await post("/employee/", body);
      else if (Object.keys(changes).length > 0) await patch(`/employee/${person.id}`, changes);
      dialog.close({ force: true });
      const target = moving && store.branches.find((item) => item.id === Number(values.branch_id));
      toast(target ? t("{name} pasó a {address}. Asignale puestos allá.", { name: body.name, address: target.address }) : editing ? t("Datos de {name} guardados.", { name: body.name }) : t("{name} se sumó al equipo.", { name: body.name }));
      reload();
    },
  });

  const dialog = openDialog({ title: editing ? person.name : t("Agregar persona"), body: form.el, isDirty: form.isDirty, isBusy: () => form.busy });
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

export const rangeText = (range) => (range.from === range.to ? numericDate(range.from) : t("{numeric_date} al {numeric_date2}", { numeric_date: numericDate(range.from), numeric_date2: numericDate(range.to) }));
const MAX_DAYS = 62;

/** Form that blocks a range of days. `people` adds the choice of person; otherwise `person` is fixed. `onDone()` runs once it is saved, and `reload()` also when it is undone. */
export function absenceForm({ person, people, branchId, from: first = "", reason: chosen = "vacation", onDone = () => {}, reload, foot }) {
  const who = people && selectField({ name: "person", label: t("Persona"), options: [{ value: "", label: t("Elegí una persona") }, ...people.map((item) => ({ value: item.id, label: item.name }))], value: person?.id ?? "" });
  const reason = choiceField({ name: "lock_reason", legend: t("Motivo"), options: LOCK_OPTIONS, value: chosen, class: "inline-choices" });
  const from = textField({ name: "from", label: t("Desde"), type: "date", value: first, min: "2000-01-01", max: "2099-12-31" });
  const to = textField({ name: "to", label: t("Hasta"), type: "date", value: "", min: "2000-01-01", max: "2099-12-31" });
  const note = textField({ name: "note", label: t("Nota"), optional: true, maxlength: 500 });

  const form = createForm({
    fields: [who, reason, from, to, note].filter(Boolean), submitLabel: t("Bloquear días"), busyLabel: t("Bloqueando…"), foot,
    layout: [who?.el, reason.el, h("div", { class: "field-row" }, from.el, to.el), h("p", { class: "field-hint" }, t("Para un solo día, dejá Hasta vacío.")), note.el],
    validate(values) {
      const end = values.to || values.from;
      const valid = isIsoDate(values.from) && isIsoDate(end);
      return {
        person: who && !values.person ? t("Elegí una persona.") : null,
        from: isIsoDate(values.from) ? null : t("Elegí el primer día."),
        to: !valid ? null : end < values.from ? t("Tiene que ser igual o posterior a Desde.") : diffDays(values.from, end) >= MAX_DAYS ? t("Bloqueá hasta {max_days} días por vez.", { max_days: MAX_DAYS }) : null,
      };
    },
    async onSubmit(values) {
      const target = who ? people.find((item) => item.id === Number(values.person)) : person;
      const [start, end] = [values.from, values.to || values.from];
      const [locks, shifts] = await Promise.all(["locks", "shifts"].map((what) => listAll(`/branch/${branchId}/${what}?from=${start}&to=${end}`)));
      const picks = Array.from({ length: diffDays(start, end) + 1 }, (_, i) => addDays(start, i)).map((day) => ({
        person: target, day, lock: locks.find((lock) => lock.employee_id === target.id && lock.locked_date === day), shifts: shifts.filter((shift) => shift.employee_id === target.id && shift.date === day),
      }));
      if (!await blockDays({ branchId, picks, reason: values.lock_reason, note: values.note.trim() || null, reload })) return;
      from.value = to.value = note.value = "";
      form.markClean();
      onDone();
    },
  });
  return { el: form.el, isDirty: form.isDirty, isBusy: () => form.busy };
}

/** Frees every day of a period in one operation. */
export const freeRange = ({ person, range, branchId, reload }) => freeDays({ branchId, reload, picks: range.locks.map((lock) => ({ person, day: lock.locked_date, lock })) });

/** The absences of one person: what is coming, a form for more, and the past. It lives in the profile and in a dialog. */
export function locksPanel({ person, branchId, onChange = () => {} }) {
  let working = false;
  const current = h("div", { class: "lock-list" }, skeleton(2));
  const past = h("div");
  const reload = () => { loadLocks(); onChange(); };
  const form = absenceForm({ person, branchId, reload });

  async function loadLocks() {
    try {
      const ranges = rangesOf(await listAll(`/employee/${person.id}/lock`));
      const upcoming = ranges.filter((range) => range.to >= today());
      const old = ranges.filter((range) => range.to < today()).reverse();
      replace(current, upcoming.length === 0 ? h("p", { class: "muted" }, t("No tiene días bloqueados de hoy en adelante.")) : h("ul", { class: "plain-list" }, upcoming.map(rangeRow)));
      replace(past, old.length > 0 && h("details", { class: "fold" }, h("summary", null, t("Anteriores ({n})", { n: old.length })), h("ul", { class: "plain-list" }, old.map(rangeRow))));
    } catch (error) {
      if (error.name !== "ApiError") throw error;
      replace(current, notice("bad", h("div", { class: "stack" }, h("p", null, error.message), h("div", null, button(t("Reintentar"), { onClick: loadLocks })))));
    }
  }

  const rangeRow = (range) => h("li", { class: "line" }, h("span", { class: ["status", `off-${range.reason ?? "none"}`] }, icon(range.reason ?? "lock", 14), lockText(range.reason)),
    h("div", { class: "grow" }, h("strong", null, rangeText(range)), (range.locks.length > 1 || range.note) && h("span", { class: "cell-sub" }, [range.locks.length > 1 && t("{n} días", { n: range.locks.length }), range.note].filter(Boolean).join(". "))),
    iconButton(t("Liberar {range}", { range: rangeText(range) }), "trash", () => free(range)));

  async function free(range) {
    if (working || form.isBusy()) return;
    working = true;
    try { await freeRange({ person, range, branchId, reload }); } finally { working = false; }
  }

  loadLocks();
  return {
    el: h("div", { class: "stack-l" }, h("p", { class: "muted" }, t("En estos días no recibe turnos, ni a mano ni al generar.")), current, h("section", { class: "boxed" }, h("h3", null, t("Bloquear más días")), form.el), past),
    isDirty: form.isDirty, isBusy: () => form.isBusy() || working,
  };
}

export function openLocksDialog({ person, branchId, reload }) {
  const panel = locksPanel({ person, branchId, onChange: reload });
  openDialog({ title: t("Días bloqueados de {name}", { name: person.name }), isDirty: panel.isDirty, isBusy: panel.isBusy, body: panel.el });
}

export function openAbsenceDialog({ people, person, branchId, reload, from, reason }) {
  const form = absenceForm({ people, person, branchId, from, reason, reload, foot: "dialog-foot", onDone: () => dialog.close({ force: true }) });
  const dialog = openDialog({ title: t("Cargar ausencia"), isDirty: form.isDirty, isBusy: form.isBusy, body: [h("p", { class: "muted" }, t("Los días bloqueados no reciben turnos, ni a mano ni al generar.")), form.el] });
}

export async function removePerson(person) {
  // What is left without anybody. If it cannot be known, the question is asked anyway.
  const next = await listAll(`/branch/${person.branch_id}/shifts?from=${today()}&to=${addDays(today(), 60)}`).then((shifts) => shifts.filter((shift) => shift.employee_id === person.id).length, () => 0);
  const done = await confirmDialog({
    title: t("¿Eliminar a {name}?", { name: person.name }), points: [next > 0 && (next === 1 ? t("Tiene 1 turno de hoy en adelante: queda sin cubrir, y nadie recibe un aviso.") : t("Tiene {n} turnos de hoy en adelante: quedan sin cubrir, y nadie recibe un aviso.", { n: number(next) })), t("Se borran todos sus turnos, los pasados y los futuros."), t("Se borran sus días bloqueados, sus pedidos y su acceso."), t("Se borran las horas que marcó. En Alemania hay que guardarlas al menos dos años: descargalas antes desde Horas."), t("No se puede deshacer. Si dejó de trabajar, desactivala: así conservás el historial.")].filter(Boolean),
    confirmLabel: t("Eliminar"), busyLabel: t("Eliminando…"), danger: true,
    action: () => del(`/employee/${person.id}`).catch((error) => { if (error.status !== 404) throw error; }),
  });
  if (done) toast(t("{name} ya no está en el equipo.", { name: person.name }));
  return done;
}
