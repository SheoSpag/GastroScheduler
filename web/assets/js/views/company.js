// Secciones de Ajustes sobre la empresa: datos, reglas de turnos, suscripción, copia de los datos y registro de actividad.
import { get, patch, put } from "../api.js";
import { download } from "../csv.js";
import { momentText, numericDate, shortDate, today } from "../dates.js";
import { h, replace } from "../dom.js";
import { changesOf, choiceField, createForm, integerError, required, selectField, textField } from "../forms.js";
import { list, num, parseDecimal, plural } from "../format.js";
import { rules } from "../hours.js";
import { updateBranches } from "../main.js";
import { CURRENCIES, timeZones } from "../regions.js";
import { isOwner, isReadOnly, store, updateSettings } from "../store.js";
import { button, createLoader, emptyState, notice, status, toast } from "../ui.js";
import { once } from "./portal-account.js";
import { ruleList, uncheckedList } from "./rules.js";

const path = (rest = "") => `/company/${store.me.company.id}${rest}`;

async function save(settings) {
  const changes = changesOf(rules(), settings);
  if (Object.keys(changes).length > 0) updateSettings(await patch(path("/settings"), changes));
  toast("Cambios guardados.");
}

export function companySection(content) {
  const { settings } = store.me;
  const name = textField({ name: "name", label: "Nombre", value: store.me.company.name, maxlength: 120, autocomplete: "organization", hint: "Lo ve tu equipo y sale en la hoja impresa." });
  const zone = selectField({ name: "time_zone", label: "Zona horaria", options: timeZones(settings.time_zone), value: settings.time_zone, hint: "Decide qué día es hoy en la app. No mueve la hora de ningún turno." });
  const currency = selectField({ name: "currency", label: "Moneda", options: CURRENCIES, value: settings.currency, hint: "Solo cambia el símbolo: los valores por hora no se convierten." });
  const keep = selectField({
    name: "retention_months", label: "Borrar los turnos viejos", value: settings.retention_months ?? "",
    options: [{ value: "", label: "Nunca" }, ...[...new Set([12, 24, 36, 60, 120, settings.retention_months].filter(Boolean))].sort((a, b) => a - b).map((months) => ({ value: months, label: months % 12 === 0 ? `Después de ${plural(months / 12, "año", "años")}` : `Después de ${months} meses` }))],
    hint: "Borra para siempre los turnos, las versiones publicadas, los pedidos y las ausencias de antes de ese plazo. Consultá con tu asesor cuánto tenés que guardarlos.",
  });
  const form = createForm({
    draftKey: "company", fields: [name, zone, currency, keep], submitLabel: "Guardar", validate: (values) => ({ name: required(values.name) }),
    async onSubmit(values) {
      if (values.name.trim() !== store.me.company.name) {
        const company = await put(path(), { name: values.name.trim() });
        store.me.company = { id: company.id, name: company.name };
      }
      await save({ time_zone: values.time_zone, currency: values.currency, retention_months: values.retention_months ? Number(values.retention_months) : null });
      updateBranches(store.branches); // the menu shows the name
    },
  });
  const data = button("Descargar todo", { iconName: "download", onClick: () => once(data, async () => { download(`gastroscheduler-${today()}.json`, JSON.stringify(await get(path("/export")), null, 2), "application/json"); toast("Copia descargada."); }) });
  replace(content, h("section", { class: "panel is-narrow" }, form.el), subscription(settings),
    h("section", { class: "panel is-narrow" }, h("h2", null, "Tus datos"), h("p", { class: "muted" }, "Una copia de todo lo que cargó tu empresa, en un archivo que otro sistema puede leer (JSON). Tiene datos personales y sueldos: guardalo en un lugar seguro."), h("div", null, data)));
}

const PLANS = { trial: ["info", "En prueba"], active: ["good", "Activa"], past_due: ["warn", "Pago pendiente"], canceled: ["plain", "Dada de baja"] };

