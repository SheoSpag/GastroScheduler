// What deserves attention in a week, worked out from the saved data. The panel, the bell and the planner share it.
import { DAYS_SHORT, mondayOf, numericDate, shortDate, weekLabel } from "./dates.js";
import { hours, list } from "./format.js";
import { weeklyHours } from "./hours.js";
import { overContract } from "./data.js";
import { t, tn } from "./i18n.js";
import { link } from "./router.js";

export const ALERT_KINDS = {
  cover: { label: t("Turnos que alguien tiene que cubrir"), hint: t("Alguien no viene: quién contestó que puede, o que todavía falta."), icon: "team" },
  request: { label: t("Pedidos del equipo"), hint: t("Alguien pidió vacaciones o un día libre y espera respuesta."), icon: "calendar" },
  time: { label: t("Horas por aprobar"), hint: t("Alguien marcó sin que se pudiera comprobar, o se olvidó de la salida."), icon: "clock" },
  publish: { label: t("Semana sin publicar"), hint: t("Tiene turnos, pero el equipo todavía no los ve."), icon: "publish" },
  coverage: { label: t("Horas sin cubrir"), hint: t("Un área tiene menos gente que su mínimo."), icon: "alert" },
  conflict: { label: t("Turnos con conflicto"), hint: t("El día quedó bloqueado o cerrado, falta descanso o la persona perdió el puesto."), icon: "alert" },
  contract: { label: t("Horas sobre el contrato"), hint: t("Alguien tiene más horas que las de su contrato en la semana."), icon: "clock" },
  role: { label: t("Personas sin puesto"), hint: t("No reciben turnos hasta que les asignes uno."), icon: "user" },
  empty: { label: t("Semana sin turnos"), hint: t("Todavía no se generó ni se cargó."), icon: "calendar" },
};

const KEY = "gs-alerts-off";
/** Kinds that were turned off on this device. */
export function mutedKinds() {
  try { return new Set(JSON.parse(localStorage.getItem(KEY) ?? "[]")); } catch { return new Set(); }
}
export function muteKind(kind, off) {
  const muted = mutedKinds();
  if (off) muted.add(kind); else muted.delete(kind);
  try { localStorage.setItem(KEY, JSON.stringify([...muted])); } catch { /* private mode: nothing is remembered */ }
}

/** [{id, kind, level: bad | warn, title, text, href}], the most urgent first. */
export function alertsOf(model) {
  const { monday, data } = model;
  const alerts = [];
  const add = (kind, level, key, title, text, href) => alerts.push({ id: `${kind}/${key}`, kind, level, title, text, href, icon: ALERT_KINDS[kind].icon });
  const week = (params) => link("/semana", { semana: monday, ...params });

  if (model.isEmpty) add("empty", "warn", monday, t("La semana no tiene turnos"), weekLabel(monday), link("/planificador", { semana: monday }));
  else for (const area of data.areas) {
    const cells = model.coverage.get(area.id);
    const missing = cells.reduce((sum, cell) => sum + cell.missing, 0);
    if (missing > 0) add("coverage", data.roles.some((role) => role.area_id === area.id && role.is_management) ? "warn" : "bad", `${monday}/${area.id}/${Math.round(missing * 10)}`, t("{name}: faltan {hours}", { name: area.name, hours: hours(missing) }), t("Queda por debajo del mínimo el {cells}.", { cells: list(cells.flatMap((cell, day) => (cell.missing > 0 ? [DAYS_SHORT[day]] : []))) }), week({ area: area.id }));
  }
  for (const item of model.placed) {
    const problems = model.problems.get(item.shift.id);
    if (problems) add("conflict", "bad", item.shift.id, `${model.employees.get(item.shift.employee_id).name}, ${shortDate(item.shift.date)}`, t("El turno tiene un conflicto: {problems}.", { problems: problems.join("; ") }), week({ turno: item.shift.id }));
  }
  for (const person of data.employees) {
    const over = overContract(model, person);
    if (over > 0.05) add("contract", "warn", `${monday}/${person.id}/${Math.round(over * 10)}`, t("{name} pasa su contrato por {hours}", { name: person.name, hours: hours(over) }), t("Tiene {hours} y su contrato es de {hours2} por semana.", { hours: hours(model.assigned.get(person.id)), hours2: hours(weeklyHours(person.monthly_hours)) }), link("/equipo/persona", { id: person.id }));
  }
  const idle = data.employees.filter((person) => person.role_ids.length === 0);
  if (idle.length > 0 && data.roles.length > 0) add("role", "warn", idle.map((person) => person.id).join("-"), tn(idle.length, "{n} persona sin puesto", "{n} personas sin puesto"), (idle.length > 3 ? t("{idle} y otras: no reciben turnos.", { idle: list(idle.slice(0, 3).map((person) => person.name)) }) : t("{idle}: no reciben turnos.", { idle: list(idle.slice(0, 3).map((person) => person.name)) })), link("/equipo", { estado: "sin-puesto" }));
  return alerts.sort((a, b) => (a.level === b.level ? 0 : a.level === "bad" ? -1 : 1));
}

/** One for each request without an answer. */
export const requestAlerts = (requests) => requests.map((request) => ({
  id: `request/${request.id}`, kind: "request", level: "warn", icon: ALERT_KINDS.request.icon, title: (request.kind === "vacation" ? t("{name} pide vacaciones", { name: request.employee.name }) : t("{name} pide días libres", { name: request.employee.name })),
  text: request.first_date === request.last_date ? numericDate(request.first_date) : t("{numeric_date} al {numeric_date2}", { numeric_date: numericDate(request.first_date), numeric_date2: numericDate(request.last_date) }), href: link("/disponibilidad", { ver: "pedidos" }),
}));

/** One for each shift that somebody is being looked for. It is new again when somebody else can. */
export const coverAlerts = (covers) => covers.filter((request) => request.status === "open").map((request) => {
  const able = request.answers.filter((item) => item.answer === "yes");
  return {
    id: `cover/${request.id}/${able.length}`, kind: "cover", level: able.length > 0 ? "warn" : "bad", icon: ALERT_KINDS.cover.icon,
    title: able.length > 0 ? (able.length === 1 ? t("{able}: puede cubrir", { able: list(able.map((item) => item.name)) }) : t("{able}: pueden cubrir", { able: list(able.map((item) => item.name)) })) : t("Todavía nadie dijo que puede cubrir"),
    text: t("{area_name}, {short_date} de {start_date_time} a {end_date_time}", { area_name: request.area_name, short_date: shortDate(request.date), start_date_time: request.start_date_time.slice(11, 16), end_date_time: request.end_date_time.slice(11, 16) }), href: link("/semana", { semana: mondayOf(request.date), cubrir: request.shift_id }),
  };
});

export const hoursAlert = (waiting) => (waiting === 0 ? [] : [{
  id: `time/${waiting}`, kind: "time", level: "warn", icon: ALERT_KINDS.time.icon, title: tn(waiting, "{n} fichada espera tu aprobación", "{n} fichadas esperan tu aprobación"), text: t("Hasta que las apruebes figuran como pendientes."), href: link("/horas"),
}]);

export const unpublishedAlert = (monday) => ({ id: `publish/${monday}`, kind: "publish", level: "warn", icon: ALERT_KINDS.publish.icon, title: t("La semana no está publicada"), text: t("El equipo todavía no ve estos turnos."), href: link("/semana", { semana: monday }) });
