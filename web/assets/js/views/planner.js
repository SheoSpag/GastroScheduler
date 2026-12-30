// Planificador: elegir la semana, revisar si el equipo alcanza, generar y mirar el resultado.
// The server saves what it generates, so the review comes before and the way to undo it comes after.
import { del } from "../api.js";
import { alertsOf } from "../alerts.js";
import { buildModel, fetchWeeks, metricsOf } from "../data.js";
import { DAYS, addDays, diffDays, isIsoDate, mondayOf, today, weekLabel, weekLabelLong } from "../dates.js";
import { confirmDialog } from "../dialogs.js";
import { h, replace } from "../dom.js";
import { hours, list, moneyWhole, num, percent, plural, sentence } from "../format.js";
import { openIntervals, paidHours, peaksOf, rules, weeklyHours } from "../hours.js";
import { icon } from "../icons.js";
import { link, rewrite } from "../router.js";
import { alertRow } from "../shell.js";
import { isOwner, store } from "../store.js";
import { areaMark, button, createLoader, linkButton, metric, pageHead, status, toast, weekPicker } from "../ui.js";
import { costGaps, withoutBranch } from "./common.js";
import { isManagement } from "./area-dialogs.js";
import { isUnset } from "./demand.js";
import { areaKey, miniWeek } from "./mini-week.js";
import { ruleList, uncheckedList } from "./rules.js";
import { askGenerate, countsOf, generationPanel, isGenerating, onGenerationChange } from "./week-generate.js";
import { LOCK_TEXT, dateOf } from "./week-parts.js";

const WEEKS = 6;
const WEEK = [0, 1, 2, 3, 4, 5, 6];