function subscription({ subscription: plan, paid_until: until }) {
  if (plan === "none") return null;
  const support = store.config.support_email;
  return h("section", { class: "panel is-narrow" }, h("div", { class: "card-head" }, h("h2", null, "Suscripción"), status(...PLANS[plan])),
    h("p", null, !until ? "Sin fecha de vencimiento." : isReadOnly() ? `Terminó el ${numericDate(until)}. Podés ver y descargar todo, pero no cambiar nada.` : `Vigente hasta el ${numericDate(until)} inclusive.`),
    support && h("p", { class: "muted" }, "Para renovar o darla de baja, escribinos a ", h("a", { href: `mailto:${support}` }, support), "."));
}

const inHours = (minutes) => num(minutes / 60);
/** "8" or "7,5" hours -> minutes, or null when it is not a multiple of half an hour within the limits. */
function halfHours(text, min, max) {
  const minutes = parseDecimal(text.trim()) * 60;
  return Number.isInteger(minutes) && minutes % 30 === 0 && minutes >= min && minutes <= max ? minutes : null;
}

export function rulesSection(content) {
  const editable = isOwner();
  const current = h("section", { class: "panel" }, editable && h("h2", null, "Qué se cumple con estos valores"), ruleList());
  if (!editable) return replace(content, h("p", { class: "muted" }, "Los límites los define el dueño de la empresa y valen para todas las sucursales."), current, unchecked());

  const { fields, layout, validate, read } = ruleFields(rules());
  const form = createForm({
    fields, layout, validate, submitLabel: "Guardar reglas",
    async onSubmit(values) {
      await save(read(values));
      replace(current, h("h2", null, "Qué se cumple con estos valores"), ruleList());
    },
  });
  replace(content, h("section", { class: "panel" }, h("h2", null, "Límites de la empresa"), form.el),
    notice("info", "Los valores iniciales siguen la ley alemana de jornada (ArbZG). Tu convenio puede pedir otra cosa, y la responsabilidad de cumplirlo es de tu empresa: revisalos con tu asesor laboral. Los turnos ya cargados no cambian."), current, unchecked());
}

/** The limits of the company as fields: {fields, layout, validate(values), read(values)}. `read` returns them as the server keeps them. */
export function ruleFields(value) {
  const field = (name, label, hint) => textField({ name, label, value: inHours(value[name]), inputmode: "decimal", maxlength: 5, hint });
  const min = field("min_shift_minutes", "Turno más corto, en horas", "Para el planificador. A mano podés cargar turnos más cortos.");
  const max = field("max_shift_minutes", "Turno más largo, en horas", "Hasta 10, con las pausas incluidas.");
  const rest = field("min_rest_minutes", "Descanso entre turnos, en horas", "De 11 a 24.");
  const week = field("max_week_minutes", "Horas por semana antes de avisar", "Hasta 60. No impide cargar el turno: avisa al publicar.");
  const days = textField({ name: "max_days_per_week", label: "Días por semana", value: value.max_days_per_week, inputmode: "numeric", maxlength: 1, hint: "De 1 a 6, para el planificador." });
  const notify = textField({ name: "notice_days", label: "Aviso previo, en días", value: value.notice_days, inputmode: "numeric", maxlength: 2, hint: "Te avisa si publicás un cambio con menos tiempo. 0 no avisa nunca." });
  const paid = choiceField({ name: "breaks_paid", legend: "Pausas", value: value.breaks_paid ? "yes" : "no", hint: "30 minutos en turnos de más de 6 horas, 45 en los de más de 9. Con 16 o 17 años, 30 desde 4,5 horas y 60 desde 6.", options: [{ value: "yes", label: "Se pagan y cuentan para el contrato" }, { value: "no", label: "No se pagan: se descuentan del costo y del contrato" }] });
  const limits = { min_shift_minutes: [60, 600, "de 1 a 10"], max_shift_minutes: [60, 600, "de 1 a 10"], min_rest_minutes: [660, 1440, "de 11 a 24"], max_week_minutes: [60, 3600, "de 1 a 60"] };
  return {
    fields: [min, max, rest, days, week, notify, paid],
    layout: [h("div", { class: "field-grid" }, min.el, max.el, rest.el, days.el, week.el, notify.el), paid.el],
    validate(values) {
      const errors = { max_days_per_week: integerError(values.max_days_per_week, 1, 6), notice_days: integerError(values.notice_days, 0, 28) };
      for (const [name, [low, high, text]] of Object.entries(limits)) if (halfHours(values[name], low, high) === null) errors[name] = `Tiene que ser ${text} horas, de media en media.`;
      if (!errors.min_shift_minutes && !errors.max_shift_minutes && halfHours(values.min_shift_minutes, 60, 600) > halfHours(values.max_shift_minutes, 60, 600)) errors.min_shift_minutes = "No puede durar más que el turno más largo.";
      return errors;
    },
    read: (values) => ({ ...Object.fromEntries(Object.entries(limits).map(([name, [low, high]]) => [name, halfHours(values[name], low, high)])), max_days_per_week: Number(values.max_days_per_week), notice_days: Number(values.notice_days), breaks_paid: values.breaks_paid === "yes" }),
  };
}

