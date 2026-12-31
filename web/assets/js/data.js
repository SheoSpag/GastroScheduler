// What the screens read from the API, and the week worked out from it. Every figure of the app comes from here.
import { get, listAll } from "./api.js";
import { NO_AREA, styleAreas } from "./area-style.js";
import { DAY_MINUTES, addDays, clock, diffDays, mondayOf, now, today } from "./dates.js";
import { byName, fold, num } from "./format.js";
import { analyseWeek, merge, openIntervals, paidHours, rulesFor, weeklyHours } from "./hours.js";
import { inside, t } from "./i18n.js";
import { costsOf, hourBase } from "./pay.js";
import { knownAfter, knownUntil, share } from "./recent.js";
import { lockText } from "./views/week-parts.js";

/** The API gives up to 62 days of shifts at a time. */
const MAX_DAYS = 62;

/** What the bell reads. A screen that asks for the same shares its answer. */
export const sinceMonday = () => addDays(mondayOf(today()), -1);

/** `since`: the first day of the absences. Those that are still to come are always there; the history can be years long. */
export async function fetchBranch(branchId, signal, { since = today() } = {}) {
  const from = since < today() ? since : today();
  const base = await share({ key: `/branch/${branchId}/base`, from, to: "9999", read: () => get(`/branch/${branchId}/base?since=${from}`), signal });
  const employees = [...base.employees].sort(byName);
  // `former` are not active: they only appear in the weeks they worked and in the list of the team.
  return { ...base, employees: employees.filter((person) => person.is_active), former: employees.filter((person) => !person.is_active) };
}

/** Of the days that another screen or the bell has just read, nothing is asked again. */
export async function fetchShifts(branchId, from, to, signal) {
  const key = `/branch/${branchId}/shifts`;
  const parts = [];
  for (let first = from, last; first <= to; first = addDays(last, 1)) {
    const start = first;
    const next = knownAfter(key, start);
    const end = knownUntil(key, start) ?? [addDays(start, MAX_DAYS - 1), next ? addDays(next, -1) : to].sort()[0];
    last = end < to ? end : to;
    const until = last;
    parts.push(share({ key, from: start, to: until, read: () => listAll(`${key}?from=${start}&to=${until}`), signal })
      .then((shifts) => shifts.filter((shift) => shift.date >= start && shift.date <= until)));
  }
  return (await Promise.all(parts)).flat();
}

/** The branch and its shifts for some weeks, plus the day before and the day after, which can overlap them. */
export async function fetchWeeks(branchId, monday, weeks, signal) {
  const [branch, shifts] = await Promise.all([fetchBranch(branchId, signal, { since: addDays(monday, -1) }), fetchShifts(branchId, addDays(monday, -1), addDays(monday, 7 * weeks), signal)]);
  return { ...branch, shifts };
}

/** The closest week with shifts, first after `monday` and then before it. Null if there is none within two months. */
export async function closestWeek(branchId, monday, signal) {
  const [next, previous] = await Promise.all([fetchShifts(branchId, addDays(monday, 7), addDays(monday, 6 + MAX_DAYS), signal), fetchShifts(branchId, addDays(monday, -MAX_DAYS), addDays(monday, -1), signal)]);
  const dates = next.length > 0 ? next.map((shift) => shift.date).sort() : previous.map((shift) => shift.date).sort().reverse();
  return dates.length > 0 ? mondayOf(dates[0]) : null;
}

/** What somebody would rather work as: management, if they are of it, or the role written in their preferences. Null if it is all the same. */
export function preferredRole(person, roles) {
  const own = person.role_ids.map((id) => roles.get(id)).filter(Boolean);
  const chosen = (list) => list.find((role) => role.id === person.preferred_role_id);
  const management = person.management_mode === "any" ? [] : own.filter((role) => role.is_management);
  return chosen(management) ?? management[0] ?? chosen(own) ?? (own.length === 1 ? own[0] : null);
}

const hoursOf = (item) => (item.end - item.start) / 60;

