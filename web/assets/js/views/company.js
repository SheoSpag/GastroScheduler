// Secciones de Ajustes sobre la empresa: datos, reglas de turnos, suscripción, copia de los datos y registro de actividad.
import { get, patch, put } from "../api.js";
import { download } from "../csv.js";
import { momentText, numericDate, shortDate, today } from "../dates.js";
import { h, replace } from "../dom.js";
import { changesOf, createForm, required, selectField, textField } from "../forms.js";
import { list } from "../format.js";
import { rules } from "../hours.js";
import { t, tn } from "../i18n.js";
import { updateBranches } from "../main.js";
import { CURRENCIES, timeZones } from "../regions.js";
import { isOwner, isReadOnly, store, updateSettings } from "../store.js";
import { button, createLoader, emptyState, notice, status, toast } from "../ui.js";
import { once } from "./portal-account.js";
import { alwaysList, chosenList, ruleFields, uncheckedList } from "./rules.js";

const path = (rest = "") => `/company/${store.me.company.id}${rest}`;

async function save(settings) {
  const changes = changesOf(rules(), settings);
  if (Object.keys(changes).length > 0) updateSettings(await patch(path("/settings"), changes));
  toast(t("Cambios guardados."));
}

export function companySection(content) {
  const { settings } = store.me;
  const name = textField({ name: "name", label: t("Nombre"), value: store.me.company.name, maxlength: 120, autocomplete: "organization", hint: t("Lo ve tu equipo y sale en la hoja impresa.") });
  const zone = selectField({ name: "time_zone", label: t("Zona horaria"), options: timeZones(settings.time_zone), value: settings.time_zone, hint: t("Decide qué día es hoy en la app. No mueve la hora de ningún turno.") });
  const currency = selectField({ name: "currency", label: t("Moneda"), options: CURRENCIES, value: settings.currency, hint: t("Solo cambia el símbolo: los valores por hora no se convierten.") });
  const keep = selectField({
    name: "retention_months", label: t("Borrar los turnos viejos"), value: settings.retention_months ?? "",
    options: [{ value: "", label: t("Nunca") }, ...[...new Set([12, 24, 36, 60, 120, settings.retention_months].filter(Boolean))].sort((a, b) => a - b).map((months) => ({ value: months, label: months % 12 === 0 ? tn(months / 12, "Después de {n} año", "Después de {n} años") : t("Después de {months} meses", { months }) }))],
    hint: t("Borra para siempre los turnos, las versiones publicadas, los pedidos y las ausencias de antes de ese plazo. Las horas trabajadas se guardan al menos 2 años, aunque elijas menos, y después también se borran. Consultá con tu asesor cuánto tenés que guardar cada cosa."),
  });
  const form = createForm({
    draftKey: "company", fields: [name, zone, currency, keep], submitLabel: t("Guardar"), validate: (values) => ({ name: required(values.name) }),
    async onSubmit(values) {
      if (values.name.trim() !== store.me.company.name) {
        const company = await put(path(), { name: values.name.trim() });
        store.me.company = { id: company.id, name: company.name };
      }
      await save({ time_zone: values.time_zone, currency: values.currency, retention_months: values.retention_months ? Number(values.retention_months) : null });
      updateBranches(store.branches); // the menu shows the name
    },
  });
  const data = button(t("Descargar todo"), { iconName: "download", onClick: () => once(data, async () => { download(`gastroscheduler-${today()}.json`, JSON.stringify(await get(path("/export")), null, 2), "application/json"); toast(t("Copia descargada.")); }) });
  replace(content, h("section", { class: "panel is-narrow" }, form.el), subscription(settings),
    h("section", { class: "panel is-narrow" }, h("h2", null, t("Tus datos")), h("p", { class: "muted" }, t("Una copia de todo lo que cargó tu empresa, en un archivo que otro sistema puede leer (JSON). Tiene datos personales y sueldos: guardalo en un lugar seguro.")), h("div", null, data)));
}