const unchecked = () => h("section", { class: "panel" }, h("h2", null, "Qué no revisa GastroScheduler"), h("p", { class: "muted" }, "Si algo de esto vale en tu restaurante, tenés que controlarlo vos."), uncheckedList());

const ACTIONS = {
  "absence.created": "Cargó una ausencia", "absence.updated": "Cambió una ausencia", "absence.deleted": "Liberó un día", "announcement.created": "Envió un mensaje al equipo", "announcement.deleted": "Borró un mensaje al equipo",
  "area.created": "Creó un área", "area.updated": "Cambió un área", "area.deleted": "Eliminó un área", "area.peaks_updated": "Cambió las horas pico de un área", "branch.demand_updated": "Cambió cuánta gente hace falta", "branch.hours_set": "Cargó el horario de la semana", "guide.applied": "Configuró una sucursal con la guía", "branch.created": "Creó una sucursal", "branch.updated": "Cambió una sucursal", "branch.deleted": "Eliminó una sucursal",
  "company.created": "Creó la empresa", "company.updated": "Cambió el nombre de la empresa", "company.settings_updated": "Cambió los ajustes de la empresa", "day_settings.updated": "Cambió el horario de un día", "email.changed": "Cambió su correo",
  "employee.created": "Sumó a una persona", "employee.updated": "Cambió los datos de una persona", "employee.bonuses_updated": "Cambió los bonos de una persona", "employee.erased": "Eliminó a una persona", "employee.invited": "Dio acceso a la app", "employee.login_changed": "Cambió el correo de un acceso", "employee.access_removed": "Quitó un acceso a la app", "employee.role_added": "Dio un puesto", "employee.role_removed": "Quitó un puesto",
  "invitation.accepted": "Aceptó su invitación", "manager.created": "Creó un encargado", "manager.updated": "Cambió un encargado", "manager.deleted": "Eliminó un encargado", "manager.password_reset": "Dio una contraseña nueva a un encargado", "password.changed": "Cambió su contraseña", "password.reset": "Recuperó su contraseña",
  "request.created": "Pidió días", "request.cancelled": "Canceló un pedido", "request.approved": "Aprobó un pedido", "request.rejected": "No aprobó un pedido", "role.created": "Creó un puesto", "role.updated": "Cambió un puesto", "role.deleted": "Eliminó un puesto",
  "schedule.generated": "Generó una semana", "schedule.published": "Publicó una semana", "schedule.restored": "Volvió a lo publicado", "shift.created": "Agregó un turno", "shift.updated": "Cambió un turno", "shift.deleted": "Borró un turno", "shift.swapped": "Intercambió un turno",
  "subscription.updated": "Cambió la suscripción", "owner.created": "Creó la cuenta del dueño", "support.activity_read": "Consultó este registro", "support.exported": "Descargó los datos a pedido de la empresa", "company.suspended": "Suspendió la cuenta", "company.reactivated": "Reactivó la cuenta",
};
const FIELDS = {
  name: "nombre", pay_type: "forma de pago", hourly_wage: "valor hora", monthly_salary: "sueldo", monthly_hours: "horas de contrato", branch_id: "sucursal", is_active: "estado", is_minor: "edad", preferred_role_id: "puesto preferido", preferred_days: "días que prefiere", preferred_band: "franja que prefiere", management_mode: "management", is_management: "management", area_id: "área", minimum_staff: "mínimo", maximum_staff: "máximo", opening_time: "apertura", closing_time: "cierre", address: "dirección", note: "nota", lock_reason: "motivo",
  time_zone: "zona horaria", currency: "moneda", min_shift_minutes: "turno más corto", max_shift_minutes: "turno más largo", min_rest_minutes: "descanso", max_days_per_week: "días por semana", max_week_minutes: "horas por semana", notice_days: "aviso previo", breaks_paid: "pausas", retention_months: "plazo de borrado",
};
const ACTORS = { owner: "Dueño", manager: "Encargado", employee: "Equipo", support: "Soporte" };
const PAGE = 50;