export function mount(main, { params, signal }) {
  const branchId = store.branchId;
  if (!branchId) { replace(main, withoutBranch("Planificador")); return null; }

  const current = mondayOf(today());
  const read = (next) => (isIsoDate(next.semana) ? mondayOf(next.semana) : store.week?.monday ?? current);
  let monday = null;
  let first = null;
  let data = null;
  let model = null;

  const picker = h("div");
  const body = h("div");
  const load = createLoader(body, { signal, rows: 8 });
  replace(main, pageHead("Planificador", { lead: "Arma los turnos de una semana entera para cubrir la gente que pedís a cada hora, con la menor cantidad de horas. Primero revisá los datos; después generá." }), body);

  const reload = (quiet = true) => load((abort) => fetchWeeks(branchId, first, WEEKS, abort), (result) => { data = result; draw(); }, { quiet });

  function apply(week, push = false) {
    monday = week;
    store.week = { monday, day: store.week?.monday === monday ? store.week.day : 0 };
    rewrite("/planificador", { sucursal: isOwner() && store.branches.length > 1 ? branchId : null, semana: monday }, { push });
    const offset = diffDays(current, monday) / 7;
    const start = offset >= 0 && offset < WEEKS ? current : monday;
    if (start !== first) { first = start; reload(Boolean(data)); } else if (data) draw();
  }

  function draw() {
    const key = document.activeElement?.dataset?.focusKey;
    model = buildModel(monday, data);
    const review = reviewOf(model);
    const blocked = review.some((item) => item.kind === "bad" && item.stops);
    replace(picker, weekPicker(monday, (next) => apply(next, true)));
    replace(body, h("div", { class: "steps" }, weekStep(), reviewStep(review), goStep(review, blocked), !model.isEmpty && resultStep()));
    if (key) main.querySelector(`[data-focus-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
  }

  const step = (number, title, extra, content, state) => h("section", { class: ["step", state && `is-${state}`] },
    h("span", { class: "step-num", "aria-hidden": "true" }, state === "ok" ? icon("check", 16) : number), h("div", null, h("div", { class: "step-head" }, h("h2", null, title), extra), content));

  function weekStep() {
    return step(1, "Elegí la semana", picker, h("div", { class: "week-cards", role: "group", "aria-label": "Próximas semanas" }, Array.from({ length: WEEKS }, (_, i) => {
      const week = addDays(first, 7 * i);
      const one = week === monday ? model : buildModel(week, data);
      const { shifts, missing } = metricsOf(one);
      return h("button", { type: "button", class: "week-card", "aria-pressed": week === monday, data: { focusKey: `week-${week}` }, on: { click: () => week !== monday && apply(week, true) } },
        h("strong", null, week === current ? "Esta semana" : weekLabel(week)), week === current && h("span", null, weekLabel(week)),
        isGenerating(branchId, week) ? h("span", null, "Generando…") : one.isEmpty ? h("span", null, "Sin turnos") : h("span", null, plural(shifts, "turno", "turnos")),
        !one.isEmpty && missing > 0 && h("span", { class: "is-bad" }, `Faltan ${hours(missing)}`));
    })), "ok");
  }

  function reviewStep(review) {
    const bad = review.filter((item) => item.kind === "bad").length;
    const warn = review.filter((item) => item.kind === "warn").length;
    const summary = bad > 0 ? status("bad", plural(bad, "problema", "problemas"), "alert") : warn > 0 ? status("warn", plural(warn, "punto para mirar", "puntos para mirar"), "alert") : status("good", "Todo en orden", "check");
    const plan = planOf(model);
    return step(2, "Revisá los datos", summary, h("div", { class: "stack-l" },
      h("ul", { class: "checks" }, review.map((item) => h("li", { class: `is-${item.kind}` }, icon({ good: "check", info: "info" }[item.kind] ?? "alert", 20), h("div", null, h("strong", null, item.title), item.text && h("p", { class: "muted" }, item.text)), item.href && h("a", { href: item.href }, item.action)))),
      plan.length > 0 && h("div", { class: "gap-scroll", tabIndex: 0, role: "region", "aria-label": "Horas que pide cada área" }, h("table", { class: "mini-table plan-table" }, h("caption", { class: "sr-only" }, "Horas que pide cada área y horas que puede dar el equipo"),
        h("thead", null, h("tr", null, h("th", { scope: "col" }, "Área"), ["Personas", "Horas que pide", "Horas disponibles"].map((text) => h("th", { scope: "col", class: "num" }, text)))),
        h("tbody", null, plan.map(({ area, people, needed, available }) => h("tr", null,
          h("th", { scope: "row" }, h("a", { class: "row-link area-name", href: link("/areas/detalle", { id: area.id }) }, areaMark(model.styleOf(area.id)), area.name)),
          h("td", { class: "num" }, people.length), h("td", { class: "num" }, hours(needed)), h("td", { class: ["num", available < needed && (isManagement(area, model.data.roles) ? "text-warn" : "text-bad")] }, hours(available)))))),
        h("p", { class: "muted small" }, "Lo que pide es la gente que hace falta a cada hora, por las horas que abre. Lo disponible son las horas de contrato, sin los días bloqueados. Quien tiene puestos en dos áreas cuenta en las dos.")),
      model.data.areas.length > 0 && h("div", { class: "actions" }, linkButton("Cuánta gente hace falta por hora", link("/planificador/demanda")))), bad > 0 ? "stop" : warn > 0 ? null : "ok");
  }

  function goStep(review, blocked) {
    const running = isGenerating(branchId, monday);
    const { count, pinned } = countsOf(model);
    const generate = button(count > 0 ? "Generar de nuevo" : pinned > 0 ? "Completar la semana" : "Generar y guardar", { kind: "primary", iconName: "wand", class: "btn-l", disabled: blocked, "aria-disabled": running, "data-focus-key": "generate", onClick: () => askGenerate({ branchId, monday, count, pinned }) });
    return step(3, `Generá la semana del ${weekLabelLong(monday)}`, null, h("div", { class: "stack-l" },
      generationPanel({ branchId, monday, model, reload }),
      h("div", { class: "step-go" }, generate, h("p", { class: "muted grow" }, blocked ? "Resolvé los problemas marcados para poder generar." : count > 0 ? `Reemplaza ${count === 1 ? "el turno que no está fijo" : `los ${count} turnos que no están fijos`}${pinned > 0 ? ` y arma la semana alrededor de ${pinned === 1 ? "el que fijaste" : `los ${pinned} que fijaste`}` : ""}. Antes te pide confirmación.` : `${pinned > 0 ? `${pinned === 1 ? "El turno que fijaste queda" : `Los ${pinned} turnos que fijaste quedan`} donde ${pinned === 1 ? "está" : "están"}. ` : ""}Es un borrador: el equipo no lo ve hasta que lo publiques.`)),
      h("details", { class: "fold" }, h("summary", null, "Reglas que siempre se cumplen, y qué no se revisa"), ruleList(), uncheckedList())), null);
  }

  function resultStep() {
    const totals = metricsOf(model);
    const alerts = alertsOf(model).filter((alert) => alert.kind !== "role");
    const entry = store.generations.get(`${branchId}/${monday}`);
    const fresh = entry?.state === "done" && !entry.replaceExisting;
    return step(4, "Mirá cómo quedó", h("div", { class: "actions" }, fresh && generatedIn(entry).length > 0 && button("Descartar lo generado", { kind: "quiet-danger", iconName: "trash", onClick: () => discard(entry) }), linkButton("Revisar y publicar en Turnos", link("/semana", { semana: monday }), "primary")), h("div", { class: "stack-l" },
      h("div", { class: "metrics is-flat" }, metric({ label: "Cobertura del mínimo", value: totals.coverage === null ? "–" : percent(totals.coverage) }), metric({ label: "Turnos", value: num(totals.shifts), note: `Para ${plural(totals.people, "persona", "personas")}` }),
        metric({ label: "Horas", value: num(totals.hours), unit: "h", note: `De ${hours(totals.contracted)} de contrato` }), metric({ label: "Costo laboral", value: totals.cost > 0 ? moneyWhole(totals.cost) : "–", note: costGaps(totals) ?? undefined })),
      alerts.length > 0 && h("ul", { class: "alert-list" }, alerts.slice(0, 5).map(alertRow)),
      miniWeek(model), areaKey(model)), alerts.some((alert) => alert.level === "bad") ? "stop" : "ok");
  }

  /** What is left of that generation, without what somebody pinned or corrected later. */
  const generatedIn = (entry) => { const made = new Set(entry.result.shifts.map((shift) => shift.id)); return model.placed.map((item) => item.shift).filter((shift) => made.has(shift.id) && !shift.is_pinned); };

  async function discard(entry) {
    const shifts = generatedIn(entry);
    const done = await confirmDialog({
      title: "¿Descartar los turnos generados?", message: `Se borran los ${plural(shifts.length, "turno", "turnos")} que se generaron para la semana del ${weekLabelLong(monday)}.`, points: ["Los que agregaste, corregiste o fijaste quedan."],
      confirmLabel: "Descartar", busyLabel: "Borrando…", danger: true,
      action: async () => { for (const shift of shifts) await del(`/shift/${shift.id}`).catch((error) => { if (error.status !== 404) throw error; }); },
    });
    // After a failure half way, what is on screen has to be what is left.
    if (done) { store.generations.delete(`${branchId}/${monday}`); toast("Turnos descartados."); }
    if (!signal.aborted) reload();
  }

  onGenerationChange((change) => {
    if (signal.aborted || change.branchId !== branchId) return false;
    if (change.finished) reload(); else if (data) draw();
    return change.monday === monday;
  });

  apply(read(params));
  return { onParams: (next) => apply(read(next)) };
}

const daysOff = (model, person) => WEEK.filter((day) => model.isClosed(day) || model.locks.has(`${person.id}/${dateOf(model, day)}`));
/** Hours of presence: breaks that are not paid come on top of the contract. */
function canWork(model, person) {
  const days = Math.min(rules().max_days_per_week, 7 - daysOff(model, person).length);
  const longest = rules().max_shift_minutes;
  return Math.min(weeklyHours(person.monthly_hours) + days * (longest / 60 - paidHours(longest)), days * (longest / 60));
}

/** The planner leaves people under 18 to a person. */
const plannable = (model) => model.data.employees.filter((person) => !person.is_minor);

/** For each area, what its minimum needs and what its people can give in this week. */
function planOf(model) {
  return model.data.areas.map((area) => {
    const roles = new Set(model.data.roles.filter((role) => role.area_id === area.id).map((role) => role.id));
    const people = plannable(model).filter((person) => person.role_ids.some((id) => roles.has(id)));
    return { area, roles, people, needed: model.coverage.get(area.id).reduce((sum, cell) => sum + cell.required, 0), available: people.reduce((sum, person) => sum + canWork(model, person), 0) };
  });
}

/** [{kind, title, text, href, action, stops}]: `stops` is what makes generating impossible for sure. */
function reviewOf(model) {
  const { data } = model;
  const items = [];
  const add = (kind, title, text, href, action, stops = false) => items.push({ kind, title, text, href, action, stops });
  if (data.areas.length === 0) add("bad", "Todavía no hay áreas", "Cada área dice cuántas personas necesita y a qué hora abre.", "#/areas", "Agregar área", true);
  if (data.employees.length === 0) add("bad", "Todavía no hay equipo", "Hace falta gente para repartir los turnos.", "#/equipo", "Agregar persona", true);
  if (items.length > 0) return items;

  const plan = planOf(model);
  const before = items.length;
  for (const { area, roles, people, needed, available } of plan) {
    // Management may be missing: the week is planned all the same.
    const optional = isManagement(area, data.roles);
    const serious = optional ? "warn" : "bad";
    const andYet = optional ? " La semana se genera igual y la revisión dice en qué horas falta." : "";
    if (openIntervals(area, data.settings, WEEK).length === 0) { const needs = !optional && (area.minimum_staff > 0 || peaksOf(area).length > 0); add(needs ? "bad" : "warn", `${area.name} no abre en la semana`, needs ? "Pide gente, pero su horario no coincide con el de la sucursal: así no se puede generar." : "No recibe turnos: su horario no coincide con el de la sucursal.", link("/areas/detalle", { id: area.id }), "Ver área", needs); continue; }
    if (needed === 0) continue;
    if (roles.size === 0) { add("bad", `${area.name} no tiene puestos`, "Sin un puesto no se le puede asignar gente.", link("/areas/detalle", { id: area.id }), "Agregar puesto"); continue; }
    if (people.length === 0) { add(serious, `Nadie tiene un puesto de ${area.name}`, andYet.trim() || null, link("/areas/detalle", { id: area.id }), "Asignar personas"); continue; }
    const empty = WEEK.filter((day) => model.coverage.get(area.id)[day].required > 0 && people.every((person) => daysOff(model, person).includes(day)));
    if (empty.length > 0) add(serious, `${area.name} no tiene a nadie el ${list(empty.map((day) => DAYS[day]))}`, `Todas las personas del área tienen ese día bloqueado.${andYet}`, link("/disponibilidad", { mes: model.monday.slice(0, 7) }), "Ver ausencias");
    if (available < needed) add(serious, `A ${area.name} no le alcanzan las horas`, `Pide ${hours(needed)} y su equipo puede dar ${hours(available)}.${andYet}`, link("/areas/detalle", { id: area.id }), "Ver área");
  }
  const needed = plan.filter(({ area }) => !isManagement(area, data.roles)).reduce((sum, item) => sum + item.needed, 0);
  const available = plannable(model).filter((person) => person.role_ids.length > 0).reduce((sum, person) => sum + canWork(model, person), 0);
  if (!items.slice(before).some((item) => item.kind === "bad")) {
    if (available < needed) add("bad", "Entre todas las áreas no alcanzan las horas", `Piden ${hours(needed)} y el equipo puede dar ${hours(available)}: hay gente compartida entre áreas.`, "#/equipo", "Ver equipo");
    else add("good", "Las horas del equipo alcanzan para lo que pedís", `Las áreas piden ${hours(needed)} y el equipo puede dar ${hours(available)}. Los horarios exactos se comprueban al generar.`);
  }

  if (isUnset(data)) add("info", "Todas las horas piden la misma gente", "Contanos qué días son tranquilos o intensos y te proponemos cuánta gente hace falta a cada hora.", link("/planificador/demanda"), "Cargar");

  const allDay = data.areas.filter((area) => openIntervals(area, data.settings, WEEK).some((item) => item.end - item.start >= 1440));
  if (allDay.length > 0) add("warn", `${sentence(list(allDay.map((area) => area.name)))} ${allDay.length === 1 ? "figura" : "figuran"} con días de 24 horas`, "Ni el área ni la sucursal tienen horario esos días.", link("/ajustes", { seccion: "horarios" }), "Cargar horarios");
  const idle = data.employees.filter((person) => person.role_ids.length === 0);
  if (idle.length > 0) add("warn", `${plural(idle.length, "persona", "personas")} sin puesto`, `${list(idle.slice(0, 4).map((person) => person.name))}${idle.length > 4 ? " y otras" : ""} no ${idle.length === 1 ? "va" : "van"} a recibir turnos.`, link("/equipo", { estado: "sin-puesto" }), "Asignar puesto");
  const minors = data.employees.filter((person) => person.is_minor);
  if (minors.length > 0) add("info", `${plural(minors.length, "persona menor", "personas menores")} de 18`, `${list(minors.map((person) => person.name))}: el planificador no ${minors.length === 1 ? "le" : "les"} asigna turnos. Cargalos a mano y fijalos antes de generar.`, link("/semana", { semana: model.monday }), "Ir a Turnos");
  const closed = WEEK.filter((day) => model.isClosed(day));
  if (closed.length > 0) add("info", `La sucursal cierra el ${list(closed.map((day) => DAYS[day]))}`, "Esos días no se planifican.", link("/ajustes", { seccion: "horarios" }), "Ver horarios");
  const byReason = new Map();
  for (const lock of model.locks.values()) byReason.set(lock.lock_reason, (byReason.get(lock.lock_reason) ?? new Set()).add(lock.employee_id));
  if (byReason.size > 0) add("info", `${plural(new Set([...model.locks.values()].map((lock) => lock.employee_id)).size, "persona", "personas")} con días bloqueados`, `${sentence([...byReason].map(([reason, people]) => `${(LOCK_TEXT[reason] ?? "Sin motivo").toLowerCase()}: ${list([...people].map((id) => model.employees.get(id)?.name ?? "alguien"))}`).join("; "))}.`, link("/disponibilidad", { mes: model.monday.slice(0, 7) }), "Ver ausencias");
  return items;
}