/** Everything about one week. `filter`: {areaId, roleId, query} narrows the people and the areas, not the data. */
export function buildModel(monday, data, { areaId = null, roleId = null, query = "" } = {}) {
  const sunday = addDays(monday, 6);
  const [before, after] = [addDays(monday, -1), addDays(monday, 7)];
  const shifts = data.shifts.filter((shift) => shift.date >= before && shift.date <= after);
  const analysis = analyseWeek(monday, { ...data, shifts });
  const styles = styleAreas(data.areas);
  const roles = new Map(data.roles.map((role) => [role.id, role]));
  const employees = new Map([...data.employees, ...data.former].map((person) => [person.id, person]));
  const locks = new Map(data.locks.filter((lock) => lock.locked_date >= monday && lock.locked_date <= sunday).map((lock) => [`${lock.employee_id}/${lock.locked_date}`, lock]));

  // Somebody who moved to another branch keeps their old shifts here. Who is not active only appears if they have one.
  const people = [...data.employees, ...data.former.filter((person) => analysis.placed.some((item) => item.shift.employee_id === person.id))];
  for (const { shift } of analysis.around) if (!employees.has(shift.employee_id)) {
    const gone = { id: shift.employee_id, name: t("Ya no está en la sucursal"), role_ids: [], monthly_hours: 0, is_active: false, gone: true };
    employees.set(gone.id, gone);
    if (analysis.placed.some((item) => item.shift.employee_id === gone.id)) people.push(gone);
  }

  const assigned = new Map();
  const byCell = new Map();
  for (const item of analysis.placed) {
    assigned.set(item.shift.employee_id, (assigned.get(item.shift.employee_id) ?? 0) + paidHours(item.end - item.start, employees.get(item.shift.employee_id)));
    const key = `${item.shift.employee_id}/${item.day}`;
    byCell.set(key, [...(byCell.get(key) ?? []), item]);
  }

  // Kitchen with kitchen, floor with floor: people follow the area of the role they prefer or of the first one, then the alphabet.
  const areaOrder = new Map([...data.areas].sort((a, b) => a.id - b.id).map((area, i) => [area.id, i]));
  const mainRole = (person) => preferredRole(person, roles) ?? roles.get(Math.min(...person.role_ids)) ?? null;
  const place = (person) => areaOrder.get(mainRole(person)?.area_id) ?? 999;
  people.sort((a, b) => place(a) - place(b) || byName(a, b));

  const wanted = fold(query.trim());
  const named = (person) => !wanted || fold(person.name).includes(wanted);
  const matches = (item) => (!areaId || item.areaId === areaId) && (!roleId || item.shift.role_id === roleId) && named(employees.get(item.shift.employee_id));
  const belongs = (person) => named(person)
    && ((!areaId && !roleId)
      || person.role_ids.some((id) => (!roleId || id === roleId) && (!areaId || roles.get(id)?.area_id === areaId))
      || analysis.placed.some((item) => item.shift.employee_id === person.id && matches(item)));

  const model = {
    monday, data, ...analysis, styles, roles, employees, locks, assigned, byCell, areaId, roleId, query, matches, mainRole,
    areas: areaId ? data.areas.filter((area) => area.id === areaId) : roleId ? data.areas.filter((area) => area.id === roles.get(roleId)?.area_id) : data.areas,
    people: people.filter(belongs),
    isFiltered: Boolean(areaId || roleId || wanted),
    styleOf: (id) => styles.get(id) ?? NO_AREA,
    toneOf: (person) => (styles.get(mainRole(person)?.area_id) ?? NO_AREA).tone,
    roleName: (id) => roles.get(id)?.name ?? t("Puesto borrado"),
    isClosed: (day) => Boolean(data.settings.find((item) => item.week_day === ((day % 7) + 7) % 7)?.is_closed),
    isEmpty: analysis.placed.length === 0,
    costs: costsOf(monday, analysis.placed, employees),
    today: today(),
  };
  model.problems = problemsOf(model);
  return model;
}

/** Minutes from Monday 00:00 of the week of the model. */
const minuteNow = (model) => { const moment = now(); return diffDays(model.monday, moment.date) * DAY_MINUTES + moment.minutes; };

/** Shifts that broke a rule after being saved: a day blocked later, new opening hours, a role taken away. What was already worked is only a record, as for the server. */
function problemsOf(model) {
  const problems = new Map();
  const moment = minuteNow(model);
  const add = (item, text) => problems.set(item.shift.id, [...(problems.get(item.shift.id) ?? []), text]);
  const openings = new Map(model.data.areas.map((area) => [area.id, merge(openIntervals(area, model.data.settings, [-1, 0, 1, 2, 3, 4, 5, 6, 7]).map((item) => [item.start, item.end]))]));
  for (const item of model.placed) {
    if (item.end <= moment) continue;
    const person = model.employees.get(item.shift.employee_id);
    const longest = rulesFor(person).max_shift_minutes;
    if (item.end - item.start > longest) add(item, t("dura más de {longest} horas", { longest: num(longest / 60) }));
    if (person.is_minor && (item.start < item.day * DAY_MINUTES + 6 * 60 || item.end > item.day * DAY_MINUTES + 22 * 60)) add(item, t("con 16 o 17 años solo se puede trabajar entre las 6 y las 22"));
    const lock = model.locks.get(`${person.id}/${item.shift.date}`);
    if (lock) add(item, t("tiene el día bloqueado: {lock}", { lock: inside(lockText(lock.lock_reason)) }));
    if (model.isClosed(item.day)) add(item, t("la sucursal está cerrada ese día"));
    else if (item.areaId && !openings.get(item.areaId)?.some(([start, end]) => start <= item.start && end >= item.end)) add(item, t("queda fuera del horario del área"));
    if (!person.gone && !person.is_active) add(item, t("la persona ya no está activa"));
    else if (!person.gone && !person.role_ids.includes(item.shift.role_id)) add(item, t("ya no tiene el puesto {role}", { role: model.roleName(item.shift.role_id) }));
  }
  const byPerson = new Map();
  for (const item of [...model.around].sort((a, b) => a.start - b.start)) {
    const previous = byPerson.get(item.shift.employee_id);
    const rest = rulesFor(model.employees.get(item.shift.employee_id)).min_rest_minutes;
    if (previous && item.start - previous.end < rest) {
      // Both of them, as the server does: either can be moved.
      if (item.end > moment && item.day >= 0 && item.day < 7) add(item, t("no llega a descansar {rest} horas desde el turno anterior, que termina a las {clock}", { rest: num(rest / 60), clock: clock(previous.end) }));
      if (previous.end > moment && previous.day >= 0 && previous.day < 7) add(previous, t("no llega a descansar {rest} horas hasta el turno siguiente, que empieza a las {clock}", { rest: num(rest / 60), clock: clock(item.start) }));
    }
    byPerson.set(item.shift.employee_id, item);
  }
  return problems;
}