/** What the entry says besides its name. The names of people are not kept in the log: only their number. */
function detailOf({ action, entity_id: id, data }) {
  const parts = [];
  if (/^(absence|employee|request|invitation)\./.test(action) && id) parts.push(nameOf(id));
  if (/^shift\./.test(action)) { const shift = data.after ?? data.before; if (shift) parts.push(nameOf(shift.employee_id), `${shortDate(shift.start.slice(0, 10))}, ${shift.start.slice(11, 16)} a ${shift.end.slice(11, 16)}`); }
  if (data.week_start) parts.push(`semana del ${numericDate(data.week_start)}`);
  if (data.number) parts.push(`versión ${data.number}`);
  if (data.date) parts.push(numericDate(data.date));
  if (data.dates) parts.push(data.dates.length === 1 ? numericDate(data.dates[0]) : `${data.dates.length} días, entre el ${numericDate(data.dates[0])} y el ${numericDate(data.dates.at(-1))}`);
  const fields = data.fields ?? (action === "company.settings_updated" ? Object.keys(data.after ?? {}) : []);
  if (fields.length > 0) parts.push(list(fields.map((field) => FIELDS[field] ?? field)));
  if (data.accepted_errors > 0) parts.push(`con ${plural(data.accepted_errors, "conflicto aceptado", "conflictos aceptados")}`);
  if (data.shifts_deleted > 0) parts.push(`${plural(data.shifts_deleted, "turno borrado", "turnos borrados")}`);
  return parts.filter(Boolean).join(", ");
}
const nameOf = (id) => store.pulse?.data && [...store.pulse.data.employees, ...store.pulse.data.former].find((person) => person.id === id)?.name || `persona n.º ${id}`;

export function auditSection(content, { signal }) {
  const load = createLoader(content, { signal, rows: 8 });
  load((abort) => get(`/audit/?limit=${PAGE}`, { signal: abort }), (first) => {
    if (first.length === 0) return replace(content, emptyState({ title: "Todavía no hay actividad", text: "Acá queda anotado quién cambió qué." }));
    const body = h("tbody");
    const add = (entries) => body.append(...entries.map((entry) => h("tr", null,
      h("td", { class: "nowrap", "data-label": "Cuándo" }, momentText(entry.created_at)),
      h("th", { scope: "row" }, ACTIONS[entry.action] ?? entry.action, h("span", { class: "cell-sub" }, detailOf(entry))),
      h("td", { "data-label": "Quién" }, entry.account?.email ?? ACTORS[entry.actor] ?? entry.actor, entry.account && h("span", { class: "cell-sub" }, ACTORS[entry.actor])))));
    let shown = first.length;
    const more = button("Ver más", { onClick: () => once(more, async () => {
      const next = await get(`/audit/?skip=${shown}&limit=${PAGE}`);
      shown += next.length;
      add(next);
      more.hidden = next.length < PAGE;
    }) });
    more.hidden = first.length < PAGE;
    add(first);
    replace(content, h("div", { class: "table-wrap" }, h("table", { class: "list-table audit-table" }, h("caption", { class: "sr-only" }, "Registro de actividad"),
      h("thead", null, h("tr", null, ["Cuándo", "Qué", "Quién"].map((text) => h("th", { scope: "col" }, text)))), body)), h("div", null, more));
  });
}