const PLANS = { trial: ["info", t("En prueba")], active: ["good", t("Activa")], past_due: ["warn", t("Pago pendiente")], canceled: ["plain", t("Dada de baja")] };

function subscription({ subscription: plan, paid_until: until }) {
  if (plan === "none") return null;
  const support = store.config.support_email;
  return h("section", { class: "panel is-narrow" }, h("div", { class: "card-head" }, h("h2", null, t("Suscripción")), status(...PLANS[plan])),
    h("p", null, !until ? t("Sin fecha de vencimiento.") : isReadOnly() ? t("Terminó el {numeric_date}. Podés ver y descargar todo, pero no cambiar nada.", { numeric_date: numericDate(until) }) : t("Vigente hasta el {numeric_date} inclusive.", { numeric_date: numericDate(until) })),
    support && h("p", { class: "muted" }, `${t("Para renovar o darla de baja, escribinos a")} `, h("a", { href: `mailto:${support}` }, support), "."));
}

export function rulesSection(content) {
  const fixed = [h("section", { class: "panel" }, h("h2", null, t("Lo que la app cuida siempre")), h("p", { class: "muted" }, t("No hay nada que configurar: vale para todas las sucursales.")), alwaysList()), unchecked()];
  if (!isOwner()) return replace(content, h("section", { class: "panel" }, h("h2", null, t("Lo que eligió la empresa")), h("p", { class: "muted" }, t("Lo define el dueño de la empresa y vale para todas las sucursales.")), chosenList()), fixed);

  const { fields, layout, validate, read } = ruleFields(rules());
  const form = createForm({ fields, layout, validate, submitLabel: t("Guardar reglas"), onSubmit: (values) => save(read(values)) });
  replace(content, h("section", { class: "panel is-reading" }, form.el),
    notice("info", t("Los valores iniciales siguen la ley alemana de jornada (ArbZG). Tu convenio puede pedir otra cosa, y la responsabilidad de cumplirlo es de tu empresa: revisalos con tu asesor laboral. Los turnos ya cargados no cambian.")), fixed);
}

const unchecked = () => h("section", { class: "panel" }, h("h2", null, t("Qué no revisa GastroScheduler")), h("p", { class: "muted" }, t("Si algo de esto vale en tu restaurante, tenés que controlarlo vos.")), uncheckedList());