/** What a shift costs, with its bonuses, or null when it is not known what that person earns. */
export function costOf(model, item) {
  const cost = model.costs.items.get(item.shift.id);
  return cost ? cost.base + cost.bonus : null;
}

/** The figures of a week, for the people and areas that the model shows. Of who moved to another branch, neither the contract nor the wage is known here. */
export function metricsOf(model) {
  const items = model.placed.filter(model.matches);
  const cells = model.areas.flatMap((area) => model.coverage.get(area.id));
  const required = cells.reduce((sum, cell) => sum + cell.required, 0);
  const missing = cells.reduce((sum, cell) => sum + cell.missing, 0);
  const personOf = (item) => model.employees.get(item.shift.employee_id);
  const paid = (item) => paidHours(item.end - item.start, personOf(item));
  const priced = items.filter((item) => costOf(model, item) !== null);
  const hours = items.reduce((sum, item) => sum + hoursOf(item), 0);
  const pricedHours = priced.reduce((sum, item) => sum + paid(item), 0);
  const worked = priced.reduce((sum, item) => sum + costOf(model, item), 0);
  // The salaries of who did not work belong to no area, so they only appear when all of them are looked at.
  const unassigned = model.areaId || model.roleId ? 0 : model.people.reduce((sum, person) => sum + (model.costs.unassigned.get(person.id) ?? 0), 0);
  const people = new Set(items.map((item) => item.shift.employee_id));
  const contracted = model.people.filter((person) => person.is_active).reduce((sum, person) => sum + weeklyHours(person.monthly_hours), 0);
  const gone = items.filter((item) => model.employees.get(item.shift.employee_id).gone);
  return {
    hours, cost: worked + unassigned, unassigned, pricedHours, required, missing, people: people.size, shifts: items.length,
    shortDays: new Set(model.areas.flatMap((area) => model.coverage.get(area.id).flatMap((cell, day) => (cell.missing > 0 ? [day] : [])))).size,
    coverage: required > 0 ? 1 - missing / required : null,
    unpriced: new Set(items.filter((item) => !priced.includes(item) && !gone.includes(item)).map((item) => item.shift.employee_id)).size,
    gone: new Set(gone.map((item) => item.shift.employee_id)).size,
    // Percentages of an hour whose value is not known: a salary without hours of contract.
    baseless: new Set(priced.map(personOf).filter((person) => hourBase(person) === null && person.bonuses.some((bonus) => bonus.kind === "percent")).map((person) => person.id)).size,
    costPerHour: pricedHours > 0 ? worked / pricedHours : null,
    average: people.size > 0 ? hours / people.size : null,
    contracted,
    use: contracted > 0 ? items.filter((item) => !gone.includes(item)).reduce((sum, item) => sum + paid(item), 0) / contracted : null,
    over: model.people.reduce((sum, person) => sum + overContract(model, person), 0),
  };
}

export const overContract = (model, person) => (person.gone ? 0 : Math.max(0, (model.assigned.get(person.id) ?? 0) - weeklyHours(person.monthly_hours)));

/** Where a shift is in time: {id, text, kind, icon}. */
export function stageOf(model, item) {
  if (model.problems.has(item.shift.id)) return { id: "problem", text: t("Con conflicto"), kind: "bad", icon: "alert" };
  const minutes = minuteNow(model);
  if (item.end <= minutes) return { id: "done", text: t("Terminado"), kind: "plain", icon: "check" };
  if (item.start <= minutes) return { id: "now", text: t("En curso"), kind: "good", icon: "clock" };
  return { id: "next", text: t("Programado"), kind: "info", icon: "calendar" };
}
