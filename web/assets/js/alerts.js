// What deserves attention in a week, worked out from the saved data. The panel, the bell and the planner share it.
import { DAYS_SHORT, mondayOf, numericDate, shortDate, weekLabel } from "./dates.js";
import { hours, list, plural } from "./format.js";
import { weeklyHours } from "./hours.js";
import { overContract } from "./data.js";
import { link } from "./router.js";

export const ALERT_KINDS = {
  cover: { label: "Turnos que alguien tiene que cubrir", hint: "Alguien no viene: quién contestó que puede, o que todavía falta.", icon: "team" },
  request: { label: "Pedidos del equipo", hint: "Alguien pidió vacaciones o un día libre y espera respuesta.", icon: "calendar" },
  time: { label: "Horas por aprobar", hint: "Alguien marcó sin que se pudiera comprobar, o se olvidó de la salida.", icon: "clock" },
  publish: { label: "Semana sin publicar", hint: "Tiene turnos, pero el equipo todavía no los ve.", icon: "publish" },
  coverage: { label: "Horas sin cubrir", hint: "Un área tiene menos gente que su mínimo.", icon: "alert" },
  conflict: { label: "Turnos con conflicto", hint: "El día quedó bloqueado o cerrado, falta descanso o la persona perdió el puesto.", icon: "alert" },
  contract: { label: "Horas sobre el contrato", hint: "Alguien tiene más horas que las de su contrato en la semana.", icon: "clock" },
  role: { label: "Personas sin puesto", hint: "No reciben turnos hasta que les asignes uno.", icon: "user" },
  empty: { label: "Semana sin turnos", hint: "Todavía no se generó ni se cargó.", icon: "calendar" },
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

  if (model.isEmpty) add("empty", "warn", monday, "La semana no tiene turnos", weekLabel(monday), link("/planificador", { semana: monday }));
  else for (const area of data.areas) {
    const cells = model.coverage.get(area.id);
    const missing = cells.reduce((sum, cell) => sum + cell.missing, 0);
    if (missing > 0) add("coverage", data.roles.some((role) => role.area_id === area.id && role.is_management) ? "warn" : "bad", `${monday}/${area.id}/${Math.round(missing * 10)}`, `${area.name}: faltan ${hours(missing)}`, `Queda por debajo del mínimo el ${list(cells.flatMap((cell, day) => (cell.missing > 0 ? [DAYS_SHORT[day]] : [])))}.`, week({ area: area.id }));
  }
  for (const item of model.placed) {
    const problems = model.problems.get(item.shift.id);
    if (problems) add("conflict", "bad", item.shift.id, `${model.employees.get(item.shift.employee_id).name}, ${shortDate(item.shift.date)}`, `El turno tiene un conflicto: ${problems.join("; ")}.`, week({ turno: item.shift.id }));
  }
  for (const person of data.employees) {
    const over = overContract(model, person);
    if (over > 0.05) add("contract", "warn", `${monday}/${person.id}/${Math.round(over * 10)}`, `${person.name} pasa su contrato por ${hours(over)}`, `Tiene ${hours(model.assigned.get(person.id))} y su contrato es de ${hours(weeklyHours(person.monthly_hours))} por semana.`, link("/equipo/persona", { id: person.id }));
  }
  const idle = data.employees.filter((person) => person.role_ids.length === 0);
  if (idle.length > 0 && data.roles.length > 0) add("role", "warn", idle.map((person) => person.id).join("-"), `${plural(idle.length, "persona", "personas")} sin puesto`, `${list(idle.slice(0, 3).map((person) => person.name))}${idle.length > 3 ? " y otras" : ""}: no reciben turnos.`, link("/equipo", { estado: "sin-puesto" }));
  return alerts.sort((a, b) => (a.level === b.level ? 0 : a.level === "bad" ? -1 : 1));
}

/** One for each request without an answer. */
export const requestAlerts = (requests) => requests.map((request) => ({
  id: `request/${request.id}`, kind: "request", level: "warn", icon: ALERT_KINDS.request.icon, title: `${request.employee.name} pide ${request.kind === "vacation" ? "vacaciones" : "días libres"}`,
  text: request.first_date === request.last_date ? numericDate(request.first_date) : `${numericDate(request.first_date)} al ${numericDate(request.last_date)}`, href: link("/disponibilidad", { ver: "pedidos" }),
}));

/** One for each shift that somebody is being looked for. It is new again when somebody else can. */
export const coverAlerts = (covers) => covers.filter((request) => request.status === "open").map((request) => {
  const able = request.answers.filter((item) => item.answer === "yes");
  return {
    id: `cover/${request.id}/${able.length}`, kind: "cover", level: able.length > 0 ? "warn" : "bad", icon: ALERT_KINDS.cover.icon,
    title: able.length > 0 ? `${list(able.map((item) => item.name))}: ${able.length === 1 ? "puede" : "pueden"} cubrir` : "Todavía nadie dijo que puede cubrir",
    text: `${request.area_name}, ${shortDate(request.date)} de ${request.start_date_time.slice(11, 16)} a ${request.end_date_time.slice(11, 16)}`, href: link("/semana", { semana: mondayOf(request.date), cubrir: request.shift_id }),
  };
});

export const hoursAlert = (waiting) => (waiting === 0 ? [] : [{
  id: `time/${waiting}`, kind: "time", level: "warn", icon: ALERT_KINDS.time.icon, title: `${plural(waiting, "fichada espera", "fichadas esperan")} tu aprobación`, text: "Hasta que las apruebes figuran como pendientes.", href: link("/horas"),
}]);

export const unpublishedAlert = (monday) => ({ id: `publish/${monday}`, kind: "publish", level: "warn", icon: ALERT_KINDS.publish.icon, title: "La semana no está publicada", text: "El equipo todavía no ve estos turnos.", href: link("/semana", { semana: monday }) });