const ACTIONS = {
  "absence.created": t("Cargó una ausencia"), "absence.updated": t("Cambió una ausencia"), "absence.deleted": t("Liberó un día"), "announcement.created": t("Envió un mensaje al equipo"), "announcement.deleted": t("Borró un mensaje al equipo"),
  "area.created": t("Creó un área"), "area.updated": t("Cambió un área"), "area.deleted": t("Eliminó un área"), "area.peaks_updated": t("Cambió las horas pico de un área"), "branch.demand_updated": t("Cambió cuánta gente hace falta"), "branch.hours_set": t("Cargó el horario de la semana"), "guide.applied": t("Configuró una sucursal con la guía"), "branch.created": t("Creó una sucursal"), "branch.updated": t("Cambió una sucursal"), "branch.deleted": t("Eliminó una sucursal"),
  "employee.exported": t("Descargó los datos de una persona"), "company.exported": t("Descargó los datos de la empresa"),
  "clock.updated": t("Cambió el fichaje de una sucursal"), "time.started": t("Marcó la entrada"), "time.break_started": t("Empezó una pausa"), "time.break_ended": t("Terminó una pausa"), "time.ended": t("Marcó la salida"), "time.created": t("Cargó horas a mano"), "time.updated": t("Revisó o corrigió horas"),
  "cover.asked": t("Buscó quién cubra un turno"), "cover.answered": t("Contestó si puede cubrir"), "cover.confirmed": t("Confirmó quién cubre un turno"), "cover.cancelled": t("Dejó de buscar quién cubra"),
  "company.created": t("Creó la empresa"), "company.updated": t("Cambió el nombre de la empresa"), "company.settings_updated": t("Cambió los ajustes de la empresa"), "day_settings.updated": t("Cambió el horario de un día"), "email.changed": t("Cambió su correo"),
  "employee.created": t("Sumó a una persona"), "employee.updated": t("Cambió los datos de una persona"), "employee.bonuses_updated": t("Cambió los bonos de una persona"), "employee.erased": t("Eliminó a una persona"), "employee.invited": t("Dio acceso a la app"), "employee.login_changed": t("Cambió el correo de un acceso"), "employee.access_removed": t("Quitó un acceso a la app"), "employee.role_added": t("Dio un puesto"), "employee.role_removed": t("Quitó un puesto"),
  "invitation.accepted": t("Aceptó su invitación"), "manager.created": t("Creó un encargado"), "manager.updated": t("Cambió un encargado"), "manager.deleted": t("Eliminó un encargado"), "manager.password_reset": t("Dio una contraseña nueva a un encargado"), "password.changed": t("Cambió su contraseña"), "password.reset": t("Recuperó su contraseña"),
  "request.created": t("Pidió días"), "request.cancelled": t("Canceló un pedido"), "request.approved": t("Aprobó un pedido"), "request.rejected": t("No aprobó un pedido"), "role.created": t("Creó un puesto"), "role.updated": t("Cambió un puesto"), "role.deleted": t("Eliminó un puesto"),
  "schedule.generated": t("Generó una semana"), "schedule.published": t("Publicó una semana"), "schedule.restored": t("Volvió a lo publicado"), "shift.created": t("Agregó un turno"), "shift.updated": t("Cambió un turno"), "shift.deleted": t("Borró un turno"), "shift.swapped": t("Intercambió un turno"),
  "subscription.updated": t("Cambió la suscripción"), "owner.created": t("Creó la cuenta del dueño"), "support.activity_read": t("Consultó este registro"), "support.exported": t("Descargó los datos a pedido de la empresa"), "company.suspended": t("Suspendió la cuenta"), "company.reactivated": t("Reactivó la cuenta"),
};
const FIELDS = {
  name: t("nombre"), pay_type: t("forma de pago"), hourly_wage: t("valor hora"), monthly_salary: t("sueldo"), monthly_hours: t("horas de contrato"), branch_id: t("sucursal"), is_active: t("estado"), is_minor: t("edad"), preferred_role_id: t("puesto preferido"), preferred_days: t("días que prefiere"), preferred_band: t("franja que prefiere"), management_mode: t("management"), is_management: t("management"), area_id: t("área"), minimum_staff: t("mínimo"), maximum_staff: t("máximo"), opening_time: t("apertura"), closing_time: t("cierre"), address: t("dirección"), note: t("nota"), lock_reason: t("motivo"),
  time_zone: t("zona horaria"), currency: t("moneda"), min_shift_minutes: t("turno más corto"), max_shift_minutes: t("turno más largo"), min_rest_minutes: t("descanso"), max_days_per_week: t("días por semana"), max_week_minutes: t("horas por semana"), notice_days: t("aviso previo"), breaks_paid: t("pausas"), retention_months: t("plazo de borrado"),
};
const ACTORS = { owner: t("Dueño"), manager: t("Encargado"), employee: t("Equipo"), support: t("Soporte") };
const PAGE = 50;

/** What the entry says besides its name. The names of people are not kept in the log: only their number. */
function detailOf({ action, entity_id: id, data }) {
  const parts = [];
  if (/^(absence|employee|request|invitation|time)\./.test(action) && id) parts.push(nameOf(id));
  if (/^cover\./.test(action) && data.employee_id) parts.push(nameOf(data.employee_id));
  if (action === "time.created" || action === "time.updated") parts.push(timesOf(data));
  if (action === "clock.updated") parts.push(data.enabled ? t("activado") : t("apagado"));
  if (action === "cover.asked") parts.push(tn(data.asked, "{n} persona", "{n} personas"));
  if (/^shift\./.test(action)) { const shift = data.after ?? data.before; if (shift) parts.push(nameOf(shift.employee_id), t("{short_date}, {start} a {end}", { short_date: shortDate(shift.start.slice(0, 10)), start: shift.start.slice(11, 16), end: shift.end.slice(11, 16) })); }
  if (data.week_start) parts.push(t("semana del {numeric_date}", { numeric_date: numericDate(data.week_start) }));
  if (data.number) parts.push(t("versión {number}", { number: data.number }));
  if (data.date) parts.push(numericDate(data.date));
  if (data.dates) parts.push(data.dates.length === 1 ? numericDate(data.dates[0]) : t("{n} días, entre el {numeric_date} y el {numeric_date2}", { n: data.dates.length, numeric_date: numericDate(data.dates[0]), numeric_date2: numericDate(data.dates.at(-1)) }));
  const fields = data.fields ?? (action === "company.settings_updated" ? Object.keys(data.after ?? {}) : []);
  if (fields.length > 0) parts.push(list(fields.map((field) => FIELDS[field] ?? field)));
  if (data.accepted_errors > 0) parts.push(tn(data.accepted_errors, "con {n} conflicto aceptado", "con {n} conflictos aceptados"));
  if (data.shifts_deleted > 0) parts.push(`${tn(data.shifts_deleted, "{n} turno borrado", "{n} turnos borrados")}`);
  return parts.filter(Boolean).join(", ");
}
/** "10:00 a 18:00, antes 10:15 a 18:00" */
function timesOf({ before, after }) {
  const write = ({ start, end }) => t("{start} a {end}", { start: start.slice(11, 16), end: end?.slice(11, 16) ?? "…" });
  if (!after) return null;
  const changed = before && write(before) !== write(after);
  return `${shortDate(after.start.slice(0, 10))}, ${write(after)}${changed ? t(", antes {write}", { write: write(before) }) : ""}${after.review === "rejected" ? t(", no aprobadas") : ""}`;
}
const nameOf = (id) => store.pulse?.data && [...store.pulse.data.employees, ...store.pulse.data.former].find((person) => person.id === id)?.name || t("persona n.º {id}", { id });

export function auditSection(content, { signal }) {
  const load = createLoader(content, { signal, rows: 8 });
  load((abort) => get(`/audit/?limit=${PAGE}`, { signal: abort }), (first) => {
    if (first.length === 0) return replace(content, emptyState({ title: t("Todavía no hay actividad"), text: t("Acá queda anotado quién cambió qué.") }));
    const body = h("tbody");
    const add = (entries) => body.append(...entries.map((entry) => h("tr", null,
      h("td", { class: "nowrap", "data-label": t("Cuándo") }, momentText(entry.created_at)),
      h("th", { scope: "row" }, ACTIONS[entry.action] ?? entry.action, h("span", { class: "cell-sub" }, detailOf(entry))),
      h("td", { "data-label": t("Quién") }, entry.account?.email ?? ACTORS[entry.actor] ?? entry.actor, entry.account && h("span", { class: "cell-sub" }, ACTORS[entry.actor])))));
    let shown = first.length;
    const more = button(t("Ver más"), { onClick: () => once(more, async () => {
      const next = await get(`/audit/?skip=${shown}&limit=${PAGE}`);
      shown += next.length;
      add(next);
      more.hidden = next.length < PAGE;
    }) });
    more.hidden = first.length < PAGE;
    add(first);
    replace(content, h("div", { class: "table-wrap" }, h("table", { class: "list-table audit-table" }, h("caption", { class: "sr-only" }, t("Registro de actividad")),
      h("thead", null, h("tr", null, [t("Cuándo"), t("Qué"), t("Quién")].map((text) => h("th", { scope: "col" }, text)))), body)), h("div", null, more));
  });
}
